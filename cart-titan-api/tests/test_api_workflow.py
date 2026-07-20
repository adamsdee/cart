from __future__ import annotations

from decimal import Decimal
from typing import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base, FulfillmentRoute, OrderOperation, OrderOperationLine, Provider
from app.services.auth_bootstrap import bootstrap_auth
from app.services.packing_slips import _service_label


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


def _seed_foundation(session: Session) -> OrderOperation:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]},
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
    provider = Provider(
        provider_code="fez",
        provider_name="Fez",
        provider_mode="sheet_update",
        requires_manual_update=True,
        service_codes=["lagos_standard"],
        coverage_codes=["lagos_mainland"],
        fulfillment_method_codes=["provider_delivery"],
        contact_name="Fez Desk",
        contact_phone="08000000000",
        office_address="Lekki Hub",
        approval_status="approved",
    )
    operation = OrderOperation(
        external_order_ref="WOO-433736",
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="standard_delivery",
        service_level_code="standard",
        current_status="needs_printing",
        payment_state="cleared",
        is_actionable=True,
        customer_name_snapshot="Ada Customer",
        currency_code="NGN",
        order_total_amount=Decimal("148477.78"),
        checkout_delivery_charge_amount=Decimal("2500.00"),
    )
    session.add_all([route, provider, operation])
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

        blocked = processor.post(f"/orders/{operation.id}/mark-ready", json={})
        assert blocked.status_code == 403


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

        ready = processor.get("/orders?bucket=ready")
        assert ready.status_code == 200
        assert ready.json()["items"][0]["id"] == str(operation.id)

        timeline = processor.get(f"/orders/{operation.id}/timeline")
        assert timeline.status_code == 200
        assert [row["event_type"] for row in timeline.json()] == ["qc_passed", "order_picked", "slip_printed"]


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
        assert float(response.headers["x-cart-titan-packing-slip-generation-ms"]) >= 0
        assert response.content.startswith(b"%PDF")

        detail = processor.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["current_status"] == "needs_printing"
        assert detail.json()["print_batch_ids"] == []
        assert detail.json()["service_level_code"] == "extended"


def test_packing_slip_service_label_prefers_canonical_service_level() -> None:
    assert _service_label("extended", "standard_delivery") == "Extended Delivery"
    assert _service_label("pickup", "standard_delivery") == "Pickup"
    assert _service_label("same_day", "standard_delivery") == "Same-Day Delivery"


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


def test_packing_slip_pdf_rejects_oversized_batch() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.post(
            "/orders/packing-slips/pdf",
            json={"order_operation_ids": [str(operation.id)] * 51, "record_print_batch": False},
        )

        assert response.status_code == 413
        assert response.json()["detail"] == "packing slip batch exceeds limit of 50 orders"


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
        assert [item["provider_code"] for item in assignment_options.json()["items"]] == ["fez"]

        assigned = dispatch.post(
            f"/deliveries/{operation.id}/assign-provider",
            json={"provider_code": "fez", "provider_mode": "sheet_update", "estimated_delivery_cost_amount": "3000.00"},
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


def test_payment_verified_refund_case_requires_finance_and_closes_after_effect() -> None:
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
        assert held.json()["items"][0]["blocked_reason"] == "This order cannot move forward because payment is still on hold."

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

        closed = processor.get("/orders?bucket=closed")
        assert closed.status_code == 200
        assert closed.json()["items"][0]["current_status"] == "closed"

        detail = finance.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        assert detail.json()["payment_snapshots"][0]["provider_transaction_ref"] == "trx_433736"


def teardown_module() -> None:
    app.dependency_overrides.clear()
