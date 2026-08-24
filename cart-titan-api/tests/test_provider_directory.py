from __future__ import annotations

from typing import Iterator
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base
from app.services import provider_directory as provider_directory_service
from app.services.auth_bootstrap import bootstrap_auth


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _client(session: Session) -> TestClient:
    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _seed_admins(session: Session) -> None:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"ops1@buybetter.ng","name":"Ops One","password":"secret","role_codes":["head_ops"]},
              {"email":"ops2@buybetter.ng","name":"Ops Two","password":"secret","role_codes":["head_ops"]}
            ]
            """
        ),
    )
    session.commit()


def _seed_provider_approval_users(session: Session) -> None:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"ops1@buybetter.ng","name":"Ops One","password":"secret","role_codes":["head_ops"]},
              {"email":"felix@buybetter.ng","name":"Felix Aondohemba","password":"secret","role_codes":["logistics_lead"]},
              {"email":"tracker@buybetter.ng","name":"Tracker","password":"secret","role_codes":["logistics_tracker"]}
            ]
            """
        ),
    )
    session.commit()


def _login(client: TestClient, email: str) -> None:
    response = client.post("/auth/login", json={"email": email, "password": "secret"})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def test_provider_directory_seeds_workbook_providers_and_hides_secrets() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.get("/settings/providers")

        assert response.status_code == 200
        body = response.json()
        assert len(body["items"]) >= 15
        fez = next(item for item in body["items"] if item["provider_code"] == "fez")
        assert sorted(fez["fulfillment_method_codes"]) == ["provider_delivery", "provider_pickup"]
        assert fez["approval_status"] == "draft"
        assert fez["is_assignable"] is False
        assert "contact_name" in fez["missing_fields"]
        assert "api_secret" not in str(fez).lower()


def test_provider_directory_exposes_controlled_form_options() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.get("/settings/providers/meta")

        assert response.status_code == 200
        body = response.json()
        assert any(option["value"] == "manual_update" for option in body["provider_mode_options"])
        assert any(option["value"] == "same_day" for option in body["service_code_options"])
        assert any(option["value"] == "lagos_mainland" for option in body["coverage_code_options"])
        assert any(option["value"] == "provider_delivery" for option in body["fulfillment_method_options"])
        assert any(option["value"] == "provider_quote" for option in body["default_cost_policy_options"])


def test_provider_draft_can_be_completed_submitted_and_approved_by_different_admin() -> None:
    with _build_session() as session:
        _seed_admins(session)
        maker = _client(session)
        checker = _client(session)
        _login(maker, "ops1@buybetter.ng")
        _login(checker, "ops2@buybetter.ng")

        create_response = maker.post(
            "/settings/providers",
            json={
                "provider_code": "test_partner",
                "provider_name": "Test Partner",
                "provider_mode": "api",
                "service_codes": ["same_day"],
                "coverage_codes": ["lagos_mainland"],
                "fulfillment_method_codes": ["provider_delivery"],
                "contact_name": "Jane Doe",
                "contact_email": "ops@testpartner.ng",
                "office_address": "1 Example Street, Lagos",
                "delivery_integration_mode": "api",
                "delivery_integration_configured": True,
                "integration_enabled": True,
                "supports_api": True,
            },
        )
        assert create_response.status_code == 200
        assert create_response.json()["approval_status"] == "draft"

        submitted = maker.post("/settings/providers/test_partner/submit")
        assert submitted.status_code == 200
        assert submitted.json()["approval_status"] == "pending_approval"
        assert submitted.json()["submitted_for_approval_by"] == "ops1@buybetter.ng"

        blocked_same_actor = maker.post("/settings/providers/test_partner/approve")
        assert blocked_same_actor.status_code == 409
        assert blocked_same_actor.json()["detail"] == "maker-checker requires a different approver"

        approved = checker.post("/settings/providers/test_partner/approve")
        assert approved.status_code == 200
        assert approved.json()["approval_status"] == "approved"
        assert approved.json()["approved_by"] == "ops2@buybetter.ng"
        assert approved.json()["is_assignable"] is True


def test_logistics_lead_can_read_and_approve_provider_without_full_settings_access() -> None:
    with _build_session() as session:
        _seed_provider_approval_users(session)
        maker = _client(session)
        logistics_lead = _client(session)
        tracker = _client(session)
        _login(maker, "ops1@buybetter.ng")
        _login(logistics_lead, "felix@buybetter.ng")
        _login(tracker, "tracker@buybetter.ng")

        create_response = maker.post(
            "/settings/providers",
            json={
                "provider_code": "approval_partner",
                "provider_name": "Approval Partner",
                "provider_mode": "sheet_update",
                "service_codes": ["standard"],
                "coverage_codes": ["lagos_mainland"],
                "fulfillment_method_codes": ["provider_delivery"],
                "contact_name": "Provider Desk",
                "contact_email": "ops@approvalpartner.ng",
                "office_address": "1 Example Street, Lagos",
            },
        )
        assert create_response.status_code == 200

        submitted = maker.post("/settings/providers/approval_partner/submit")
        assert submitted.status_code == 200
        assert submitted.json()["submitted_for_approval_by"] == "ops1@buybetter.ng"

        lead_list = logistics_lead.get("/settings/providers")
        assert lead_list.status_code == 200
        lead_detail = logistics_lead.get("/settings/providers/approval_partner")
        assert lead_detail.status_code == 200

        blocked_write = logistics_lead.patch("/settings/providers/approval_partner", json={"provider_name": "Changed"})
        assert blocked_write.status_code == 403
        blocked_tracker_approve = tracker.post("/settings/providers/approval_partner/approve")
        assert blocked_tracker_approve.status_code == 403

        approved = logistics_lead.post("/settings/providers/approval_partner/approve")
        assert approved.status_code == 200
        assert approved.json()["approval_status"] == "approved"
        assert approved.json()["approved_by"] == "felix@buybetter.ng"
        assert approved.json()["is_assignable"] is True


def test_provider_draft_generates_code_when_ui_does_not_supply_one() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/settings/providers",
            json={
                "provider_name": "Fresh Fleet",
                "provider_mode": "manual_update",
                "service_codes": ["standard"],
                "coverage_codes": ["lagos_mainland"],
                "fulfillment_method_codes": ["provider_delivery"],
            },
        )

        assert response.status_code == 200
        assert response.json()["provider_code"] == "fresh_fleet"


def test_provider_draft_rejects_invalid_controlled_values() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/settings/providers",
            json={
                "provider_name": "Broken Partner",
                "provider_mode": "free_text_mode",
                "service_codes": ["same_day"],
                "coverage_codes": ["lagos_mainland"],
                "fulfillment_method_codes": ["provider_delivery"],
            },
        )

        assert response.status_code == 422
        assert "provider_mode must be one of" in response.json()["detail"]


def test_provider_contract_metadata_and_rejection_are_exposed_in_detail() -> None:
    with _build_session() as session:
        _seed_admins(session)
        maker = _client(session)
        checker = _client(session)
        _login(maker, "ops1@buybetter.ng")
        _login(checker, "ops2@buybetter.ng")

        maker.patch(
            "/settings/providers/fez",
            json={"contact_name": "Fez Desk", "contact_phone": "08000000000", "office_address": "Lekki Operations Hub"},
        )
        contract = maker.post(
            "/settings/providers/fez/contracts",
            json={
                "file_name": "fez-contract.pdf",
                "storage_key": "providers/fez/contract.pdf",
                "storage_url": "https://files.buybetter.ng/providers/fez/contract.pdf",
                "note": "Signed copy received",
            },
        )
        assert contract.status_code == 200
        assert contract.json()["contracts"][0]["file_name"] == "fez-contract.pdf"
        assert contract.json()["contracts"][0]["document_type"] == "provider_contract"

        submitted = maker.post("/settings/providers/fez/submit")
        assert submitted.status_code == 200

        rejected = checker.post("/settings/providers/fez/reject", json={"reason": "Need legal sign-off note"})
        assert rejected.status_code == 200
        assert rejected.json()["approval_status"] == "rejected"
        assert rejected.json()["rejection_reason"] == "Need legal sign-off note"

        detail = maker.get("/settings/providers/fez")
        assert detail.status_code == 200
        assert detail.json()["contracts"][0]["document_type"] == "provider_contract"
        assert detail.json()["integration"]["pickup"]["mode"] == "api"


def test_provider_contract_can_be_removed_from_the_provider_drawer() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        create = client.post(
            "/settings/providers/fez/contracts",
            json={
                "file_name": "fez-contract.pdf",
                "storage_key": "",
                "storage_url": "",
            },
        )

        assert create.status_code == 200
        contract_id = create.json()["contracts"][0]["id"]

        deleted = client.delete(f"/settings/providers/fez/contracts/{contract_id}")

        assert deleted.status_code == 200
        assert deleted.json()["contracts"] == []


def test_provider_contract_upload_stores_file_and_persists_contract_row(monkeypatch) -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        def fake_store_provider_contract_file(**kwargs):
            assert kwargs["provider_code"] == "fez"
            assert kwargs["file_name"] == "signed-fez-contract.pdf"
            assert kwargs["content_type"] == "application/pdf"
            assert kwargs["payload"] == b"pdf-binary"
            return SimpleNamespace(
                storage_key="cart-titan/provider-contracts/fez/signed-fez-contract.pdf",
                storage_url="https://files.example.com/cart-titan/provider-contracts/fez/signed-fez-contract.pdf",
            )

        monkeypatch.setattr(provider_directory_service, "store_provider_contract_file", fake_store_provider_contract_file)

        response = client.post(
            "/settings/providers/fez/contracts/upload",
            data={"note": "Signed contract from legal"},
            files={"document_file": ("signed-fez-contract.pdf", b"pdf-binary", "application/pdf")},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["contracts"][0]["file_name"] == "signed-fez-contract.pdf"
        assert body["contracts"][0]["storage_key"] == "cart-titan/provider-contracts/fez/signed-fez-contract.pdf"
        assert body["contracts"][0]["storage_url"] == "https://files.example.com/cart-titan/provider-contracts/fez/signed-fez-contract.pdf"
        assert body["contracts"][0]["document_status"] == "uploaded"


def test_assignment_rejects_unapproved_or_integration_incomplete_provider() -> None:
    from decimal import Decimal

    from app.models import FulfillmentRoute, OrderOperation, OrderOperationLine

    with _build_session() as session:
        _seed_admins(session)
        maker = _client(session)
        checker = _client(session)
        dispatch = _client(session)
        _login(maker, "ops1@buybetter.ng")
        _login(checker, "ops2@buybetter.ng")
        _login(dispatch, "ops1@buybetter.ng")

        session.add(
            FulfillmentRoute(
                route_code="provider_pickup_route",
                route_name="Provider Pickup",
                handover_mode="provider_pickup",
                provider_fulfillment_method_code="provider_pickup",
            )
        )
        operation = OrderOperation(
            external_order_ref="CT-100",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="provider_pickup_route",
            current_status="ready",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Ada Customer",
            currency_code="NGN",
            order_total_amount=Decimal("12000.00"),
        )
        session.add(operation)
        session.flush()
        session.add(
            OrderOperationLine(
                order_operation_id=operation.id,
                external_line_ref="line-1",
                product_ref="sku:SKU-001",
                sku="SKU-001",
                product_name_snapshot="Test Product",
                quantity_ordered=1,
                unit_price_amount=Decimal("12000.00"),
                line_total_amount=Decimal("12000.00"),
            )
        )
        session.commit()

        maker.patch(
            "/settings/providers/fez",
            json={"contact_name": "Fez Desk", "contact_phone": "08000000000", "office_address": "Lekki Hub"},
        )
        pending = maker.post("/settings/providers/fez/submit")
        assert pending.status_code == 200

        blocked_pending = dispatch.post(
            f"/deliveries/{operation.id}/assign-provider",
            json={"provider_code": "fez", "provider_mode": "api"},
        )
        assert blocked_pending.status_code == 409
        assert blocked_pending.json()["detail"] == "provider is not approved"

        approved = checker.post("/settings/providers/fez/approve")
        assert approved.status_code == 200

        blocked_integration = dispatch.post(
            f"/deliveries/{operation.id}/assign-provider",
            json={"provider_code": "fez", "provider_mode": "api"},
        )
        assert blocked_integration.status_code == 409
        assert blocked_integration.json()["detail"] == "provider pickup integration is not configured"

        maker.patch(
            "/settings/providers/fez",
            json={
                "contact_name": "Fez Desk",
                "contact_phone": "08000000000",
                "office_address": "Lekki Hub",
                "pickup_integration_configured": True,
                "integration_enabled": True,
            },
        )
        maker.post("/settings/providers/fez/submit")
        checker.post("/settings/providers/fez/approve")

        assigned = dispatch.post(
            f"/deliveries/{operation.id}/assign-provider",
            json={"provider_code": "fez", "provider_mode": "api"},
        )
        assert assigned.status_code == 200
