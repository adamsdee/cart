import pytest

from app.config import get_settings
from test_provider_directory import _build_session, _seed_admins, _client, _login


@pytest.fixture(autouse=True)
def automatic_policy(monkeypatch):
    monkeypatch.setenv("CART_TITAN_PROVIDER_AUTO_APPROVAL_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_seeded_partners_approved_without_fabricating_readiness():
    with _build_session() as db:
        _seed_admins(db)
        client = _client(db)
        _login(client, "ops1@buybetter.ng")
        rows = client.get("/settings/providers").json()["items"]
        assert len(rows) == 15
        assert all(row["approval_status"] == "approved" for row in rows)
        assert all(not row["is_assignable"] for row in rows)
        assert client.get("/settings/providers/fez_interstate").json()["approval_required"] is False


def test_create_and_save_auto_approve_but_incomplete_and_inactive_partners_stay_unassignable():
    with _build_session() as db:
        _seed_admins(db)
        client = _client(db)
        _login(client, "ops1@buybetter.ng")
        created = client.post("/settings/providers", json={
            "provider_name": "New courier", "provider_mode": "manual_update",
            "contact_name": "Dispatch", "office_address": "Test office", "contact_phone": "08000000000",
            "service_codes": ["standard"], "coverage_codes": ["interstate"],
            "fulfillment_method_codes": ["provider_delivery"],
        })
        assert created.status_code == 200, created.text
        row = created.json()
        assert row["approval_status"] == "approved" and row["approval_required"] is False
        assert row["approved_by"] == "ops1@buybetter.ng" and row["approved_at"]
        assert row["is_assignable"] is True
        path = "/settings/providers/" + row["provider_code"]
        incomplete = client.patch(path, json={"contact_name": ""}).json()
        assert incomplete["approval_status"] == "approved"
        assert incomplete["is_assignable"] is False and "contact_name" in incomplete["missing_fields"]
        inactive = client.patch(path, json={"contact_name": "Dispatch", "is_active": False}).json()
        assert inactive["approval_status"] == "approved" and inactive["is_assignable"] is False


def test_existing_checkout_branch_can_be_enabled_and_approved_with_normal_save():
    from app.models.operations import Provider
    with _build_session() as db:
        _seed_admins(db)
        db.add(Provider(provider_code="fez_interstate", provider_name="Fez Interstate", provider_mode="manual_update",
            is_active=False, approval_status="draft", contact_name="Fez", contact_phone="08000000000",
            office_address="Office", service_codes=["standard"], coverage_codes=["interstate"],
            fulfillment_method_codes=["provider_delivery"]))
        db.commit()
        client = _client(db)
        _login(client, "ops1@buybetter.ng")
        response = client.patch("/settings/providers/fez_interstate", json={"is_active": True})
        assert response.status_code == 200, response.text
        row = response.json()
        assert row["provider_code"] == "fez_interstate"
        assert row["approval_status"] == "approved" and row["is_assignable"] is True


def test_automatic_policy_does_not_allow_unauthenticated_directory_writes():
    with _build_session() as db:
        client = _client(db)
        assert client.post("/settings/providers", json={"provider_name": "Denied", "provider_mode": "manual_update"}).status_code == 401


def test_approval_unblocks_same_checkout_assignment_without_print_or_reassignment():
    from app.models.operations import Provider, ProviderAssignment
    from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = "ready"
        branch = Provider(provider_code="fez_interstate", provider_name="Fez Interstate", provider_mode="manual_update",
            is_active=False, approval_status="draft", contact_name="Fez", contact_phone="08000000000",
            office_address="Office", service_codes=["standard"], coverage_codes=["interstate"],
            fulfillment_method_codes=["provider_delivery"])
        db.add(branch)
        db.flush()
        selection = ProviderAssignment(order_operation_id=order.id, provider_code=branch.provider_code,
            provider_mode=branch.provider_mode, assignment_status="selected_at_checkout", assigned_by="woo_checkout")
        db.add(selection)
        db.commit()
        client = _client_with_seed(db)
        _login(client, "ops@buybetter.ng")
        request = {"order_operation_ids": [str(order.id)]}
        before = client.post("/workflow/eligibility", json=request).json()["items"][0]
        assert before["actions"]["handover"] is not None
        response = client.patch("/settings/providers/fez_interstate", json={"is_active": True})
        assert response.status_code == 200, response.text
        after = client.post("/workflow/eligibility", json=request).json()["items"][0]
        assert after["assignment_id"] == str(selection.id) and after["provider_code"] == "fez_interstate"
        assert after["actions"]["handover"] is None
        assert client.get(f"/orders/{order.id}").json()["print_batch_ids"] == []
        db.refresh(order)
        assert order.current_status == "ready"
