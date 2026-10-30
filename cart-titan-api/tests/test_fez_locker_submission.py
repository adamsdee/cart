from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import (
    Base,
    FulfillmentEvent,
    FulfillmentLogicRule,
    FulfillmentRoute,
    OrderOperation,
    OrderOperationLine,
    Provider,
    ProviderOrderSubmission,
)
from app.services.auth_bootstrap import bootstrap_auth
from app.services.fez_locker import deliver_pending_fez_bookings


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return build_session_factory(engine)()


def _client(session: Session) -> TestClient:
    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _login(client: TestClient) -> None:
    response = client.post("/auth/login", json={"email": "ops@buybetter.ng", "password": "secret"})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def _settings(*, auto_submit: bool = False) -> RuntimeSettings:
    return RuntimeSettings(
        fez_api_base_url="https://api.fez.test/v1",
        fez_user_id="fez-user",
        fez_password="fez-password",
        fez_secret_key="fez-secret",
        fez_sender_name="BuyBetter Ops",
        fez_sender_phone="08000000000",
        fez_sender_address="16B Aliu Animashaun Avenue, Lekki Phase 1, Lagos",
        fez_auto_submit_enabled=auto_submit,
    )


def _seed_auth(session: Session) -> None:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"ops@buybetter.ng","name":"Ops","password":"secret","role_codes":["head_ops"]}
            ]
            """
        ),
    )


def _seed_fez_foundation(session: Session, *, current_status: str = "needs_printing") -> OrderOperation:
    session.add(
        Provider(
            provider_code="fez",
            provider_name="Fez",
            provider_mode="api",
            service_codes=["locker"],
            coverage_codes=["interstate"],
            fulfillment_method_codes=["locker_pickup"],
            contact_name="Fez Desk",
            contact_phone="08000000000",
            office_address="Lekki Hub",
            approval_status="approved",
            integration_enabled=True,
        )
    )
    session.add(
        FulfillmentRoute(
            route_code="abuja_fez_locker_pickup",
            route_name="Abuja Fez Locker Pickup",
            handover_mode="pickup",
            provider_fulfillment_method_code="locker_pickup",
            pickup_readiness_policy="deposit_required",
            requires_provider_assignment=False,
        )
    )
    session.add(
        FulfillmentLogicRule(
            rule_name="Abuja Fez locker - AP Filling Station, Apo",
            store_code="uby",
            scope_type="pickup_point",
            area_code="abuja_apo_ap_locker",
            area_label="AP Filling Station, Apo",
            alias_texts=["ap apo"],
            fulfillment_method_code="locker_pickup",
            available_day_codes=["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
            pickup_location_code="abuja_apo_ap_locker",
            pickup_location_label="AP Filling Station, Apo",
            provider_code="fez",
            provider_location_id="2100016566",
            provider_location_label="AP Apo",
            provider_location_address="AP Apo - Opp GTBank, Along GUDU ROAD, Abuja.",
            approval_status="approved",
            is_active=True,
        )
    )
    operation = OrderOperation(
        external_order_ref="519999",
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="abuja_fez_locker_pickup",
        service_level_code="locker",
        coverage_code="interstate",
        state_code="FC",
        pickup_location_code="abuja_apo_ap_locker",
        pickup_location_label="AP Filling Station, Apo",
        current_status=current_status,
        payment_state="cleared",
        is_actionable=True,
        customer_ref="jane@example.com",
        customer_email="jane@example.com",
        customer_phone="08123456789",
        customer_name_snapshot="Jane Doe",
        currency_code="NGN",
        order_total_amount=Decimal("15500.00"),
        checkout_delivery_charge_amount=Decimal("0.00"),
        active_attempt_key="woocommerce:519999:1",
    )
    session.add(operation)
    session.flush()
    session.add(
        OrderOperationLine(
            order_operation_id=operation.id,
            external_line_ref="1",
            product_ref="woo:product:508589",
            sku="BB-PROBE",
            product_name_snapshot="Zentaii Lip Lacquer",
            quantity_ordered=1,
            unit_price_amount=Decimal("15500.00"),
            line_total_amount=Decimal("15500.00"),
        )
    )
    session.commit()
    return operation


def test_fez_locker_submit_uses_approved_locker_id_and_is_idempotent(monkeypatch) -> None:
    session = _build_session()
    _seed_auth(session)
    operation = _seed_fez_foundation(session)
    client = _client(session)
    _login(client)
    monkeypatch.setattr("app.services.fez_locker.get_settings", lambda: _settings())
    calls: list[dict] = []

    def fake_post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        if str(url).endswith("/user/authenticate"):
            return httpx.Response(
                200,
                json={"status": "Success", "authDetails": {"authToken": "token"}, "orgDetails": {"secret-key": "secret"}},
            )
        assert str(url).endswith("/order")
        assert kwargs["headers"]["Authorization"] == "Bearer token"
        assert kwargs["headers"]["secret-key"] == "fez-secret"
        payload = kwargs["json"][0]
        assert payload["lockerID"] == "2100016566"
        assert payload["recipientAddress"] == "AP Apo - Opp GTBank, Along GUDU ROAD, Abuja."
        assert payload["recipientState"] == "FCT"
        assert payload["recipientName"] == "Jane Doe"
        assert payload["recipientPhone"] == "08123456789"
        assert payload["recipientEmail"] == "jane@example.com"
        assert payload["uniqueID"] == "519999"
        return httpx.Response(200, json={"status": "Success", "orderNos": {"519999": "FEZ-519999"}})

    monkeypatch.setattr("app.services.fez_locker.httpx.post", fake_post)

    first = client.post(f"/deliveries/{operation.id}/fez-locker/submit", json={"note": "send"})
    second = client.post(f"/deliveries/{operation.id}/fez-locker/submit", json={"note": "send again"})

    assert first.status_code == 200
    assert first.json()["status"] == "succeeded"
    assert first.json()["provider_reference"] == "FEZ-519999"
    assert second.status_code == 200
    assert second.json()["status"] == "already_submitted"
    assert len(calls) == 2
    submission = session.query(ProviderOrderSubmission).one()
    assert submission.provider_location_id == "2100016566"
    assert submission.provider_reference == "FEZ-519999"
    assert submission.attempt_count == 1
    assert session.query(FulfillmentEvent).filter(FulfillmentEvent.event_type == "fez_locker_submitted").count() == 1
    app.dependency_overrides.clear()


def test_fez_locker_payload_normalizes_spaced_phone_numbers(monkeypatch) -> None:
    session = _build_session()
    _seed_auth(session)
    operation = _seed_fez_foundation(session)
    operation.customer_phone = "+234 812 345 6789"
    session.commit()
    client = _client(session)
    _login(client)
    settings = _settings()
    settings.fez_sender_phone = "+234 911 520 4090"
    monkeypatch.setattr("app.services.fez_locker.get_settings", lambda: settings)

    def fake_post(url, **kwargs):
        if str(url).endswith("/user/authenticate"):
            return httpx.Response(
                200,
                json={"status": "Success", "authDetails": {"authToken": "token"}, "orgDetails": {"secret-key": "secret"}},
            )
        payload = kwargs["json"][0]
        assert payload["recipientPhone"] == "+2348123456789"
        assert payload["senderPhone"] == "+2349115204090"
        return httpx.Response(200, json={"status": "Success", "orderNos": {"519999": "FEZ-519999"}})

    monkeypatch.setattr("app.services.fez_locker.httpx.post", fake_post)

    response = client.post(f"/deliveries/{operation.id}/fez-locker/submit", json={"note": "send"})

    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    app.dependency_overrides.clear()


def test_woo_ingest_preserves_fez_locker_order_without_provider_submission(monkeypatch) -> None:
    session = _build_session()
    _seed_fez_foundation(session)
    client = _client(session)
    monkeypatch.setattr("app.services.fez_locker.get_settings", lambda: _settings(auto_submit=True))

    def fake_post(url, **kwargs):
        raise AssertionError(f"Woo ingest must not submit FEZ locker orders during ingest: {url}")

    monkeypatch.setattr("app.services.fez_locker.httpx.post", fake_post)
    response = client.post(
        "/ingest/ymir/orders",
        json={
            "channel_code": "ECOM",
            "external_id": "woo_order:520000",
            "source_system": "woocommerce",
            "payload": {
                "external_order_id": "520000",
                "total": 15500,
                "payment_state": "cleared",
                "is_actionable": True,
                "store_code": "uby",
                "route_code": "abuja_fez_locker_pickup",
                "route_name": "Abuja Fez Locker Pickup",
                "fulfillment_method_code": "locker_pickup",
                "fulfillment_mode": "locker_pickup",
                "service_level_code": "locker",
                "locker_location_code": "abuja_apo_ap_locker",
                "locker_location_label": "AP Filling Station, Apo",
                "customer": {"name": "Auto Submit", "email": "auto@example.com", "phone": "08111111111"},
                "line_items": [{"id": "1", "sku": "SKU", "name": "Product", "quantity": 1, "unit_price": 15500}],
            },
        },
    )

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "520000").one()
    assert operation.customer_email == "auto@example.com"
    assert operation.customer_phone == "08111111111"
    assert operation.route_code == "abuja_fez_locker_pickup"
    assert operation.pickup_location_code == "abuja_apo_ap_locker"
    assert session.query(ProviderOrderSubmission).filter(ProviderOrderSubmission.order_operation_id == operation.id).count() == 0
    app.dependency_overrides.clear()


def test_woo_completed_ingest_auto_submits_fez_locker_order_when_enabled(monkeypatch) -> None:
    session = _build_session()
    _seed_fez_foundation(session)
    client = _client(session)
    monkeypatch.setattr("app.services.fez_locker.get_settings", lambda: _settings(auto_submit=True))
    calls: list[dict] = []

    def fake_post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        if str(url).endswith("/user/authenticate"):
            return httpx.Response(
                200,
                json={"status": "Success", "authDetails": {"authToken": "token"}, "orgDetails": {"secret-key": "secret"}},
            )
        assert str(url).endswith("/order")
        assert kwargs["headers"]["Authorization"] == "Bearer token"
        assert kwargs["headers"]["secret-key"] == "fez-secret"
        payload = kwargs["json"][0]
        assert payload["lockerID"] == "2100016566"
        assert payload["uniqueID"] == "520001"
        assert payload["recipientName"] == "Woo Completed"
        assert payload["recipientPhone"] == "08111111111"
        return httpx.Response(200, json={"status": "Success", "orderNos": {"520001": "FEZ-520001"}})

    monkeypatch.setattr("app.services.fez_locker.httpx.post", fake_post)
    response = client.post(
        "/ingest/ymir/orders",
        json={
            "channel_code": "ECOM",
            "external_id": "woo_order:520001",
            "source_system": "woocommerce",
            "payload": {
                "external_order_id": "520001",
                "source_order_status": "completed",
                "source_ingest_context": "order_ingest_completed",
                "total": 15500,
                "payment_state": "cleared",
                "is_actionable": True,
                "store_code": "uby",
                "route_code": "abuja_fez_locker_pickup",
                "route_name": "Abuja Fez Locker Pickup",
                "fulfillment_method_code": "locker_pickup",
                "fulfillment_mode": "locker_pickup",
                "service_level_code": "locker",
                "locker_location_code": "abuja_apo_ap_locker",
                "locker_location_label": "AP Filling Station, Apo",
                "customer": {"name": "Woo Completed", "email": "completed@example.com", "phone": "08111111111"},
                "line_items": [{"id": "1", "sku": "SKU", "name": "Product", "quantity": 1, "unit_price": 15500}],
            },
        },
    )

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "520001").one()
    assert operation.current_status == "needs_printing"
    submission = session.query(ProviderOrderSubmission).filter(ProviderOrderSubmission.order_operation_id == operation.id).one()
    assert calls == []
    assert submission.submission_status == "pending"
    assert not session.new and not session.dirty
    deliver_pending_fez_bookings(session)
    session.refresh(submission)
    assert submission.submission_status == "succeeded"
    assert submission.provider_location_id == "2100016566"
    assert submission.provider_reference == "FEZ-520001"
    assert submission.submitted_by == "woocommerce_order_completed"
    assert len(calls) == 2
    app.dependency_overrides.clear()


def test_mark_ready_auto_submits_fez_locker_order_when_enabled(monkeypatch) -> None:
    session = _build_session()
    _seed_auth(session)
    operation = _seed_fez_foundation(session, current_status="picked")
    client = _client(session)
    _login(client)
    monkeypatch.setattr("app.services.fez_locker.get_settings", lambda: _settings(auto_submit=True))

    calls = []

    def fake_post(url, **kwargs):
        calls.append(url)
        if str(url).endswith("/user/authenticate"):
            return httpx.Response(
                200,
                json={"status": "Success", "authDetails": {"authToken": "token"}, "orgDetails": {"secret-key": "secret"}},
            )
        assert kwargs["headers"]["Authorization"] == "Bearer token"
        assert kwargs["headers"]["secret-key"] == "fez-secret"
        payload = kwargs["json"][0]
        assert payload["lockerID"] == "2100016566"
        assert payload["recipientPhone"] == "08123456789"
        assert payload["uniqueID"] == "519999"
        return httpx.Response(200, json={"status": "Success", "orderNos": {"519999": "FEZ-519999"}})

    monkeypatch.setattr("app.services.fez_locker.httpx.post", fake_post)
    response = client.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "packed"})

    assert response.status_code == 200
    session.refresh(operation)
    assert operation.current_status == "ready"
    submission = session.query(ProviderOrderSubmission).filter(ProviderOrderSubmission.order_operation_id == operation.id).one()
    assert calls == []
    assert submission.submission_status == "pending"
    assert not session.new and not session.dirty
    deliver_pending_fez_bookings(session)
    session.refresh(submission)
    assert submission.submission_status == "succeeded"
    assert submission.provider_location_id == "2100016566"
    assert submission.provider_reference == "FEZ-519999"
    assert session.query(FulfillmentEvent).filter(FulfillmentEvent.event_type == "locker_deposit_required").count() == 1

    detail = client.get(f"/orders/{operation.id}")
    assert detail.status_code == 200
    provider_submissions = detail.json()["provider_order_submissions"]
    assert provider_submissions == [
        {
            "id": str(submission.id),
            "provider_code": "fez",
            "provider_location_id": "2100016566",
            "provider_reference": "FEZ-519999",
            "submission_status": "succeeded",
            "attempt_count": 1,
            "failure_reason": None,
            "submitted_by": "ops@buybetter.ng",
            "submitted_at": submission.submitted_at.isoformat().replace("+00:00", "Z"),
            "last_attempted_at": submission.last_attempted_at.isoformat().replace("+00:00", "Z"),
        }
    ]
    app.dependency_overrides.clear()


def test_fez_status_webhook_maps_reference_and_advances_locker_flow() -> None:
    session = _build_session()
    operation = _seed_fez_foundation(session, current_status="ready")
    submission = ProviderOrderSubmission(
        order_operation_id=operation.id,
        provider_code="fez",
        provider_location_id="2100016566",
        provider_reference="FEZ-519999",
        idempotency_key=f"fez-locker:{operation.id}",
        submission_status="succeeded",
        attempt_count=1,
        response_payload_json={"orderNo": "FEZ-519999", "status": "ready_for_pickup"},
        submitted_by="ops@buybetter.ng",
    )
    session.add(submission)
    session.commit()
    client = _client(session)

    deposited = client.post("/ingest/fez/status", json={"orderNo": "FEZ-519999", "status": "ready_for_pickup"})
    completed = client.post("/ingest/fez/status", json={"orderNo": "FEZ-519999", "status": "delivered"})

    assert deposited.status_code == 202
    assert deposited.json()["status"] == "status_update:ready_for_pickup"
    assert completed.status_code == 202
    assert completed.json()["status"] == "status_update:picked_up"
    session.refresh(operation)
    assert operation.current_status == "pickup_completed"
    event_types = [row.event_type for row in session.query(FulfillmentEvent).all()]
    assert "locker_deposited" in event_types
    assert "fez_locker_pickup_completed" in event_types
    app.dependency_overrides.clear()


def test_woo_status_lookup_returns_provider_order_submissions(monkeypatch) -> None:
    session = _build_session()
    operation = _seed_fez_foundation(session, current_status="ready")
    submission = ProviderOrderSubmission(
        order_operation_id=operation.id,
        provider_code="fez",
        provider_location_id="2100016566",
        provider_reference="FEZ-519999",
        idempotency_key=f"fez-locker:{operation.id}",
        submission_status="succeeded",
        attempt_count=1,
        response_payload_json={"orderNo": "FEZ-519999", "status": "ready_for_pickup"},
        submitted_by="ops@buybetter.ng",
    )
    session.add(submission)
    session.commit()
    client = _client(session)
    monkeypatch.setattr("app.api.routes.ingest.get_settings", lambda: RuntimeSettings(ymir_ingest_secret="shared"))

    response = client.get(
        "/ingest/ymir/orders/519999/provider-submissions",
        headers={"X-Cart-Titan-Ingest-Secret": "shared"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["external_order_ref"] == "519999"
    assert body["order_operation_id"] == str(operation.id)
    assert body["current_status"] == "ready"
    assert body["route_code"] == "abuja_fez_locker_pickup"
    assert body["fulfillment_method_code"] == "locker_pickup"
    assert body["latest_provider_status_code"] == "ready_for_pickup"
    assert body["provider_order_submissions"][0]["provider_code"] == "fez"
    assert body["provider_order_submissions"][0]["provider_reference"] == "FEZ-519999"
    assert body["provider_order_submissions"][0]["submission_status"] == "succeeded"
    app.dependency_overrides.clear()


def test_woo_status_lookup_requires_ingest_secret(monkeypatch) -> None:
    session = _build_session()
    _seed_fez_foundation(session, current_status="ready")
    client = _client(session)
    monkeypatch.setattr("app.api.routes.ingest.get_settings", lambda: RuntimeSettings(ymir_ingest_secret="shared"))

    response = client.get(
        "/ingest/ymir/orders/519999/provider-submissions",
        headers={"X-Cart-Titan-Ingest-Secret": "wrong"},
    )

    assert response.status_code == 401
    app.dependency_overrides.clear()
