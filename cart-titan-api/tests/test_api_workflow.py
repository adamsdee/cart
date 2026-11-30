from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Iterator
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import (
    AuthRole,
    AuthUser,
    Base,
    DeliveryArea,
    FulfillmentEvent,
    FulfillmentRoute,
    HandoverRecord,
    OrderOperation,
    OrderOperationLine,
    PrintBatch,
    Provider,
    ProviderAssignment,
)
from app.repositories.operations import create_handover_record as repo_create_handover_record
from app.services.auth_bootstrap import bootstrap_auth
from app.services.passwords import hash_password
from app.services.packing_slips import (
    _page_size_for_format,
    _qr_payload_for_order,
    _service_label,
    _ship_to_lines,
    _wrap_text,
)
from app.services.source_reconciliation import SourceReconciliationResult


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _override_db(session: Session) -> Iterator[Session]:
    yield session


def _client_with_seed(session: Session) -> TestClient:
    def override_db() -> Iterator[Session]:
        yield from _override_db(session)

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _login(client: TestClient, email: str, password: str = "secret") -> None:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def _mock_ymir_customer_comms(monkeypatch, session: Session, captured_posts: list[dict] | None = None) -> None:
    class _Response:
        def __init__(self, payload: dict | None = None, status_code: int = 200) -> None:
            self._payload = payload
            self.status_code = status_code

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            if self._payload is not None:
                return self._payload
            events = (
                session.query(FulfillmentEvent)
                .filter(FulfillmentEvent.event_type.in_(["pickup_ready_email_requested", "delivery_dispatch_notification_requested"]))
                .order_by(FulfillmentEvent.occurred_at.desc())
                .all()
            )
            items = []
            for event in events:
                ymir_notification_id = "22222222-2222-2222-2222-222222222222"
                subject = "Your order is ready for pickup"
                event_label = "Pickup ready email"
                if event.event_type == "delivery_dispatch_notification_requested":
                    ymir_notification_id = "33333333-3333-3333-3333-333333333333"
                    subject = "Your order is on the way"
                    event_label = "Dispatch update email"
                items.append(
                    {
                        "notification_id": ymir_notification_id,
                        "event_type": event.event_type,
                        "event_label": event_label,
                        "status": "sent",
                        "subject": subject,
                        "recipient_email": "pickup@example.com",
                        "attempt_count": 1,
                        "max_attempts": 3,
                        "created_at": event.occurred_at.isoformat(),
                        "last_attempted_at": event.occurred_at.isoformat(),
                        "can_retry": True,
                        "attempts": [
                            {
                                "attempt_number": 1,
                                "status": "sent",
                                "started_at": event.occurred_at.isoformat(),
                                "completed_at": event.occurred_at.isoformat(),
                                "provider_code": "ymir",
                            }
                        ],
                    }
                )
            return {
                "status": "available",
                "source_ref": "woo_order:mocked",
                "customer_name": "Pickup Customer",
                "customer_email": "pickup@example.com",
                "summary": {
                    "total_notifications": len(items),
                    "sent": len(items),
                    "pending": 0,
                    "processing": 0,
                    "failed": 0,
                    "suppressed": 0,
                    "retryable": len(items),
                },
                "items": items,
            }

    monkeypatch.setattr(
        "app.services.order_customer_comms.get_settings",
        lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.test", ymir_api_token="secret"),
    )
    monkeypatch.setattr("app.services.order_customer_comms.httpx.get", lambda *args, **kwargs: _Response())

    def fake_post(url, *, headers, timeout, json=None):
        if captured_posts is not None:
            captured_posts.append({"url": url, "headers": headers, "timeout": timeout, "json": json})
        if str(url).endswith("/customer-comms/replay"):
            return _Response(
                {
                    "status": "queued",
                    "source_ref": "woo_order:WOO-PICKUP-2",
                    "woo_order_id": "WOO-PICKUP-2",
                    "woo_status": "processing",
                    "event_type": "pickup_ready",
                    "occurrence_key": "pickup_ready:woo_order:WOO-PICKUP-2",
                    "reason": None,
                    "notification": None,
                }
            )
        return _Response(
            {
                "status": "queued",
                "queued_at": datetime.now(UTC).isoformat(),
                "notification": {"notification_id": str(UUID("11111111-1111-1111-1111-111111111111"))},
            }
        )

    monkeypatch.setattr("app.services.order_customer_comms.httpx.post", fake_post)


def _seed_foundation(session: Session) -> OrderOperation:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]},
              {"email":"cs@buybetter.ng","name":"Customer Service","password":"secret","role_codes":["customer_service"]},
              {"email":"lead@buybetter.ng","name":"Lead","password":"secret","role_codes":["order_processing_lead"]},
              {"email":"qc@buybetter.ng","name":"QC","password":"secret","role_codes":["qc_operator"]},
              {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]},
              {"email":"tracker@buybetter.ng","name":"Tracker","password":"secret","role_codes":["logistics_tracker"]},
              {"email":"finance@buybetter.ng","name":"Finance","password":"secret","role_codes":["finance_lead"]},
              {"email":"ops@buybetter.ng","name":"Ops","password":"secret","role_codes":["head_ops"]}
            ]
            """
        ),
    )
    route = FulfillmentRoute(route_code="standard_delivery", route_name="Standard Delivery", handover_mode="provider_dispatch")
    mainland_area = DeliveryArea(
        store_code="woocommerce",
        delivery_area_code="yaba",
        state_code="LA",
        city_label="Yaba",
        zone_group_code="lagos_mainland",
    )
    provider = Provider(
        provider_code="fez",
        provider_name="Fez",
        provider_mode="sheet_update",
        requires_manual_update=True,
        service_codes=["standard"],
        coverage_codes=["lagos_mainland"],
        fulfillment_method_codes=["provider_delivery"],
        contact_name="Fez Desk",
        contact_phone="08000000000",
        office_address="Lekki Hub",
        approval_status="approved",
    )
    island_provider = Provider(
        provider_code="island_only",
        provider_name="Island Only",
        provider_mode="sheet_update",
        requires_manual_update=True,
        service_codes=["standard"],
        coverage_codes=["lagos_island"],
        fulfillment_method_codes=["provider_delivery"],
        contact_name="Island Desk",
        contact_phone="08000000001",
        office_address="Victoria Island",
        approval_status="approved",
    )
    operation = OrderOperation(
        external_order_ref="WOO-433736",
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="standard_delivery",
        service_level_code="standard",
        coverage_code="lagos_mainland",
        delivery_area_code="yaba",
        state_code="LA",
        current_status="needs_printing",
        payment_state="cleared",
        is_actionable=True,
        customer_ref="ada@example.com",
        customer_name_snapshot="Ada Customer",
        currency_code="NGN",
        order_total_amount=Decimal("148477.78"),
        checkout_delivery_charge_amount=Decimal("2500.00"),
    )
    session.add_all([route, mainland_area, provider, island_provider, operation])
    session.flush()
    session.add(
        OrderOperationLine(
            order_operation_id=operation.id,
            external_line_ref="line-1",
            product_ref="sku:SKU-001",
            sku="SKU-001",
            product_name_snapshot="Nivea Cream",
            variant_name_snapshot="400ML",
            quantity_ordered=2,
            unit_price_amount=Decimal("4000.00"),
            line_total_amount=Decimal("8000.00"),
        )
    )
    session.commit()
    return operation


def test_login_me_and_orders_queue_are_role_gated() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        me = processor.get("/auth/me")
        assert me.status_code == 200
        assert "order_processor" in me.json()["role_codes"]

        queue = processor.get("/orders?bucket=needs_printing")
        assert queue.status_code == 200
        body = queue.json()
        assert body["items"][0]["id"] == str(operation.id)
        assert body["items"][0]["external_order_ref"] == "WOO-433736"

        finance = _client_with_seed(session)
        _login(finance, "finance@buybetter.ng")
        blocked = finance.post(f"/orders/{operation.id}/mark-ready", json={})
        assert blocked.status_code == 403


def test_needs_printing_queue_only_counts_commercially_cleared_orders() -> None:
    with _build_session() as session:
        cleared_operation = _seed_foundation(session)
        pending_operation = OrderOperation(
            external_order_ref="WOO-PENDING-PRINT-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            service_level_code="standard",
            coverage_code="lagos_mainland",
            delivery_area_code="yaba",
            state_code="LA",
            current_status="needs_printing",
            payment_state="pending",
            is_actionable=False,
            customer_name_snapshot="Pending Payment Customer",
            currency_code="NGN",
            order_total_amount=Decimal("12000.00"),
            latest_operational_event_at=datetime.now(UTC) - timedelta(minutes=5),
        )
        session.add(pending_operation)
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        queue = processor.get("/orders?bucket=needs_printing")
        assert queue.status_code == 200
        body = queue.json()
        assert body["total"] == 1
        needs_printing_bucket = next(row for row in body["buckets"] if row["key"] == "needs_printing")
        assert needs_printing_bucket["count"] == 1
        assert [row["id"] for row in body["items"]] == [str(cleared_operation.id)]


def test_needs_printing_queue_excludes_logistics_statuses() -> None:
    with _build_session() as session:
        printable_operation = _seed_foundation(session)
        in_transit_operation = OrderOperation(
            external_order_ref="WOO-SHIPPED-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            service_level_code="standard",
            coverage_code="lagos_mainland",
            delivery_area_code="yaba",
            state_code="LA",
            current_status="in_progress",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="In Transit Customer",
            currency_code="NGN",
            order_total_amount=Decimal("12000.00"),
            latest_operational_event_at=datetime.now(UTC) - timedelta(minutes=5),
        )
        session.add(in_transit_operation)
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        queue = processor.get("/orders?bucket=needs_printing")
        assert queue.status_code == 200
        body = queue.json()
        assert body["total"] == 1
        needs_printing_bucket = next(row for row in body["buckets"] if row["key"] == "needs_printing")
        assert needs_printing_bucket["count"] == 1
        assert [row["id"] for row in body["items"]] == [str(printable_operation.id)]


def test_missing_delivery_mapping_moves_to_reconciliation_until_customer_service_fixes_it() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.delivery_area_code = None
        operation.coverage_code = None
        session.commit()

        cs = _client_with_seed(session)
        _login(cs, "cs@buybetter.ng")

        reconciliation = cs.get("/orders?bucket=needs_reconciliation")
        assert reconciliation.status_code == 200
        reconciliation_body = reconciliation.json()
        assert reconciliation_body["total"] == 1
        assert reconciliation_body["items"][0]["id"] == str(operation.id)
        assert reconciliation_body["items"][0]["blocked_reason"] == "Delivery area mapping required before printing."

        needs_printing = cs.get("/orders?bucket=needs_printing")
        assert needs_printing.status_code == 200
        assert needs_printing.json()["total"] == 0

        options = cs.get(f"/orders/{operation.id}/delivery-mapping-options")
        assert options.status_code == 200
        assert options.json()["items"] == [
            {
                "delivery_area_code": "yaba",
                "delivery_area_label": "Yaba",
                "state_code": "LA",
                "coverage_code": "lagos_mainland",
                "coverage_label": "Lagos Mainland",
            }
        ]

        updated = cs.post(
            f"/orders/{operation.id}/delivery-mapping",
            json={
                "delivery_area_code": "yaba",
                "coverage_code": "lagos_mainland",
                "note": "Corrected from CS queue.",
            },
        )
        assert updated.status_code == 200

        session.refresh(operation)
        assert operation.delivery_area_code == "yaba"
        assert operation.state_code == "LA"
        assert operation.coverage_code == "lagos_mainland"
        assert operation.current_status == "needs_printing"

        ready_to_print = cs.get("/orders?bucket=needs_printing")
        assert ready_to_print.status_code == 200
        assert ready_to_print.json()["total"] == 1
        assert ready_to_print.json()["items"][0]["blocked_reason"] is None


def test_order_bucket_visibility_is_shaped_by_role() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")

        processor_queue = processor.get("/orders?bucket=needs_printing")
        assert processor_queue.status_code == 200
        assert [row["key"] for row in processor_queue.json()["buckets"]] == [
            "needs_reconciliation",
            "needs_printing",
            "ready_to_pack",
            "picked",
            "needs_resolution",
            "completed",
            "cancelled",
            "returned",
        ]
        needs_printing_bucket = next(row for row in processor_queue.json()["buckets"] if row["key"] == "needs_printing")
        assert needs_printing_bucket["owner_roles"] == ["OP"]
        assert "Print slip" in needs_printing_bucket["allowed_actions"]

        qc_queue = qc.get("/orders?bucket=picked")
        assert qc_queue.status_code == 200
        assert [row["key"] for row in qc_queue.json()["buckets"]] == [
            "needs_reconciliation",
            "picked",
            "needs_resolution",
            "completed",
            "cancelled",
            "returned",
        ]

        dispatch_queue = dispatch.get("/orders?bucket=ready")
        assert dispatch_queue.status_code == 403


def test_logistics_roles_keep_shared_detail_context_without_orders_workspace_access() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")

        assert processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]}).status_code == 200
        assert processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "packed"}).status_code == 200
        assert qc.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "passed"}).status_code == 200

        deliveries_queue = dispatch.get("/deliveries?bucket=ready")
        assert deliveries_queue.status_code == 200
        assert deliveries_queue.json()["items"][0]["id"] == str(operation.id)

        detail = dispatch.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["current_status"] == "ready"

        timeline = dispatch.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert any(entry["event_type"] == "qc_passed" for entry in timeline.json())


def test_terminal_order_states_are_split_across_order_and_logistics_queues() -> None:
    with _build_session() as session:
        _seed_foundation(session)

        def add_terminal_order(ref: str, current_status: str, latest_minutes_ago: int) -> OrderOperation:
            operation = OrderOperation(
                external_order_ref=ref,
                storefront_code="woocommerce",
                channel_code="ECOM",
                route_code="standard_delivery",
                service_level_code="standard",
                coverage_code="lagos_mainland",
                delivery_area_code="yaba",
                state_code="LA",
                current_status=current_status,
                payment_state="cleared",
                is_actionable=False,
                customer_name_snapshot=ref,
                currency_code="NGN",
                order_total_amount=Decimal("12000.00"),
                checkout_delivery_charge_amount=Decimal("2500.00"),
                latest_operational_event_at=datetime.now(UTC) - timedelta(minutes=latest_minutes_ago),
            )
            session.add(operation)
            session.flush()
            session.add(
                OrderOperationLine(
                    order_operation_id=operation.id,
                    external_line_ref=f"{ref}-line",
                    product_ref=f"sku:{ref}",
                    sku=ref,
                    product_name_snapshot=ref,
                    quantity_ordered=1,
                    unit_price_amount=Decimal("9500.00"),
                    line_total_amount=Decimal("9500.00"),
                )
            )
            return operation

        add_terminal_order("WOO-DELIVERED-1", "delivered", 1)
        add_terminal_order("WOO-CANCELLED-1", "cancelled_complete", 2)
        add_terminal_order("WOO-REFUNDED-1", "refunded_complete", 3)
        add_terminal_order("WOO-RETURNED-1", "returned_complete", 4)
        add_terminal_order("WOO-LEGACY-CLOSED-1", "closed", 5)
        session.commit()

        lead = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        _login(lead, "lead@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")

        completed = lead.get("/orders?bucket=completed")
        cancelled_queue = lead.get("/orders?bucket=cancelled")
        refunded_queue = lead.get("/orders?bucket=refunded")
        returned_queue = lead.get("/orders?bucket=returned")
        closed = lead.get("/orders?bucket=closed")
        logistics_completed = dispatch.get("/deliveries?bucket=completed")
        logistics_cancelled = dispatch.get("/deliveries?bucket=cancelled")
        logistics_returned = dispatch.get("/deliveries?bucket=returned")
        logistics_closed = dispatch.get("/deliveries?bucket=closed")

        assert completed.status_code == 200
        assert cancelled_queue.status_code == 200
        assert refunded_queue.status_code == 404
        assert returned_queue.status_code == 200
        assert closed.status_code == 404
        assert logistics_completed.status_code == 200
        assert logistics_cancelled.status_code == 200
        assert logistics_returned.status_code == 200
        assert logistics_closed.status_code == 404
        assert [row["external_order_ref"] for row in completed.json()["items"]] == ["WOO-DELIVERED-1"]
        assert [row["external_order_ref"] for row in cancelled_queue.json()["items"]] == ["WOO-CANCELLED-1"]
        review = lead.get("/orders?bucket=needs_resolution")
        assert review.status_code == 200
        assert {row["external_order_ref"] for row in review.json()["items"]} == {"WOO-REFUNDED-1", "WOO-LEGACY-CLOSED-1"}
        assert [row["external_order_ref"] for row in returned_queue.json()["items"]] == ["WOO-RETURNED-1"]
        assert [row["external_order_ref"] for row in logistics_completed.json()["items"]] == ["WOO-DELIVERED-1"]
        assert [row["external_order_ref"] for row in logistics_cancelled.json()["items"]] == ["WOO-CANCELLED-1"]
        assert [row["external_order_ref"] for row in logistics_returned.json()["items"]] == ["WOO-RETURNED-1"]
        assert [row["key"] for row in logistics_completed.json()["buckets"]] == [
            "ready",
            "in_progress",
            "needs_attention",
            "completed",
            "cancelled",
            "returned",
        ]
        assert next(row for row in logistics_cancelled.json()["buckets"] if row["key"] == "cancelled")["owner_roles"] == [
            "CS",
            "Logistics lead",
            "Finance",
            "OP lead",
        ]


def test_non_logistics_roles_cannot_open_logistics_workspace_endpoints() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        finance = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(finance, "finance@buybetter.ng")

        processor_deliveries = processor.get("/deliveries?bucket=ready")
        assert processor_deliveries.status_code == 403

        finance_deliveries = finance.get("/deliveries?bucket=ready")
        assert finance_deliveries.status_code == 403

        processor_assignment_options = processor.get(f"/deliveries/{operation.id}/assignment-options")
        assert processor_assignment_options.status_code == 403

        finance_assignment_options = finance.get(f"/deliveries/{operation.id}/assignment-options")
        assert finance_assignment_options.status_code == 403


def test_cookie_session_restores_me_and_logout_clears_session() -> None:
    with _build_session() as session:
        _seed_foundation(session)
        client = _client_with_seed(session)

        login = client.post("/auth/login", json={"email": "processor@buybetter.ng", "password": "secret"})
        assert login.status_code == 200
        assert "cart_titan_session=" in login.headers["set-cookie"]
        assert client.cookies.get("cart_titan_csrf")
        client.headers.update({"X-CSRF-Token": client.cookies["cart_titan_csrf"]})

        me = client.get("/auth/me")
        assert me.status_code == 200
        assert me.json()["email"] == "processor@buybetter.ng"

        logout = client.post("/auth/logout")
        assert logout.status_code == 204

        after = client.get("/auth/me")
        assert after.status_code == 401


def test_cookie_session_rejects_state_change_without_csrf_header() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        client = _client_with_seed(session)

        login = client.post("/auth/login", json={"email": "processor@buybetter.ng", "password": "secret"})
        assert login.status_code == 200
        client.headers.pop("X-CSRF-Token", None)

        blocked = client.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        assert blocked.status_code == 403
        assert blocked.json()["detail"] == "csrf validation failed"


def test_invalid_cookie_session_is_expired_on_unauthorized_response() -> None:
    with _build_session() as session:
        _seed_foundation(session)
        client = _client_with_seed(session)
        client.cookies.set("cart_titan_session", "not-a-valid-token")
        client.cookies.set("cart_titan_csrf", "stale-csrf-token")

        response = client.get("/productivity/kpis")

        assert response.status_code == 401
        assert response.json()["detail"] == "invalid authentication token"
        set_cookie_header = response.headers.get("set-cookie", "")
        assert "cart_titan_session=" in set_cookie_header
        assert "cart_titan_csrf=" in set_cookie_header
        assert "Max-Age=0" in set_cookie_header


def test_print_mark_picked_and_mark_ready_flow_moves_between_queues() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")

        printed = processor.post(
            "/orders/print-batches",
            json={"order_operation_ids": [str(operation.id)], "note": "morning batch"},
        )
        assert printed.status_code == 200

        ready_to_pack = processor.get("/orders?bucket=ready_to_pack")
        assert ready_to_pack.status_code == 200
        assert ready_to_pack.json()["items"][0]["id"] == str(operation.id)

        picked = processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "packed and bagged"})
        assert picked.status_code == 200

        picked_queue = qc.get("/orders?bucket=picked")
        assert picked_queue.status_code == 200
        assert picked_queue.json()["items"][0]["id"] == str(operation.id)

        marked = qc.post(
            f"/orders/{operation.id}/mark-ready",
            json={"qc_note": "checked and complete"},
        )
        assert marked.status_code == 200

        ready = _client_with_seed(session)
        _login(ready, "dispatch@buybetter.ng")
        ready = ready.get("/deliveries?bucket=ready")
        assert ready.status_code == 200
        assert ready.json()["items"][0]["id"] == str(operation.id)

        timeline = processor.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert [row["event_type"] for row in timeline.json()] == ["qc_passed", "order_picked", "slip_printed"]


def test_qc_pass_rejects_actor_who_printed_and_picked() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        printed = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        assert printed.status_code == 200
        picked = processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "picked"})
        assert picked.status_code == 200

        blocked = processor.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "self check"})
        assert blocked.status_code == 409
        assert blocked.json()["detail"] == "QC must be completed by someone who did not pick this order"


def test_order_processing_lead_can_qc_order_picked_by_another_processor() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        lead = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(lead, "lead@buybetter.ng")

        printed = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        assert printed.status_code == 200
        picked = processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "picked"})
        assert picked.status_code == 200

        marked = lead.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "checked by lead"})
        assert marked.status_code == 200
        session.refresh(operation)
        assert operation.current_status == "ready"


def test_timeline_puts_resolved_source_reconciliation_before_same_timestamp_warning() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        occurred_at = datetime(2026, 9, 14, 1, 17, 43, tzinfo=UTC)
        session.add_all(
            [
                FulfillmentEvent(
                    order_operation_id=operation.id,
                    event_type="source_reconciliation_required",
                    actor_type="system",
                    actor_ref="ymir_ingest",
                    note="missing_positive_quantity_line_items, missing_positive_line_total",
                    occurred_at=occurred_at,
                ),
                FulfillmentEvent(
                    order_operation_id=operation.id,
                    event_type="source_reconciliation_resolved",
                    actor_type="system",
                    actor_ref="ymir_ingest",
                    note="Commercial snapshot is now valid.",
                    occurred_at=occurred_at,
                ),
            ]
        )
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        timeline = processor.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert [row["event_type"] for row in timeline.json()[:2]] == [
            "source_reconciliation_resolved",
            "source_reconciliation_required",
        ]


def test_reprint_ready_to_pack_order_keeps_status_and_records_reprint() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        first_print = processor.post(
            "/orders/print-batches",
            json={"order_operation_ids": [str(operation.id)], "note": "first slip"},
        )
        assert first_print.status_code == 200
        session.refresh(operation)
        assert operation.current_status == "ready_to_pack"

        reprint = processor.post(
            "/orders/print-batches",
            json={"order_operation_ids": [str(operation.id)], "note": "damaged slip reprint"},
        )
        assert reprint.status_code == 200
        session.refresh(operation)
        assert operation.current_status == "ready_to_pack"

        detail = processor.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert len(detail.json()["print_batch_ids"]) == 2

        batches = session.query(PrintBatch).order_by(PrintBatch.printed_at.asc()).all()
        assert [batch.batch_type for batch in batches] == ["single_order_slip", "reprint_run"]

        timeline = processor.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert [row["event_type"] for row in timeline.json()[:2]] == ["slip_reprinted", "slip_printed"]


def test_reprint_picked_order_does_not_move_it_back_to_ready_to_pack() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")

        first_print = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        assert first_print.status_code == 200
        picked = processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "packed"})
        assert picked.status_code == 200
        session.refresh(operation)
        assert operation.current_status == "picked"

        reprint = processor.post(
            "/orders/print-batches",
            json={"order_operation_ids": [str(operation.id)], "note": "counter copy"},
        )
        assert reprint.status_code == 200
        session.refresh(operation)
        assert operation.current_status == "picked"

        picked_queue = qc.get("/orders?bucket=picked")
        assert picked_queue.status_code == 200
        assert picked_queue.json()["items"][0]["id"] == str(operation.id)

        timeline = processor.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert [row["event_type"] for row in timeline.json()[:3]] == [
            "slip_reprinted",
            "order_picked",
            "slip_printed",
        ]


def test_unprinted_non_needs_printing_order_still_cannot_be_printed() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "ready_to_pack"
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        blocked = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})

        assert blocked.status_code == 409
        assert blocked.json()["detail"] == "only needs-printing orders can be printed"


def test_standard_order_queue_marks_pre_ready_work_as_overdue_after_24_hours() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.placed_at = datetime.now(UTC) - timedelta(hours=30)
        operation.latest_operational_event_at = operation.placed_at
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        queue = processor.get("/orders?bucket=needs_printing")
        assert queue.status_code == 200
        assert queue.json()["items"][0]["is_overdue"] is True
        assert queue.json()["items"][0]["overdue_reason_code"] == "packing_overdue"


def test_overview_scopes_overdue_counters_by_workspace_role() -> None:
    with _build_session() as session:
        packing_overdue = _seed_foundation(session)
        packing_overdue.placed_at = datetime.now(UTC) - timedelta(hours=30)
        packing_overdue.latest_operational_event_at = packing_overdue.placed_at

        dispatch_overdue = OrderOperation(
            external_order_ref="WOO-READY-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            service_level_code="standard",
            coverage_code="lagos_mainland",
            state_code="LA",
            current_status="ready",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Ready Customer",
            currency_code="NGN",
            order_total_amount=Decimal("50000.00"),
            checkout_delivery_charge_amount=Decimal("2500.00"),
            placed_at=datetime.now(UTC) - timedelta(hours=40),
            latest_operational_event_at=datetime.now(UTC) - timedelta(hours=26),
        )
        session.add(dispatch_overdue)
        session.commit()

        processor = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        ops = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")
        _login(ops, "ops@buybetter.ng")

        processor_overview = processor.get("/overview")
        assert processor_overview.status_code == 200
        assert processor_overview.json()["overdue_summary"]["scope"] == "order_processing"
        assert processor_overview.json()["overdue_summary"]["total"] == 1
        assert processor_overview.json()["overdue_summary"]["items"] == [
            {"reason_code": "packing_overdue", "label": "Packing overdue", "count": 1}
        ]

        dispatch_overview = dispatch.get("/overview")
        assert dispatch_overview.status_code == 200
        assert dispatch_overview.json()["overdue_summary"]["scope"] == "logistics"
        assert dispatch_overview.json()["overdue_summary"]["total"] == 1
        assert dispatch_overview.json()["overdue_summary"]["items"] == [
            {"reason_code": "dispatch_overdue", "label": "Dispatch overdue", "count": 1}
        ]

        ops_overview = ops.get("/overview")
        assert ops_overview.status_code == 200
        assert ops_overview.json()["overdue_summary"]["scope"] == "system"
        assert ops_overview.json()["overdue_summary"]["total"] == 2
        assert ops_overview.json()["overdue_summary"]["items"] == [
            {"reason_code": "dispatch_overdue", "label": "Dispatch overdue", "count": 1},
            {"reason_code": "packing_overdue", "label": "Packing overdue", "count": 1},
        ]


def test_timeline_preserves_overdue_history_while_queue_row_keeps_one_active_badge() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "ready"
        operation.placed_at = datetime.now(UTC) - timedelta(hours=50)
        operation.latest_operational_event_at = datetime.now(UTC) - timedelta(hours=26)
        session.commit()

        dispatch = _client_with_seed(session)
        _login(dispatch, "dispatch@buybetter.ng")

        queue = dispatch.get("/deliveries?bucket=ready")
        assert queue.status_code == 200
        assert queue.json()["items"][0]["is_overdue"] is True
        assert queue.json()["items"][0]["overdue_reason_code"] == "dispatch_overdue"

        timeline = dispatch.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        body = timeline.json()
        assert [row["event_type"] for row in body[:2]] == ["dispatch_overdue", "packing_overdue"]
        assert body[0]["source"] == "sla"
        assert "still active" in body[0]["note"].lower()
        assert "reached ready" in body[1]["note"].lower()


def test_packing_slip_pdf_view_does_not_advance_workflow() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.service_level_code = "extended"
        session.commit()
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.post(
            "/orders/packing-slips/pdf",
            json={"order_operation_ids": [str(operation.id)], "record_print_batch": False},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["x-cart-titan-packing-slip-count"] == "1"
        assert response.headers["x-cart-titan-packing-slip-format"] == "letter"
        assert float(response.headers["x-cart-titan-packing-slip-generation-ms"]) >= 0
        assert response.content.startswith(b"%PDF")

        detail = processor.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["current_status"] == "needs_printing"
        assert detail.json()["print_batch_ids"] == []
        assert detail.json()["service_level_code"] == "extended"


def test_packing_slip_service_label_prefers_canonical_service_level() -> None:
    assert _service_label("extended", "standard_delivery", coverage_code="lagos_island") == "Island Delivery"
    assert _service_label("standard", "standard_delivery", coverage_code="lagos_mainland") == "Mainland Delivery"
    assert _service_label("extended", "interstate_delivery", state_code="RI") == "Interstate Delivery"
    assert _service_label("pickup", "lekki_pickup", pickup_location_label="Lekki store") == "Lekki Store Pickup"
    assert _service_label("locker", "abuja_fez_locker_pickup", pickup_location_label="AP Filling Station, Apo") == "FEZ Locker - AP Filling Station, Apo"
    assert _service_label("same_day", "standard_delivery") == "Same-Day Delivery"


def test_packing_slip_ship_to_lines_include_delivery_address_for_delivery_orders() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.service_level_code = "extended"
        operation.delivery_address_line_1 = "12 Admiralty Way"
        operation.delivery_address_line_2 = "Flat 4B"
        operation.delivery_city = "Lekki Phase 1"
        operation.delivery_state = "Lagos"
        operation.delivery_postcode = "105102"
        operation.delivery_country = "Nigeria"
        session.commit()

        lines = _ship_to_lines(operation)

        assert "12 Admiralty Way" in lines
        assert "Flat 4B" in lines
        assert "Lekki Phase 1, Lagos 105102" in lines
        assert "Nigeria" in lines


def test_packing_slip_ship_to_lines_use_pickup_location_address_for_pickup_orders() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.service_level_code = "pickup"
        operation.route_code = "lekki_pickup"
        operation.pickup_location_label = "Lekki Store Pickup"
        operation.delivery_address_line_1 = "Customer Home Address"
        operation.delivery_city = "Yaba"
        operation.delivery_state = "Lagos"
        session.commit()

        lines = _ship_to_lines(operation)

        assert "BuyBetter Lekki Store" in lines
        assert "16B Aliu Animashaun Avenue" in lines
        assert "Customer Home Address" not in lines


def test_packing_slip_qr_payload_is_protected_order_detail_url() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.external_order_ref = "526679"
        session.commit()

        payload = _qr_payload_for_order(operation, app_base_url="https://orders.example.test/")

        assert payload == f"https://orders.example.test/orders/{operation.id}"
        assert "526679" not in payload
        assert "token" not in payload.lower()


def test_packing_slip_item_names_are_wrapped_inside_item_column() -> None:
    lines = _wrap_text(
        "Kumano Yushi HATOMUGI Refined White Moisturizing And Facial Washing Foam 300g",
        max_width=145,
        font_name="Helvetica-Bold",
        font_size=8.8,
        max_lines=2,
    )

    assert len(lines) == 2
    assert lines[-1].endswith("...")


def test_packing_slip_pdf_print_can_record_batch_and_advance_workflow() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.post(
            "/orders/packing-slips/pdf",
            json={"order_operation_ids": [str(operation.id)], "record_print_batch": True, "note": "batch printed"},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["x-cart-titan-packing-slip-count"] == "1"
        assert float(response.headers["x-cart-titan-packing-slip-generation-ms"]) >= 0
        assert response.content.startswith(b"%PDF")

        detail = processor.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["current_status"] == "ready_to_pack"
        assert len(detail.json()["print_batch_ids"]) == 1


def test_packing_slip_pdf_can_render_brother_4x6_format() -> None:
    assert tuple(round(value, 2) for value in _page_size_for_format("thermal_4x6")) == (288.0, 432.0)

    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.post(
            "/orders/packing-slips/pdf",
            json={
                "order_operation_ids": [str(operation.id)],
                "record_print_batch": False,
                "packing_slip_format": "thermal_4x6",
            },
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["x-cart-titan-packing-slip-format"] == "thermal_4x6"
        assert response.content.startswith(b"%PDF")


def test_packing_slip_pdf_print_allows_progressed_ready_order_without_existing_batch() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "ready"
        session.commit()
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.post(
            "/orders/packing-slips/pdf",
            json={"order_operation_ids": [str(operation.id)], "record_print_batch": True, "note": "late slip"},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.content.startswith(b"%PDF")

        detail = processor.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["current_status"] == "ready"
        assert len(detail.json()["print_batch_ids"]) == 1


def test_packing_slip_pdf_rejects_oversized_batch() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.post(
            "/orders/packing-slips/pdf",
            json={"order_operation_ids": [str(operation.id)] * 101, "record_print_batch": False},
        )

        assert response.status_code == 413
        assert response.json()["detail"] == "packing slip batch exceeds limit of 100 orders"


def test_order_queue_lists_newest_placed_order_first_even_when_operational_timestamps_match() -> None:
    with _build_session() as session:
        older = _seed_foundation(session)
        session.add(
            FulfillmentRoute(
                route_code="lekki_pickup",
                route_name="Lekki Pickup",
                handover_mode="pickup",
                provider_fulfillment_method_code="store_pickup",
            )
        )
        older.external_order_ref = "WOO-OLDER-PICKUP"
        older.route_code = "lekki_pickup"
        older.service_level_code = "pickup"
        older.placed_at = datetime(2026, 9, 10, 8, 0, tzinfo=UTC)
        older.latest_operational_event_at = datetime(2026, 9, 10, 10, 0, tzinfo=UTC)

        newer = OrderOperation(
            external_order_ref="WOO-NEWER-PICKUP",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="lekki_pickup",
            service_level_code="pickup",
            coverage_code="lagos_island",
            delivery_area_code="lekki",
            state_code="LA",
            pickup_location_code="lekki",
            pickup_location_label="Lekki store",
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Newer Pickup Customer",
            currency_code="NGN",
            order_total_amount=Decimal("15000.00"),
            placed_at=datetime(2026, 9, 10, 9, 0, tzinfo=UTC),
            latest_operational_event_at=older.latest_operational_event_at,
        )
        session.add(newer)
        session.flush()
        session.add(
            OrderOperationLine(
                order_operation_id=newer.id,
                sku="SKU-NEWER",
                product_name_snapshot="Newer Product",
                quantity_ordered=1,
                unit_price_amount=Decimal("15000.00"),
                line_total_amount=Decimal("15000.00"),
            )
        )
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        queue = processor.get("/orders?bucket=needs_printing&route_filter=lekki_pickup")

        assert queue.status_code == 200
        assert [row["external_order_ref"] for row in queue.json()["items"][:2]] == [
            "WOO-NEWER-PICKUP",
            "WOO-OLDER-PICKUP",
        ]


def test_qc_rework_returns_picked_order_to_ready_to_pack() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")

        assert (
            processor.post(
                "/orders/print-batches",
                json={"order_operation_ids": [str(operation.id)], "note": "morning batch"},
            ).status_code
            == 200
        )
        assert processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "picked"}).status_code == 200

        rework = qc.post(
            f"/orders/{operation.id}/return-for-rework",
            json={"qc_reason_code": "missing_item", "qc_note": "missing line item"},
        )
        assert rework.status_code == 200

        ready_to_pack = processor.get("/orders?bucket=ready_to_pack")
        assert ready_to_pack.status_code == 200
        assert ready_to_pack.json()["items"][0]["id"] == str(operation.id)


def test_normal_operator_cannot_move_order_backward_but_lead_and_head_ops_can() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        lead = _client_with_seed(session)
        ops = _client_with_seed(session)
        qc = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(lead, "lead@buybetter.ng")
        _login(ops, "ops@buybetter.ng")
        _login(qc, "qc@buybetter.ng")

        assert (
            processor.post(
                "/orders/print-batches",
                json={"order_operation_ids": [str(operation.id)], "note": "morning batch"},
            ).status_code
            == 200
        )
        assert processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "packed"}).status_code == 200
        assert qc.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "passed"}).status_code == 200

        blocked = processor.post(
            f"/orders/{operation.id}/override-status",
            json={"target_status": "picked", "note": "should fail"},
        )
        assert blocked.status_code == 403

        lead_reset = lead.post(
            f"/orders/{operation.id}/override-status",
            json={"target_status": "picked", "note": "return to qc hold"},
        )
        assert lead_reset.status_code == 200

        ops_reset = ops.post(
            f"/orders/{operation.id}/override-status",
            json={"target_status": "ready_to_pack", "note": "return to packing"},
        )
        assert ops_reset.status_code == 200


def test_finance_review_queue_is_only_visible_to_finance_roles() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        finance = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(finance, "finance@buybetter.ng")

        response = finance.post(
            f"/orders/{operation.id}/send-to-finance-review",
            json={"note": "payment reference mismatch"},
        )
        assert response.status_code == 200

        processor_queue = processor.get("/orders?bucket=finance_review")
        assert processor_queue.status_code == 403

        finance_queue = finance.get("/orders?bucket=finance_review")
        assert finance_queue.status_code == 200
        assert finance_queue.json()["items"][0]["id"] == str(operation.id)


def test_finance_all_queue_lists_all_orders_only_for_finance_roles() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        finance = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(finance, "finance@buybetter.ng")

        processor_queue = processor.get("/orders?bucket=finance_all")
        assert processor_queue.status_code == 403

        finance_queue = finance.get("/orders?bucket=finance_all")
        assert finance_queue.status_code == 200
        assert finance_queue.json()["total"] >= 1
        assert finance_queue.json()["items"][0]["id"] == str(operation.id)
        assert [row["key"] for row in finance_queue.json()["buckets"]] == [
            "finance_all",
            "finance_review",
            "payment_mismatch",
            "missing_reference",
            "pending_settlement",
            "settlement_exception",
            "refund_ready",
            "finance_refunds",
        ]


def test_finance_payment_mismatch_slice_uses_verification_status() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        finance = _client_with_seed(session)
        _login(finance, "finance@buybetter.ng")

        payment = finance.post(
            f"/orders/{operation.id}/payment-snapshots",
            json={
                "payment_provider_code": "paystack",
                "payment_method_code": "card",
                "provider_transaction_ref": "trx_mismatch",
                "amount_captured": "148477.78",
                "currency_code": "NGN",
                "payment_status": "success",
                "verification_status": "mismatch",
                "verification_source": "manual_review",
            },
        )
        assert payment.status_code == 200

        queue = finance.get("/orders?bucket=payment_mismatch")
        assert queue.status_code == 200
        assert queue.json()["items"][0]["id"] == str(operation.id)


def test_finance_missing_reference_slice_uses_verification_status() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        finance = _client_with_seed(session)
        _login(finance, "finance@buybetter.ng")

        payment = finance.post(
            f"/orders/{operation.id}/payment-snapshots",
            json={
                "payment_provider_code": "paystack",
                "payment_method_code": "card",
                "amount_captured": "148477.78",
                "currency_code": "NGN",
                "payment_status": "success",
                "verification_status": "missing_reference",
                "verification_source": "manual_review",
            },
        )
        assert payment.status_code == 200

        queue = finance.get("/orders?bucket=missing_reference")
        assert queue.status_code == 200
        assert queue.json()["items"][0]["id"] == str(operation.id)


def test_finance_note_is_recorded_in_timeline_and_restricted_to_finance_roles() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        finance = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(finance, "finance@buybetter.ng")

        blocked = processor.post(
            f"/orders/{operation.id}/finance-notes",
            json={"note": "processor should not write finance note"},
        )
        assert blocked.status_code == 403

        recorded = finance.post(
            f"/orders/{operation.id}/finance-notes",
            json={"note": "Payment trace reviewed against provider reference."},
        )
        assert recorded.status_code == 200

        timeline = finance.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert timeline.json()[0]["event_type"] == "finance_note_added"
        assert timeline.json()[0]["note"] == "Payment trace reviewed against provider reference."


def test_finance_settlement_slices_use_explicit_settlement_truth() -> None:
    with _build_session() as session:
        pending_operation = _seed_foundation(session)
        exception_operation = OrderOperation(
            external_order_ref="WOO-433737",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Bola Customer",
            currency_code="NGN",
            order_total_amount=Decimal("20000.00"),
            checkout_delivery_charge_amount=Decimal("2500.00"),
        )
        session.add(exception_operation)
        session.flush()
        session.add(
            OrderOperationLine(
                order_operation_id=exception_operation.id,
                external_line_ref="line-2",
                product_ref="sku:SKU-002",
                sku="SKU-002",
                product_name_snapshot="Body Spray",
                variant_name_snapshot="200ML",
                quantity_ordered=1,
                unit_price_amount=Decimal("20000.00"),
                line_total_amount=Decimal("20000.00"),
            )
        )
        session.commit()

        finance = _client_with_seed(session)
        _login(finance, "finance@buybetter.ng")

        pending_payment = finance.post(
            f"/orders/{pending_operation.id}/payment-snapshots",
            json={
                "payment_provider_code": "paystack",
                "payment_method_code": "card",
                "provider_transaction_ref": "trx_pending",
                "amount_captured": "148477.78",
                "currency_code": "NGN",
                "payment_status": "success",
                "verification_status": "verified",
                "verification_source": "woo_relay",
                "raw_reference_snapshot_json": {"settlement_status": "pending_settlement"},
            },
        )
        assert pending_payment.status_code == 200

        exception_payment = finance.post(
            f"/orders/{exception_operation.id}/payment-snapshots",
            json={
                "payment_provider_code": "seerbit",
                "payment_method_code": "card",
                "provider_transaction_ref": "trx_exception",
                "amount_captured": "20000.00",
                "currency_code": "NGN",
                "payment_status": "success",
                "verification_status": "verified",
                "verification_source": "woo_relay",
                "raw_reference_snapshot_json": {"settlement_status": "settlement_exception"},
            },
        )
        assert exception_payment.status_code == 200

        pending_queue = finance.get("/orders?bucket=pending_settlement")
        assert pending_queue.status_code == 200
        assert [row["id"] for row in pending_queue.json()["items"]] == [str(pending_operation.id)]

        exception_queue = finance.get("/orders?bucket=settlement_exception")
        assert exception_queue.status_code == 200
        assert [row["id"] for row in exception_queue.json()["items"]] == [str(exception_operation.id)]

        detail = finance.get(f"/orders/{exception_operation.id}")
        assert detail.status_code == 200
        assert detail.json()["payment_snapshots"][0]["settlement_status"] == "settlement_exception"


def test_finance_refund_ready_slice_requires_verified_target_and_approved_refund_case() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        finance = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(finance, "finance@buybetter.ng")

        payment = finance.post(
            f"/orders/{operation.id}/payment-snapshots",
            json={
                "payment_provider_code": "paystack",
                "payment_method_code": "card",
                "provider_transaction_ref": "trx_ready",
                "amount_captured": "148477.78",
                "currency_code": "NGN",
                "payment_status": "success",
                "verification_status": "verified",
                "verification_source": "woo_relay",
            },
        )
        assert payment.status_code == 200

        opened = processor.post(
            f"/orders/{operation.id}/resolution-cases",
            json={
                "resolution_type": "cancellation",
                "request_source": "customer_contact",
                "request_channel": "phone",
                "request_reason_code": "customer_changed_mind",
                "request_reason_note": "Cancel and refund before work starts.",
                "financial_effect_mode": "refund_required",
            },
        )
        assert opened.status_code == 200
        case_id = opened.json()["status"].removeprefix("resolution_case:")

        approved = finance.post(
            f"/resolution-cases/{case_id}/approve",
            json={"note": "refund target verified", "customer_visible_outcome": "Refund approved"},
        )
        assert approved.status_code == 200

        queue = finance.get("/orders?bucket=refund_ready")
        assert queue.status_code == 200
        assert queue.json()["items"][0]["id"] == str(operation.id)


def test_dispatch_handover_provider_update_and_delivery_cost_flow() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        tracker = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")
        _login(tracker, "tracker@buybetter.ng")

        processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        processor.post(f"/orders/{operation.id}/send-to-qc", json={"note": "packed"})
        qc.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "ready"})

        ready_deliveries = dispatch.get("/deliveries?bucket=ready")
        assert ready_deliveries.status_code == 200
        assert ready_deliveries.json()["total"] == 1

        assignment_options = dispatch.get(f"/deliveries/{operation.id}/assignment-options")
        assert assignment_options.status_code == 200
        assert assignment_options.json()["required_fulfillment_method_code"] == "provider_delivery"
        assert [item["provider_code"] for item in assignment_options.json()["items"]] == ["fez", "island_only"]

        assigned = dispatch.post(
            f"/deliveries/{operation.id}/assign-provider",
            json={"provider_code": "fez", "estimated_delivery_cost_amount": "3000.00", "note": "Call customer before arrival."},
        )
        assert assigned.status_code == 200
        assignment_id = assigned.json()["status"].removeprefix("provider_assignment:")

        cost_before_handover = dispatch.post(
            f"/deliveries/{operation.id}/delivery-cost",
            json={"provider_assignment_id": assignment_id, "actual_delivery_cost_amount": "3200.00"},
        )
        assert cost_before_handover.status_code == 403

        handover = dispatch.post(
            f"/deliveries/{operation.id}/handover",
            json={"handover_mode": "provider_dispatch", "handover_party_type": "provider", "handover_party_ref": "FEZ"},
        )
        assert handover.status_code == 200

        handover_timeline = dispatch.get(f"/orders/{operation.id}/timeline")
        assert handover_timeline.status_code == 200
        assert [row["event_type"] for row in handover_timeline.json()[:2]] == [
            "handover_recorded",
            "delivery_dispatch_notification_requested",
        ]
        assert "standard delivery" in handover_timeline.json()[1]["note"].lower()
        assert "fez" in handover_timeline.json()[1]["note"].lower()

        in_progress = tracker.get("/deliveries?bucket=in_progress")
        assert in_progress.status_code == 200
        assert in_progress.json()["items"][0]["id"] == str(operation.id)

        delivery_cost = tracker.post(
            f"/deliveries/{operation.id}/delivery-cost",
            json={"provider_assignment_id": assignment_id, "actual_delivery_cost_amount": "3200.00"},
        )
        assert delivery_cost.status_code == 200

        delivered = tracker.post(
            f"/deliveries/{operation.id}/status-updates",
            json={
                "provider_code": "fez",
                "provider_assignment_id": assignment_id,
                "update_source_type": "provider_form",
                "provider_status_code": "delivered",
                "mapped_internal_status": "delivered",
                "submitted_by_ref": "fez-rider-1",
                "submitted_by_display": "Fez Rider",
                "status_note": "Delivered to customer",
                "actual_delivery_cost_amount": "3200.00",
            },
        )
        assert delivered.status_code == 200

        completed = tracker.get("/deliveries?bucket=completed")
        assert completed.status_code == 200
        assert completed.json()["items"][0]["current_status"] == "delivered"
        detail = tracker.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["assignments"][0]["actual_delivery_cost_amount"] == "3200.00"


def test_delivery_customer_comms_history_is_exposed_after_handover(monkeypatch) -> None:
    with _build_session() as session:
        _mock_ymir_customer_comms(monkeypatch, session)
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")

        processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        processor.post(f"/orders/{operation.id}/send-to-qc", json={"note": "packed"})
        qc.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "ready"})
        assigned = dispatch.post(f"/deliveries/{operation.id}/assign-provider", json={"provider_code": "fez"})
        assert assigned.status_code == 200
        handover = dispatch.post(
            f"/deliveries/{operation.id}/handover",
            json={"handover_mode": "provider_dispatch", "handover_party_type": "provider", "handover_party_ref": "FEZ"},
        )
        assert handover.status_code == 200

        comms = dispatch.get(f"/orders/{operation.id}/customer-comms")
        assert comms.status_code == 200
        body = comms.json()
        assert body["status"] == "available"
        assert body["summary"]["total_notifications"] == 1
        assert body["summary"]["retryable"] == 1
        assert body["items"][0]["event_type"] == "delivery_dispatch_notification_requested"
        assert body["items"][0]["subject"] == "Your order is on the way"
        assert body["items"][0]["can_retry"] is True


def test_provider_workspace_status_updates_are_logged_with_provider_actor_type() -> None:
    with _build_session() as session:
        bootstrap_auth(
            session,
            settings=RuntimeSettings(
                bootstrap_users_json="""
                [
                  {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]},
                  {"email":"provider@buybetter.ng","name":"Freightliner Ops","password":"secret","role_codes":["provider_user"],"provider_code":"freightliner"}
                ]
                """
            ),
        )
        route = FulfillmentRoute(
            route_code="standard_delivery",
            route_name="Standard Delivery",
            handover_mode="provider_dispatch",
            provider_fulfillment_method_code="provider_delivery",
            requires_provider_assignment=True,
        )
        area = DeliveryArea(
            store_code="woocommerce",
            delivery_area_code="lekki",
            state_code="LA",
            city_label="Lekki",
            zone_group_code="lagos_island",
        )
        provider = Provider(
            provider_code="freightliner",
            provider_name="Freightliner Logistics",
            provider_mode="sheet_update",
            requires_manual_update=True,
            service_codes=["standard"],
            coverage_codes=["lagos_island"],
            fulfillment_method_codes=["provider_delivery"],
            approval_status="approved",
        )
        operation = OrderOperation(
            external_order_ref="WOO-PROVIDER-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            service_level_code="standard",
            coverage_code="lagos_island",
            delivery_area_code="lekki",
            state_code="LA",
            current_status="in_progress",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Provider Customer",
            currency_code="NGN",
            order_total_amount=Decimal("12000.00"),
            placed_at=datetime.now(UTC) - timedelta(hours=3),
            latest_operational_event_at=datetime.now(UTC) - timedelta(minutes=30),
        )
        session.add_all([route, area, provider, operation])
        session.flush()
        session.add(
            OrderOperationLine(
                order_operation_id=operation.id,
                external_line_ref="provider-line-1",
                product_ref="sku:PROVIDER-001",
                sku="PROVIDER-001",
                product_name_snapshot="Provider Test Item",
                variant_name_snapshot=None,
                quantity_ordered=1,
                unit_price_amount=Decimal("12000.00"),
                line_total_amount=Decimal("12000.00"),
            )
        )
        session.flush()
        session.add(
            ProviderAssignment(
                order_operation_id=operation.id,
                provider_code="freightliner",
                provider_mode="sheet_update",
                assignment_status="assigned",
                assigned_by="dispatch@buybetter.ng",
                assigned_at=datetime.now(UTC) - timedelta(minutes=20),
                note="Use the estate service gate.",
            )
        )
        session.add(
            HandoverRecord(
                order_operation_id=operation.id,
                handover_mode="provider_dispatch",
                handover_party_type="provider",
                handover_party_ref="Freightliner",
                handover_status="completed",
                handed_over_by="dispatch@buybetter.ng",
                handed_over_at=datetime.now(UTC) - timedelta(minutes=15),
                note="Ready for provider dispatch.",
            )
        )
        session.commit()

        provider_client = _client_with_seed(session)
        _login(provider_client, "provider@buybetter.ng")

        workspace_orders = provider_client.get("/provider-workspace/orders")
        assert workspace_orders.status_code == 200
        assert workspace_orders.json()["items"][0]["provider_instruction"] == "Use the estate service gate."

        status_update = provider_client.post(
            f"/provider-workspace/orders/{operation.id}/status-update",
            json={
                "provider_status_code": "customer_unavailable",
                "note": "Could not reach customer on first attempt.",
            },
        )
        assert status_update.status_code == 200

        session.refresh(operation)
        assert operation.current_status == "delivery_exception"

        latest_event = (
            session.query(FulfillmentEvent)
            .filter(
                FulfillmentEvent.order_operation_id == operation.id,
                FulfillmentEvent.event_type == "provider_status_updated",
            )
            .order_by(FulfillmentEvent.occurred_at.desc())
            .first()
        )
        assert latest_event is not None
        assert latest_event.actor_type == "provider"
        assert latest_event.actor_ref == "provider@buybetter.ng"


def test_pickup_ready_notification_posts_to_ymir_when_pickup_order_is_marked_ready(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class _Response:
        def raise_for_status(self) -> None:
            return None

    def fake_post(url, *, json, headers, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        captured["timeout"] = timeout
        return _Response()

    monkeypatch.setattr(
        "app.services.operations.get_settings",
        lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.test", ymir_api_token="secret"),
    )
    monkeypatch.setattr("app.services.operations.httpx.post", fake_post)

    with _build_session() as session:
        bootstrap_auth(
            session,
            settings=RuntimeSettings(
                bootstrap_users_json="""
                [
                  {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]},
                  {"email":"qc@buybetter.ng","name":"QC","password":"secret","role_codes":["qc_operator"]},
                  {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]}
                ]
                """
            ),
        )
        route = FulfillmentRoute(
            route_code="pickup_lekki_store",
            route_name="Lekki Store Pickup",
            handover_mode="pickup",
            provider_fulfillment_method_code="store_pickup",
            requires_provider_assignment=False,
        )
        operation = OrderOperation(
            external_order_ref="WOO-PICKUP-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="pickup_lekki_store",
            service_level_code="pickup",
            current_status="ready_to_pack",
            payment_state="cleared",
            is_actionable=True,
            customer_ref="pickup@example.com",
            customer_name_snapshot="Pickup Customer",
            currency_code="NGN",
            order_total_amount=Decimal("15000.00"),
            placed_at=datetime(2026, 8, 3, 10, 15, tzinfo=UTC),
        )
        session.add_all([route, operation])
        session.flush()
        session.add(
            OrderOperationLine(
                order_operation_id=operation.id,
                external_line_ref="pickup-line-1",
                product_ref="sku:PICKUP-001",
                sku="PICKUP-001",
                product_name_snapshot="Laneige Water Sleeping Mask",
                variant_name_snapshot="70ML",
                quantity_ordered=1,
                unit_price_amount=Decimal("15000.00"),
                line_total_amount=Decimal("15000.00"),
            )
        )
        session.commit()

        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")

        assert processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "picked"}).status_code == 200
        marked = qc.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "ready for collection"})
        assert marked.status_code == 200

        timeline = qc.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert timeline.json()[0]["event_type"] == "pickup_ready_email_requested"

        assert captured == {}, "Staff actions must commit before the outbound HTTP call"
        from app.services.notification_handoff import deliver_pending_notifications
        deliver_pending_notifications(session)

    assert captured["url"] == "https://ymir.test/internal/notifications/cart-titan/fulfillment"
    assert captured["headers"] == {"Authorization": "Bearer secret"}
    assert captured["json"]["event_type"] == "pickup_ready"
    assert captured["json"]["source_ref"] == "woo_order:WOO-PICKUP-1"
    assert captured["json"]["recipient"] == {"email": "pickup@example.com", "name": "Pickup Customer"}
    assert captured["json"]["payload"]["store"]["name"] == "Lekki Store Pickup"
    assert captured["json"]["payload"]["fulfillment"]["pickup_store"] == "Lekki Store Pickup"


def test_delivery_dispatched_notification_posts_real_handover_timestamp_to_ymir(monkeypatch) -> None:
    captured: dict[str, object] = {}
    fixed_handover_at = datetime(2026, 8, 3, 20, 56, tzinfo=UTC)

    class _Response:
        def raise_for_status(self) -> None:
            return None

    def fake_post(url, *, json, headers, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        captured["timeout"] = timeout
        return _Response()

    def fixed_create_handover_record(db, row):
        row.handed_over_at = fixed_handover_at
        return repo_create_handover_record(db, row)

    monkeypatch.setattr(
        "app.services.operations.get_settings",
        lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.test", ymir_api_token="secret"),
    )
    monkeypatch.setattr("app.services.operations.httpx.post", fake_post)
    monkeypatch.setattr("app.services.operations.create_handover_record", fixed_create_handover_record)

    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")

        assert processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]}).status_code == 200
        assert processor.post(f"/orders/{operation.id}/send-to-qc", json={"note": "packed"}).status_code == 200
        assert qc.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "ready"}).status_code == 200

        assigned = dispatch.post(
            f"/deliveries/{operation.id}/assign-provider",
            json={"provider_code": "fez", "provider_mode": "sheet_update", "estimated_delivery_cost_amount": "3000.00"},
        )
        assert assigned.status_code == 200

        handover = dispatch.post(
            f"/deliveries/{operation.id}/handover",
            json={"handover_mode": "provider_dispatch", "handover_party_type": "provider", "handover_party_ref": "FEZ"},
        )
        assert handover.status_code == 200
        handover_row = session.get(HandoverRecord, UUID(handover.json()["status"].removeprefix("handover:")))
        assert handover_row is not None
        assert handover_row.handed_over_at.strftime("%Y-%m-%d %H:%M") == fixed_handover_at.strftime("%Y-%m-%d %H:%M")

        timeline = dispatch.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert timeline.json()[1]["event_type"] == "delivery_dispatch_notification_requested"

        assert captured == {}, "Staff actions must commit before the outbound HTTP call"
        from app.services.notification_handoff import deliver_pending_notifications
        deliver_pending_notifications(session)

    assert captured["url"] == "https://ymir.test/internal/notifications/cart-titan/fulfillment"
    assert captured["json"]["event_type"] == "delivery_dispatched"
    assert captured["json"]["source_ref"] == "woo_order:WOO-433736"
    assert captured["json"]["recipient"] == {"email": "ada@example.com", "name": "Ada Customer"}
    assert captured["json"]["payload"]["delivery"]["provider_name"] == "Fez"
    assert captured["json"]["payload"]["fulfillment"]["dispatched_at"] == "2026-08-03 08:56 PM UTC"


def test_resolution_case_moves_order_out_of_operational_queue() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        opened = processor.post(
            f"/orders/{operation.id}/resolution-cases",
            json={
                "resolution_type": "cancellation",
                "request_source": "customer_contact",
                "request_channel": "whatsapp",
                "request_reason_code": "customer_changed_mind",
                "request_reason_note": "Customer requested cancellation before picking started.",
                "financial_effect_mode": "refund_required",
            },
        )
        assert opened.status_code == 200

        needs_printing = processor.get("/orders?bucket=needs_printing")
        assert needs_printing.status_code == 200
        assert needs_printing.json()["items"] == []

        resolution = processor.get("/orders?bucket=needs_resolution")
        assert resolution.status_code == 200
        assert resolution.json()["items"][0]["id"] == str(operation.id)

        detail = processor.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["resolutions"][0]["resolution_type"] == "cancellation"


def test_payment_verified_refund_case_requires_finance_and_verified_outcome() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.payment_state = "on_hold"
        operation.is_actionable = False
        session.commit()
        processor = _client_with_seed(session)
        finance = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(finance, "finance@buybetter.ng")

        held = processor.get("/orders?bucket=needs_printing")
        assert held.status_code == 200
        held_body = held.json()
        assert held_body["items"] == []
        held_needs_printing_bucket = next(row for row in held_body["buckets"] if row["key"] == "needs_printing")
        assert held_needs_printing_bucket["count"] == 0

        payment = finance.post(
            f"/orders/{operation.id}/payment-snapshots",
            json={
                "payment_provider_code": "paystack",
                "payment_method_code": "card",
                "provider_transaction_ref": "trx_433736",
                "provider_payment_id": "paystack:433736",
                "merchant_reference": "WOO-433736",
                "amount_captured": "148477.78",
                "currency_code": "NGN",
                "payment_status": "success",
                "verification_status": "verified",
                "verification_source": "woo_relay",
            },
        )
        assert payment.status_code == 200

        unblocked = processor.get("/orders?bucket=needs_printing")
        assert unblocked.status_code == 200
        assert unblocked.json()["items"][0]["blocked_reason"] is None

        opened = processor.post(
            f"/orders/{operation.id}/resolution-cases",
            json={
                "resolution_type": "cancellation",
                "request_source": "customer_contact",
                "request_channel": "phone",
                "request_reason_code": "customer_changed_mind",
                "request_reason_note": "Cancel and refund before work starts.",
                "financial_effect_mode": "refund_required",
            },
        )
        assert opened.status_code == 200
        case_id = opened.json()["status"].removeprefix("resolution_case:")

        processor_approval = processor.post(
            f"/resolution-cases/{case_id}/approve",
            json={"note": "processor should not approve refund"},
        )
        assert processor_approval.status_code == 403

        finance_approval = finance.post(
            f"/resolution-cases/{case_id}/approve",
            json={"note": "refund target verified", "customer_visible_outcome": "Refund approved"},
        )
        assert finance_approval.status_code == 200

        effect = finance.post(
            f"/resolution-cases/{case_id}/effects",
            json={
                "effect_type": "refund",
                "effect_status": "succeeded",
                "target_system": "paystack",
                "target_reference": "trx_433736",
                "note": "Refund completed in provider rail.",
            },
        )
        assert effect.status_code == 200
        assert effect.json()["order_operation_id"] == str(operation.id)

        assert processor.get("/orders?bucket=closed").status_code == 404
        held = processor.get("/orders?bucket=needs_resolution")
        assert held.status_code == 200
        assert held.json()["items"][0]["current_status"] == "needs_resolution"
        refunds = finance.get("/orders?bucket=finance_refunds")
        assert refunds.status_code == 200
        assert refunds.json()["items"][0]["refund_summary"]["status"] == "reported"

        detail = finance.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["payment_snapshots"][0]["provider_transaction_ref"] == "trx_433736"


def test_unresolved_delivery_area_blocks_printing_until_mapping_is_fixed() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.coverage_code = None
        operation.delivery_area_code = "mystery_area"
        operation.state_code = "LA"
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        queue = processor.get("/orders?bucket=needs_reconciliation")
        assert queue.status_code == 200
        assert queue.json()["items"][0]["blocked_reason"] == "Delivery area mapping required before printing."

        blocked = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        assert blocked.status_code == 409
        assert blocked.json()["detail"] == "only needs-printing orders can be printed"


def test_print_batch_rejects_order_without_commercial_lines() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id).delete(
            synchronize_session=False
        )
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        blocked = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})

        assert blocked.status_code == 409
        assert blocked.json()["detail"] == "commercial snapshot required before printing"


def test_customer_service_can_retry_source_reconciliation_for_held_woo_order(monkeypatch) -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "needs_reconciliation"
        operation.is_actionable = False
        operation.order_total_amount = Decimal("0")
        operation.reconciliation_block_reasons = ["zero_order_total"]
        session.commit()

        def fake_source_reconciliation(held_operation):
            assert held_operation.id == operation.id
            return SourceReconciliationResult(
                status="available",
                source_ref=f"woo_order:{operation.external_order_ref}",
                envelope={
                    "channel_code": "ECOM",
                    "external_id": operation.external_order_ref,
                    "canonical_ref": f"woo_order:{operation.external_order_ref}",
                    "occurred_at": "2026-08-22T10:00:00",
                    "source_system": "woocommerce",
                    "payload": {
                        "external_order_id": operation.external_order_ref,
                        "occurred_at": "2026-08-22T10:00:00",
                        "payment_state": "captured",
                        "is_actionable": True,
                        "total": 9250,
                        "customer": {"name": "Ada Customer", "email": "ada@example.com"},
                        "line_items": [
                            {"id": "line-1", "sku": "SKU-001", "quantity": 1, "unit_price": 9250, "name": "Nivea Cream"}
                        ],
                    },
                },
            )

        monkeypatch.setattr("app.services.ymir_ingest.fetch_source_reconciliation_envelope", fake_source_reconciliation)
        cs = _client_with_seed(session)
        _login(cs, "cs@buybetter.ng")

        me = cs.get("/auth/me")
        assert "order.reconciliation.retry" in me.json()["permissions"]
        assert "refund.approve" not in me.json()["permissions"]
        assert "order.status.override" not in me.json()["permissions"]

        response = cs.post(f"/orders/{operation.id}/source-reconciliation/retry")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "fixed"
        assert body["current_status"] == "needs_printing"
        assert body["is_actionable"] is True
        assert body["block_reasons"] == []
        session.refresh(operation)
        assert operation.current_status == "needs_printing"
        assert operation.order_total_amount == Decimal("9250")
        assert operation.reconciliation_block_reasons == []


def test_source_reconciliation_retry_returns_unavailable_without_releasing_order(monkeypatch) -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "needs_reconciliation"
        operation.is_actionable = False
        operation.order_total_amount = Decimal("0")
        operation.reconciliation_block_reasons = ["zero_order_total"]
        session.commit()

        monkeypatch.setattr(
            "app.services.ymir_ingest.fetch_source_reconciliation_envelope",
            lambda held_operation: SourceReconciliationResult(
                status="unavailable",
                source_ref=f"woo_order:{held_operation.external_order_ref}",
                reason="Ymir source reconciliation is temporarily unavailable.",
            ),
        )
        cs = _client_with_seed(session)
        _login(cs, "cs@buybetter.ng")

        response = cs.post(f"/orders/{operation.id}/source-reconciliation/retry")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "unavailable"
        assert body["current_status"] == "needs_reconciliation"
        assert body["is_actionable"] is False
        assert body["block_reasons"] == ["zero_order_total"]
        assert body["message"] == "Ymir source reconciliation is temporarily unavailable."
        session.refresh(operation)
        assert operation.current_status == "needs_reconciliation"
        assert operation.reconciliation_block_reasons == ["zero_order_total"]


def test_source_reconciliation_retry_is_permission_gated_for_processors() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "needs_reconciliation"
        operation.is_actionable = False
        operation.reconciliation_block_reasons = ["zero_order_total"]
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.post(f"/orders/{operation.id}/source-reconciliation/retry")

        assert response.status_code == 403


def test_customer_service_cannot_approve_zero_value_exception() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "needs_reconciliation"
        operation.is_actionable = False
        operation.order_total_amount = Decimal("0")
        operation.reconciliation_block_reasons = ["missing_positive_line_total", "zero_order_total"]
        for line in session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id):
            line.unit_price_amount = Decimal("0")
            line.line_total_amount = Decimal("0")
        session.commit()

        cs = _client_with_seed(session)
        _login(cs, "cs@buybetter.ng")

        response = cs.post(
            f"/orders/{operation.id}/zero-value-exception/approve",
            json={"reason_code": "replacement", "note": "Approved replacement for damaged item."},
        )

        assert response.status_code == 403
        session.refresh(operation)
        assert operation.approved_zero_value_exception is False
        assert operation.current_status == "needs_reconciliation"


def test_finance_lead_can_approve_zero_value_exception_and_order_can_print() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "needs_reconciliation"
        operation.payment_state = "pending"
        operation.is_actionable = False
        operation.order_total_amount = Decimal("0")
        operation.reconciliation_block_reasons = ["missing_positive_line_total", "zero_order_total"]
        for line in session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id):
            line.unit_price_amount = Decimal("0")
            line.line_total_amount = Decimal("0")
        session.commit()

        finance = _client_with_seed(session)
        _login(finance, "finance@buybetter.ng")

        approved = finance.post(
            f"/orders/{operation.id}/zero-value-exception/approve",
            json={"reason_code": "replacement", "note": "Replacement order approved after damaged package report."},
        )

        assert approved.status_code == 200
        body = approved.json()
        assert body["status"] == "approved"
        assert body["current_status"] == "needs_printing"
        assert body["is_actionable"] is True
        assert body["approved_zero_value_exception"] is True
        assert body["reason_code"] == "replacement"
        assert body["approved_by"] == "finance@buybetter.ng"
        assert body["remaining_block_reasons"] == []

        detail = finance.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["approved_zero_value_exception"] is True
        assert detail.json()["zero_value_exception_reason_code"] == "replacement"
        assert detail.json()["zero_value_exception_approved_by"] == "finance@buybetter.ng"

        printed = finance.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        assert printed.status_code == 403

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        printed = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        assert printed.status_code == 200

        events = session.query(FulfillmentEvent).filter(FulfillmentEvent.order_operation_id == operation.id).all()
        approval_events = [event for event in events if event.event_type == "zero_value_exception_approved"]
        assert len(approval_events) == 1
        assert approval_events[0].actor_ref == "finance@buybetter.ng"
        assert "replacement" in (approval_events[0].note or "")


def test_unapproved_zero_value_order_remains_blocked_from_printing() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "needs_printing"
        operation.payment_state = "cleared"
        operation.is_actionable = True
        operation.order_total_amount = Decimal("0")
        operation.reconciliation_block_reasons = []
        for line in session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id):
            line.unit_price_amount = Decimal("0")
            line.line_total_amount = Decimal("0")
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        blocked = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})

        assert blocked.status_code == 409
        assert blocked.json()["detail"] == "positive line total required before printing"


def test_head_ops_can_approve_zero_value_exception() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "needs_reconciliation"
        operation.is_actionable = False
        operation.order_total_amount = Decimal("0")
        operation.reconciliation_block_reasons = ["zero_order_total"]
        session.commit()

        ops = _client_with_seed(session)
        _login(ops, "ops@buybetter.ng")

        approved = ops.post(
            f"/orders/{operation.id}/zero-value-exception/approve",
            json={"reason_code": "goodwill", "note": "Goodwill correction approved by Head Ops."},
        )

        assert approved.status_code == 200
        assert approved.json()["approved_by"] == "ops@buybetter.ng"
        session.refresh(operation)
        assert operation.approved_zero_value_exception is True
        assert operation.current_status == "needs_printing"


def test_zero_value_exception_approval_requires_real_items_and_reason() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "needs_reconciliation"
        operation.is_actionable = False
        operation.order_total_amount = Decimal("0")
        operation.reconciliation_block_reasons = ["missing_line_items", "zero_order_total"]
        session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id).delete(
            synchronize_session=False
        )
        session.commit()

        finance = _client_with_seed(session)
        _login(finance, "finance@buybetter.ng")

        missing_reason = finance.post(
            f"/orders/{operation.id}/zero-value-exception/approve",
            json={"reason_code": "unknown", "note": "Trying invalid reason."},
        )
        assert missing_reason.status_code == 422

        missing_lines = finance.post(
            f"/orders/{operation.id}/zero-value-exception/approve",
            json={"reason_code": "correction", "note": "Correction but no items are attached."},
        )

        assert missing_lines.status_code == 409
        assert missing_lines.json()["detail"] == "line items are required before zero-value approval"
        session.refresh(operation)
        assert operation.approved_zero_value_exception is False
        assert operation.current_status == "needs_reconciliation"


def test_pickup_and_locker_orders_do_not_require_delivery_coverage_before_printing() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.service_level_code = "pickup"
        operation.coverage_code = None
        operation.delivery_area_code = "lekki_store_pickup"
        operation.state_code = "LA"
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        queue = processor.get("/orders?bucket=needs_printing")
        assert queue.status_code == 200
        assert queue.json()["items"][0]["blocked_reason"] is None

        batch = processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]})
        assert batch.status_code == 200


def test_store_pickup_ready_flow_is_permission_gated_and_completes_without_provider_assignment() -> None:
    with _build_session() as session:
        bootstrap_auth(
            session,
            settings=RuntimeSettings(
                bootstrap_users_json="""
                [
                  {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]},
                  {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]}
                ]
                """
            ),
        )
        route = FulfillmentRoute(
            route_code="pickup_lekki_store",
            route_name="Lekki Store Pickup",
            handover_mode="pickup",
            provider_fulfillment_method_code="store_pickup",
            requires_provider_assignment=False,
        )
        operation = OrderOperation(
            external_order_ref="WOO-PICKUP-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="pickup_lekki_store",
            service_level_code="pickup",
            current_status="ready",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Pickup Customer",
            currency_code="NGN",
            order_total_amount=Decimal("15000.00"),
            placed_at=datetime.now(UTC) - timedelta(hours=6),
            latest_operational_event_at=datetime.now(UTC) - timedelta(hours=1),
        )
        session.add_all([route, operation])
        session.commit()

        processor = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")

        blocked = processor.post(
            f"/deliveries/{operation.id}/pickup-notification",
            json={"note": "Pickup ready at Lekki store."},
        )
        assert blocked.status_code == 403

        detail = dispatch.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["fulfillment_method_code"] == "store_pickup"
        assert detail.json()["fulfillment_label"] == "Pickup"
        assert detail.json()["fulfillment_option_label"] == "Lekki Store Pickup"
        assert detail.json()["pickup_location_label"] == "Lekki Store Pickup"
        assert detail.json()["pickup_readiness_policy"] == "immediate"
        assert detail.json()["pickup_availability_state"] == "available"
        assert detail.json()["pickup_available"] is True

        options = dispatch.get(f"/deliveries/{operation.id}/assignment-options")
        assert options.status_code == 200
        assert options.json()["required_fulfillment_method_code"] == "store_pickup"
        assert options.json()["items"] == []

        notified = dispatch.post(
            f"/deliveries/{operation.id}/pickup-notification",
            json={"note": "Pickup ready at Lekki store."},
        )
        assert notified.status_code == 200

        collected = dispatch.post(
            f"/deliveries/{operation.id}/collect",
            json={
                "note": "Picked up by Ada Buyer · Released by Dispatch · Pickup confirmation accepted by recipient · ID checked"
            },
        )
        assert collected.status_code == 200

        completed = dispatch.get("/deliveries?bucket=completed")
        assert completed.status_code == 200
        assert completed.json()["items"][0]["current_status"] == "pickup_completed"

        completed_lookup = dispatch.get("/pickup-workspace/orders/lookup?order_reference=WOO-PICKUP-1")
        assert completed_lookup.status_code == 200
        completed_lookup_body = completed_lookup.json()
        assert completed_lookup_body["current_status"] == "pickup_completed"
        assert completed_lookup_body["pickup_availability_state"] == "collected"
        assert completed_lookup_body["pickup_completed_at"] is not None
        assert completed_lookup_body["pickup_completed_by"] == "dispatch@buybetter.ng"
        assert completed_lookup_body["pickup_completion_note"] == (
            "Picked up by Ada Buyer · Released by Dispatch · Pickup confirmation accepted by recipient · ID checked"
        )

        duplicate_collect = dispatch.post(
            f"/deliveries/{operation.id}/collect",
            json={"note": "Second pickup attempt"},
        )
        assert duplicate_collect.status_code == 409

        timeline = dispatch.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert [row["event_type"] for row in timeline.json()[:2]] == ["pickup_completed", "pickup_ready_email_requested"]


def test_store_pickup_can_change_to_customer_requested_delivery() -> None:
    with _build_session() as session:
        bootstrap_auth(session, settings=RuntimeSettings(bootstrap_users_json='[{"email":"dispatch@example.com","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]}]'))
        session.add_all([
            FulfillmentRoute(route_code="test_store", route_name="Lekki Store", handover_mode="pickup", provider_fulfillment_method_code="store_pickup"),
            FulfillmentRoute(route_code="sandbox_delivery", route_name="Sandbox delivery", handover_mode="manual"),
        ])
        order = OrderOperation(external_order_ref="PICKUP-CHANGE", storefront_code="sandbox", channel_code="ECOM", route_code="test_store", current_status="ready", payment_state="cleared", is_actionable=True, customer_name_snapshot="Test customer", currency_code="NGN", order_total_amount=Decimal("1000"))
        session.add(order)
        session.commit()
        client = _client_with_seed(session)
        _login(client, "dispatch@example.com")
        payload = {"address": "10 Test Street, Lagos", "fee": "1500.00", "customer_confirmed": False}
        assert client.post(f"/deliveries/{order.id}/pickup-to-delivery", json=payload).status_code == 422
        payload["customer_confirmed"] = True
        assert client.post(f"/deliveries/{order.id}/pickup-to-delivery", json=payload).status_code == 200
        session.refresh(order)
        assert order.route_code == "sandbox_delivery"
        assert order.delivery_address_line_1 == "10 Test Street, Lagos"
        assert order.fulfillment_override["previous"]["route_code"] == "test_store"
        assert order.fulfillment_override["delivery_fee"] == "1500.00"
        assert order.fulfillment_override["fee_payment_status"] == "not_verified"
        assert client.post(f"/deliveries/{order.id}/pickup-to-delivery", json=payload).status_code == 409


def test_surulere_pickup_waits_for_store_arrival_before_notification_and_collection() -> None:
    with _build_session() as session:
        bootstrap_auth(
            session,
            settings=RuntimeSettings(
                bootstrap_users_json="""
                [
                  {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]},
                  {"email":"qc@buybetter.ng","name":"QC","password":"secret","role_codes":["qc_operator"]},
                  {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]}
                ]
                """
            ),
        )
        route = FulfillmentRoute(
            route_code="pickup_surulere_store",
            route_name="Surulere Store Pickup",
            handover_mode="pickup",
            provider_fulfillment_method_code="store_pickup",
            pickup_readiness_policy="arrival_required",
            requires_provider_assignment=False,
        )
        operation = OrderOperation(
            external_order_ref="WOO-SURULERE-PICKUP-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="pickup_surulere_store",
            service_level_code="pickup",
            pickup_location_code="surulere_store",
            pickup_location_label="Surulere store",
            current_status="ready_to_pack",
            payment_state="cleared",
            is_actionable=True,
            customer_ref="pickup@example.com",
            customer_name_snapshot="Pickup Customer",
            currency_code="NGN",
            order_total_amount=Decimal("15000.00"),
            placed_at=datetime.now(UTC) - timedelta(hours=6),
        )
        session.add_all([route, operation])
        session.flush()
        session.add(
            OrderOperationLine(
                order_operation_id=operation.id,
                external_line_ref="surulere-line-1",
                product_ref="sku:PICKUP-001",
                sku="PICKUP-001",
                product_name_snapshot="Laneige Water Sleeping Mask",
                variant_name_snapshot="70ML",
                quantity_ordered=1,
                unit_price_amount=Decimal("15000.00"),
                line_total_amount=Decimal("15000.00"),
            )
        )
        session.commit()

        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")

        assert processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "picked"}).status_code == 200
        marked = qc.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "ready for transfer"})
        assert marked.status_code == 200

        detail = dispatch.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["current_status"] == "ready"
        assert detail.json()["pickup_location_code"] == "surulere_store"
        assert detail.json()["pickup_location_label"] == "Surulere Store Pickup"
        assert detail.json()["pickup_readiness_policy"] == "arrival_required"
        assert detail.json()["pickup_availability_state"] == "arrival_pending"
        assert detail.json()["pickup_available"] is False

        notified_too_early = dispatch.post(
            f"/deliveries/{operation.id}/pickup-notification",
            json={"note": "Pickup ready at Surulere."},
        )
        assert notified_too_early.status_code == 409
        assert "must arrive at Surulere store" in notified_too_early.json()["detail"]

        collected_too_early = dispatch.post(
            f"/deliveries/{operation.id}/collect",
            json={"note": "Collected by customer."},
        )
        assert collected_too_early.status_code == 409

        lookup_too_early = dispatch.get("/pickup-workspace/orders/lookup?order_reference=WOO-SURULERE-PICKUP-1")
        assert lookup_too_early.status_code == 409

        assert dispatch.post(f"/deliveries/{operation.id}/pickup-arrival", json={"note": "Too early"}).status_code == 409
        shipped = dispatch.post(f"/deliveries/{operation.id}/ship-to-surulere", json={"note": "On the way"})
        assert shipped.status_code == 200
        assert dispatch.post(f"/deliveries/{operation.id}/ship-to-surulere", json={}).status_code == 409
        arrived = dispatch.post(
            f"/deliveries/{operation.id}/pickup-arrival",
            json={"note": "Arrived at Surulere store."},
        )
        assert arrived.status_code == 200

        refreshed = dispatch.get(f"/orders/{operation.id}")
        assert refreshed.status_code == 200
        assert refreshed.json()["pickup_availability_state"] == "available"
        assert refreshed.json()["pickup_available"] is True

        lookup = dispatch.get("/pickup-workspace/orders/lookup?order_reference=WOO-SURULERE-PICKUP-1")
        assert lookup.status_code == 200
        assert lookup.json()["pickup_location_code"] == "surulere_store"
        assert lookup.json()["pickup_readiness_policy"] == "arrival_required"
        assert lookup.json()["pickup_availability_state"] == "available"

        notified = dispatch.post(
            f"/deliveries/{operation.id}/pickup-notification",
            json={"note": "Pickup ready at Surulere."},
        )
        assert notified.status_code == 200

        collected = dispatch.post(
            f"/deliveries/{operation.id}/collect",
            json={"note": "Collected by customer."},
        )
        assert collected.status_code == 200

        timeline = dispatch.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        event_types = [row["event_type"] for row in timeline.json()]
        assert "pickup_transfer_required" in event_types
        assert "pickup_arrived_at_location" in event_types
        assert "pickup_ready_email_requested" in event_types


def test_orders_queue_exposes_fulfillment_labels_and_filters() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        pickup_route = FulfillmentRoute(
            route_code="pickup_surulere_store",
            route_name="Surulere Store Pickup",
            handover_mode="pickup",
            provider_fulfillment_method_code="store_pickup",
            requires_provider_assignment=False,
        )
        pickup_operation = OrderOperation(
            external_order_ref="WOO-PICKUP-QUEUE-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="pickup_surulere_store",
            service_level_code="pickup",
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Pickup Queue Customer",
            currency_code="NGN",
            order_total_amount=Decimal("19000.00"),
            latest_operational_event_at=datetime.now(UTC) - timedelta(minutes=5),
        )
        same_day_operation = OrderOperation(
            external_order_ref="WOO-SAME-DAY-QUEUE-1",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            service_level_code="same_day",
            coverage_code="lagos_mainland",
            delivery_area_code="yaba",
            state_code="LA",
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Same Day Queue Customer",
            currency_code="NGN",
            order_total_amount=Decimal("21000.00"),
            latest_operational_event_at=datetime.now(UTC) - timedelta(minutes=10),
        )
        session.add_all([pickup_route, pickup_operation, same_day_operation])
        session.flush()
        session.add_all(
            [
                OrderOperationLine(
                    order_operation_id=pickup_operation.id,
                    external_line_ref="pickup-line-1",
                    product_ref="sku:PICKUP-001",
                    sku="PICKUP-001",
                    product_name_snapshot="Pickup Product",
                    variant_name_snapshot=None,
                    quantity_ordered=1,
                    unit_price_amount=Decimal("19000.00"),
                    line_total_amount=Decimal("19000.00"),
                ),
                OrderOperationLine(
                    order_operation_id=same_day_operation.id,
                    external_line_ref="same-day-line-1",
                    product_ref="sku:SAME-DAY-001",
                    sku="SAME-DAY-001",
                    product_name_snapshot="Same Day Product",
                    variant_name_snapshot=None,
                    quantity_ordered=1,
                    unit_price_amount=Decimal("21000.00"),
                    line_total_amount=Decimal("21000.00"),
                ),
            ]
        )
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        queue = processor.get("/orders?bucket=needs_printing")
        assert queue.status_code == 200
        body = queue.json()
        assert body["fulfillment_filters"] == [
            {"key": "all", "label": "All fulfillment", "count": 3},
            {"key": "locker", "label": "Locker", "count": 0},
            {"key": "delivery", "label": "Delivery", "count": 2},
            {"key": "pickup", "label": "Pickup", "count": 1},
        ]
        assert body["service_level_filters"] == [
            {"key": "all", "label": "All service levels", "count": 3},
            {"key": "same_day", "label": "Same-day", "count": 1},
            {"key": "standard", "label": "Standard", "count": 1},
            {"key": "extended", "label": "Extended", "count": 0},
        ]
        assert body["route_filters"] == [
            {"key": "all", "label": "All routes", "count": 3},
            {"key": "lekki_pickup", "label": "Lekki pickup", "count": 0},
            {"key": "surulere_pickup", "label": "Surulere pickup", "count": 1},
            {"key": "lekki_locker", "label": "Lekki smart locker", "count": 0},
            {"key": "fez_locker", "label": "FEZ locker", "count": 0},
            {"key": "lagos_mainland", "label": "Mainland", "count": 2},
            {"key": "lagos_island", "label": "Island", "count": 0},
            {"key": "interstate", "label": "Interstate", "count": 0},
        ]
        pickup_row = next(row for row in body["items"] if row["external_order_ref"] == "WOO-PICKUP-QUEUE-1")
        delivery_row = next(row for row in body["items"] if row["external_order_ref"] == operation.external_order_ref)
        same_day_row = next(row for row in body["items"] if row["external_order_ref"] == "WOO-SAME-DAY-QUEUE-1")
        assert pickup_row["fulfillment_method_code"] == "store_pickup"
        assert pickup_row["fulfillment_group_code"] == "pickup"
        assert pickup_row["fulfillment_label"] == "Pickup"
        assert pickup_row["fulfillment_option_label"] == "Surulere Store Pickup"
        assert delivery_row["fulfillment_group_code"] == "delivery"
        assert delivery_row["fulfillment_option_label"] == "Mainland Delivery"
        assert same_day_row["service_level_code"] == "same_day"
        assert same_day_row["fulfillment_option_label"] == "Mainland Delivery"

        pickup_only = processor.get("/orders?bucket=needs_printing&fulfillment=pickup")
        assert pickup_only.status_code == 200
        assert [row["external_order_ref"] for row in pickup_only.json()["items"]] == ["WOO-PICKUP-QUEUE-1"]

        same_day_only = processor.get("/orders?bucket=needs_printing&service_level=same_day")
        assert same_day_only.status_code == 200
        assert [row["external_order_ref"] for row in same_day_only.json()["items"]] == ["WOO-SAME-DAY-QUEUE-1"]

        delivery_and_pickup = processor.get("/orders?bucket=needs_printing&fulfillment=delivery,pickup")
        assert delivery_and_pickup.status_code == 200
        assert {
            row["external_order_ref"]
            for row in delivery_and_pickup.json()["items"]
        } == {
            operation.external_order_ref,
            "WOO-PICKUP-QUEUE-1",
            "WOO-SAME-DAY-QUEUE-1",
        }

        same_day_multi = processor.get("/orders?bucket=needs_printing&service_level=same_day,unknown")
        assert same_day_multi.status_code == 200
        assert [row["external_order_ref"] for row in same_day_multi.json()["items"]] == ["WOO-SAME-DAY-QUEUE-1"]


def test_orders_queue_filters_by_placed_date_range() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.external_order_ref = "WOO-DATE-2026-08-11"
        operation.placed_at = datetime(2026, 8, 11, 10, 0, tzinfo=UTC)
        operation.latest_operational_event_at = operation.placed_at
        next_day_operation = OrderOperation(
            external_order_ref="WOO-DATE-2026-08-12",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            service_level_code="standard",
            coverage_code="lagos_mainland",
            delivery_area_code="yaba",
            state_code="LA",
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Next Day Customer",
            currency_code="NGN",
            order_total_amount=Decimal("22000.00"),
            placed_at=datetime(2026, 8, 12, 10, 0, tzinfo=UTC),
            latest_operational_event_at=datetime(2026, 8, 12, 10, 0, tzinfo=UTC),
        )
        no_date_operation = OrderOperation(
            external_order_ref="WOO-DATE-MISSING",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            service_level_code="standard",
            coverage_code="lagos_mainland",
            delivery_area_code="yaba",
            state_code="LA",
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Missing Date Customer",
            currency_code="NGN",
            order_total_amount=Decimal("23000.00"),
            latest_operational_event_at=datetime(2026, 8, 13, 10, 0, tzinfo=UTC),
        )
        session.add_all([next_day_operation, no_date_operation])
        session.flush()
        session.add_all(
            [
                OrderOperationLine(
                    order_operation_id=next_day_operation.id,
                    external_line_ref="date-line-2",
                    product_ref="sku:DATE-002",
                    sku="DATE-002",
                    product_name_snapshot="Date Product 2",
                    variant_name_snapshot=None,
                    quantity_ordered=1,
                    unit_price_amount=Decimal("22000.00"),
                    line_total_amount=Decimal("22000.00"),
                ),
                OrderOperationLine(
                    order_operation_id=no_date_operation.id,
                    external_line_ref="date-line-3",
                    product_ref="sku:DATE-003",
                    sku="DATE-003",
                    product_name_snapshot="Date Product 3",
                    variant_name_snapshot=None,
                    quantity_ordered=1,
                    unit_price_amount=Decimal("23000.00"),
                    line_total_amount=Decimal("23000.00"),
                ),
            ]
        )
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        unfiltered = processor.get("/orders?bucket=needs_printing")
        assert unfiltered.status_code == 200
        assert {row["external_order_ref"] for row in unfiltered.json()["items"]} == {
            "WOO-DATE-2026-08-11",
            "WOO-DATE-2026-08-12",
            "WOO-DATE-MISSING",
        }

        from_only = processor.get("/orders?bucket=needs_printing&date_from=2026-08-12")
        assert from_only.status_code == 200
        assert {row["external_order_ref"] for row in from_only.json()["items"]} == {"WOO-DATE-2026-08-12"}

        to_only = processor.get("/orders?bucket=needs_printing&date_to=2026-08-11")
        assert to_only.status_code == 200
        assert {row["external_order_ref"] for row in to_only.json()["items"]} == {"WOO-DATE-2026-08-11"}

        closed_range = processor.get("/orders?bucket=needs_printing&date_from=2026-08-11&date_to=2026-08-11")
        assert closed_range.status_code == 200
        assert {row["external_order_ref"] for row in closed_range.json()["items"]} == {"WOO-DATE-2026-08-11"}


def test_order_detail_exposes_delivery_address_label() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.delivery_address_line_1 = "12 Admiralty Way"
        operation.delivery_address_line_2 = "Lekki Phase 1"
        operation.delivery_city = "Lagos"
        operation.delivery_state = "Lagos"
        operation.delivery_postcode = "106104"
        operation.delivery_country = "NG"
        session.commit()

        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        detail = processor.get(f"/orders/{operation.id}")

        assert detail.status_code == 200
        assert detail.json()["delivery_address_label"] == "12 Admiralty Way, Lekki Phase 1, Lagos, Lagos, 106104, NG"


def test_order_source_truth_exposes_source_status_notes_and_snapshot_mismatch(monkeypatch) -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        operation.current_status = "closed"
        operation.order_total_amount = Decimal("6500.00")
        for line in session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id):
            line.quantity_ordered = 0
            line.line_total_amount = Decimal("0.00")
        session.commit()

        def fake_source_truth(_operation: OrderOperation) -> SourceReconciliationResult:
            return SourceReconciliationResult(
                status="available",
                source_ref="woo_order:524806",
                source_status="shipped",
                source_notes=[
                    {
                        "date_created_gmt": "2026-09-09T14:33:29",
                        "author": "Logistics Buybetter",
                        "note": "Order status changed from Completed to Shipped.",
                    }
                ],
                envelope={
                    "payload": {
                        "total": "45062.47",
                        "checkout_delivery_charge_amount": "6500.00",
                        "verified_at": "2026-09-09T13:39:35",
                        "source_modified_at": "2026-09-09T14:33:29",
                        "line_items": [
                            {"sku": "BB-A-329407", "name": "ACWELL Toner", "quantity": 1, "unit_price": "16400.00"},
                            {"sku": "BB-T-330432", "name": "TIAM Vita B3", "quantity": 1, "unit_price": "10648.00"},
                            {"sku": "BB-KU-333813", "name": "Kojivit Ultra Gel", "quantity": 1, "unit_price": "10750.00"},
                        ],
                    }
                },
            )

        monkeypatch.setattr("app.services.operations.fetch_source_reconciliation_envelope", fake_source_truth)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.get(f"/orders/{operation.id}/source-truth")

        assert response.status_code == 200
        body = response.json()
        assert body["source_status"] == "shipped"
        assert body["source_line_count"] == 3
        assert body["cart_line_count"] == 0
        assert body["source_total_amount"] == "45062.47"
        assert body["cart_total_amount"] == "6500.00"
        assert body["mismatch_reasons"] == [
            "source_line_count_mismatch",
            "source_total_mismatch",
            "cart_missing_product_lines",
        ]
        assert body["notes"][0]["author"] == "Logistics Buybetter"


def test_store_pickup_customer_comms_can_be_retried_by_dispatch_role(monkeypatch) -> None:
    captured_posts: list[dict] = []
    with _build_session() as session:
        _mock_ymir_customer_comms(monkeypatch, session, captured_posts)
        bootstrap_auth(
            session,
            settings=RuntimeSettings(
                bootstrap_users_json="""
                [
                  {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]},
                  {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]}
                ]
                """
            ),
        )
        route = FulfillmentRoute(
            route_code="pickup_lekki_store",
            route_name="Lekki Store Pickup",
            handover_mode="pickup",
            provider_fulfillment_method_code="store_pickup",
            requires_provider_assignment=False,
        )
        operation = OrderOperation(
            external_order_ref="WOO-PICKUP-2",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="pickup_lekki_store",
            service_level_code="pickup",
            current_status="ready",
            payment_state="cleared",
            is_actionable=True,
            customer_ref="pickup@example.com",
            customer_name_snapshot="Pickup Customer",
            currency_code="NGN",
            order_total_amount=Decimal("15000.00"),
            placed_at=datetime.now(UTC) - timedelta(hours=2),
            latest_operational_event_at=datetime.now(UTC) - timedelta(hours=1),
        )
        session.add_all([route, operation])
        session.commit()

        dispatch = _client_with_seed(session)
        processor = _client_with_seed(session)
        _login(dispatch, "dispatch@buybetter.ng")
        _login(processor, "processor@buybetter.ng")

        notified = dispatch.post(
            f"/deliveries/{operation.id}/pickup-notification",
            json={"note": "Pickup ready at Lekki store."},
        )
        assert notified.status_code == 200

        comms = dispatch.get(f"/orders/{operation.id}/customer-comms")
        assert comms.status_code == 200
        notification_id = comms.json()["items"][0]["notification_id"]
        assert comms.json()["items"][0]["recipient_email"] == "pickup@example.com"
        assert comms.json()["items"][0]["can_retry"] is True

        retry = dispatch.post(f"/orders/{operation.id}/customer-comms/{notification_id}/retry")
        assert retry.status_code == 200
        assert retry.json()["status"] == "queued"
        assert captured_posts[-1]["url"] == f"https://ymir.test/internal/notifications/{notification_id}/retry"
        assert captured_posts[-1]["headers"] == {"Authorization": "Bearer secret"}

        blocked_retry = processor.post(f"/orders/{operation.id}/customer-comms/{notification_id}/retry")
        assert blocked_retry.status_code == 403

        refreshed = dispatch.get(f"/orders/{operation.id}/customer-comms")
        assert refreshed.status_code == 200
        assert refreshed.json()["summary"]["total_notifications"] == 1
        assert refreshed.json()["items"][0]["subject"] == "Your order is ready for pickup"


def test_customer_comms_replay_route_calls_ymir_replay(monkeypatch) -> None:
    captured_posts: list[dict] = []
    with _build_session() as session:
        _mock_ymir_customer_comms(monkeypatch, session, captured_posts)
        bootstrap_auth(
            session,
            settings=RuntimeSettings(
                bootstrap_users_json="""
                [
                  {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]},
                  {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]}
                ]
                """
            ),
        )
        route = FulfillmentRoute(
            route_code="pickup_lekki_store",
            route_name="Lekki Store Pickup",
            handover_mode="pickup",
            provider_fulfillment_method_code="store_pickup",
            requires_provider_assignment=False,
        )
        operation = OrderOperation(
            external_order_ref="WOO-PICKUP-2",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="pickup_lekki_store",
            service_level_code="pickup",
            current_status="ready",
            payment_state="cleared",
            is_actionable=True,
            customer_ref="pickup@example.com",
            customer_name_snapshot="Pickup Customer",
            currency_code="NGN",
            order_total_amount=Decimal("15000.00"),
            placed_at=datetime.now(UTC) - timedelta(hours=2),
            latest_operational_event_at=datetime.now(UTC) - timedelta(hours=1),
        )
        session.add_all([route, operation])
        session.commit()

        dispatch = _client_with_seed(session)
        processor = _client_with_seed(session)
        _login(dispatch, "dispatch@buybetter.ng")
        _login(processor, "processor@buybetter.ng")

        replay = dispatch.post(f"/orders/{operation.id}/customer-comms/replay")
        assert replay.status_code == 200
        assert replay.json()["status"] == "queued"
        assert captured_posts[-1]["url"] == "https://ymir.test/internal/orders/woo_order:WOO-PICKUP-2/customer-comms/replay"
        assert captured_posts[-1]["headers"] == {"Authorization": "Bearer secret"}

        blocked = processor.post(f"/orders/{operation.id}/customer-comms/replay")
        assert blocked.status_code == 403


def test_exports_manifest_uses_explicit_queue_read_boundary() -> None:
    with _build_session() as session:
        _seed_foundation(session)
        viewer_role = AuthRole(
            code="settings_only_viewer",
            label="Settings Only Viewer",
            description="No queue access",
        )
        viewer = AuthUser(
            email="viewer@buybetter.ng",
            name="Viewer",
            password_hash=hash_password("secret"),
            is_active=True,
        )
        viewer.roles.append(viewer_role)
        session.add_all([viewer_role, viewer])
        session.commit()

        processor = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        viewer_client = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")
        _login(viewer_client, "viewer@buybetter.ng")

        processor_manifest = processor.get("/exports/manifest")
        assert processor_manifest.status_code == 200
        assert processor_manifest.json()["access_rule"] == "queue.read"

        dispatch_manifest = dispatch.get("/exports/manifest")
        assert dispatch_manifest.status_code == 200
        assert dispatch_manifest.json()["workspace"] == "exports"

        blocked = viewer_client.get("/exports/manifest")
        assert blocked.status_code == 403


def teardown_module() -> None:
    app.dependency_overrides.clear()
