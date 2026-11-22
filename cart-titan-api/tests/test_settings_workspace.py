from __future__ import annotations

from typing import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base
from app.models.auth import AuthUser
from app.services.auth_bootstrap import bootstrap_auth
from app.services.passwords import verify_password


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
    # Explicit management grant; Head Ops alone no longer administers staff.
    session.query(AuthUser).filter(AuthUser.email == "ops1@buybetter.ng").one().access_manager = True
    session.commit()


def _login(client: TestClient, email: str) -> None:
    response = client.post("/auth/login", json={"email": email, "password": "secret"})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def test_settings_workspace_seeds_fulfillment_pricing_and_integration_sections() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        fulfillment = client.get("/settings/fulfillment-rules")
        pricing = client.get("/settings/pricing-rules")
        integrations = client.get("/settings/integrations")

        assert fulfillment.status_code == 200
        assert pricing.status_code == 200
        assert integrations.status_code == 200

        fulfillment_items = fulfillment.json()["items"]
        pricing_items = pricing.json()["items"]
        integration_items = integrations.json()["items"]

        assert any(item["rule_name"] == "Lekki store pickup" for item in fulfillment_items)
        assert any(item["rule_name"] == "Lagos unresolved-area fallback" for item in fulfillment_items)
        assert any(item["rule_name"] == "Lagos fallback same-day" for item in pricing_items)
        assert any(item["connection_name"] == "UBY Woo checkout" for item in integration_items)


def test_settings_user_meta_exposes_available_roles() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.get("/settings/users/meta")

        assert response.status_code == 200
        role_values = {item["value"] for item in response.json()["role_options"]}
        assert "head_ops" in role_values
        assert "provider_user" in role_values


def test_settings_users_list_returns_seeded_admins() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.get("/settings/users")

        assert response.status_code == 200
        assert response.json()["total"] == 2
        first = response.json()["items"][0]
        assert "email" in first
        assert "status" in first
        assert "is_protected_admin" in first


def test_settings_admin_can_create_user_with_generated_password_and_valid_role_codes() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/settings/users",
            json={
                "email": "felix@buybetter.ng",
                "first_name": "Felix",
                "last_name": "Aondohemba",
                "generate_password": True,
                "send_welcome_email": False,
                "role_codes": ["head_ops"],
            },
        )

        assert response.status_code == 200
        assert response.json()["email"] == "felix@buybetter.ng"
        assert response.json()["role_codes"] == ["head_ops"]
        assert response.json()["created_by"] == "ops1@buybetter.ng"
        assert response.json()["temporary_password"]
        assert response.json()["welcome_email"]["status"] == "not_requested"

        user = session.query(AuthUser).filter(AuthUser.email == "felix@buybetter.ng").one()
        assert user.password_hash != response.json()["temporary_password"]
        assert verify_password(response.json()["temporary_password"], user.password_hash) is True
        assert user.first_name == "Felix"
        assert user.last_name == "Aondohemba"


def test_settings_admin_can_generate_password_draft_before_create() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/settings/users/password-draft",
            json={
                "email": "felix@buybetter.ng",
                "first_name": "Felix",
                "last_name": "Aondohemba",
                "role_codes": ["head_ops", "logistics_lead"],
            },
        )

        assert response.status_code == 200
        assert response.json()["temporary_password"]
        assert response.json()["draft_token"]


def test_settings_user_create_rejects_duplicate_email() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        first = client.post(
            "/settings/users",
            json={
                "email": "felix@buybetter.ng",
                "first_name": "Felix",
                "last_name": "Aondohemba",
                "generate_password": True,
                "send_welcome_email": False,
                "role_codes": ["head_ops"],
            },
        )
        assert first.status_code == 200

        second = client.post(
            "/settings/users",
            json={
                "email": "felix@buybetter.ng",
                "first_name": "Felix",
                "last_name": "Aondohemba",
                "generate_password": True,
                "send_welcome_email": False,
                "role_codes": ["head_ops"],
            },
        )

        assert second.status_code == 409
        assert second.json()["detail"] == "user already exists"


def test_settings_user_create_rejects_unknown_role() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/settings/users",
            json={
                "email": "felix@buybetter.ng",
                "first_name": "Felix",
                "last_name": "Aondohemba",
                "generate_password": True,
                "send_welcome_email": False,
                "role_codes": ["god_mode"],
            },
        )

        assert response.status_code == 422
        assert response.json()["detail"] == "unknown role_codes: god_mode"


def test_fulfillment_rule_meta_and_detail_expose_locked_business_options() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        listing = client.get("/settings/fulfillment-rules")
        meta = client.get("/settings/fulfillment-rules/meta")

        assert listing.status_code == 200
        assert meta.status_code == 200

        body = meta.json()
        uby_rule_id = next(item["id"] for item in listing.json()["items"] if item["store_code"] == "uby")
        detail = client.get(f"/settings/fulfillment-rules/{uby_rule_id}")

        assert detail.status_code == 200
        assert "channel_options" not in body
        assert any(option["value"] == "delivery" for option in body["fulfillment_method_options"])
        assert any(option["value"] == "store_pickup" for option in body["fulfillment_method_options"])
        assert any(option["value"] == "same_day" for option in body["service_level_options"])
        assert any(option["value"] == "extended" for option in body["service_level_options"])
        assert any(option["value"] == "lagos_fallback" for option in body["scope_type_options"])
        assert detail.json()["store_code"] == "uby"


def test_fulfillment_rule_can_be_created_submitted_and_approved_by_different_admin() -> None:
    with _build_session() as session:
        _seed_admins(session)
        maker = _client(session)
        checker = _client(session)
        _login(maker, "ops1@buybetter.ng")
        _login(checker, "ops2@buybetter.ng")

        created = maker.post(
            "/settings/fulfillment-rules",
            json={
                "rule_name": "Fez provider pickup",
                "store_code": "trr",
                "scope_type": "pickup_point",
                "area_code": "fez_lekki_pickup",
                "area_label": "Fez Lekki pickup point",
                "alias_texts": ["fez pickup", "fez lekki"],
                "fulfillment_method_code": "provider_pickup",
                "service_level_codes": [],
                "available_day_codes": ["mon", "tue", "wed", "thu", "fri", "sat"],
                "same_day_cutoff_time": "",
                "use_lagos_fallback": False,
                "pickup_location_code": "fez_lekki_hub",
                "pickup_location_label": "Fez Lekki Hub",
                "provider_code": "fez",
                "review_required": False,
                "notes": "Provision backend API before enabling.",
            },
        )
        assert created.status_code == 200
        rule_id = created.json()["id"]
        assert "channel_code" not in created.json()
        assert created.json()["approval_status"] == "draft"

        submitted = maker.post(f"/settings/fulfillment-rules/{rule_id}/submit")
        assert submitted.status_code == 200
        assert submitted.json()["approval_status"] == "pending_approval"

        blocked_same_actor = maker.post(f"/settings/fulfillment-rules/{rule_id}/approve")
        assert blocked_same_actor.status_code == 409

        approved = checker.post(f"/settings/fulfillment-rules/{rule_id}/approve")
        assert approved.status_code == 200
        assert approved.json()["approval_status"] == "approved"


def test_pricing_rule_meta_and_create_flow_use_stakeholder_fields() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        meta = client.get("/settings/pricing-rules/meta")
        assert meta.status_code == 200
        assert any(option["value"] == "NGN" for option in meta.json()["currency_options"])
        assert "channel_options" not in meta.json()

        created = client.post(
            "/settings/pricing-rules",
            json={
                "rule_name": "Lekki same-day",
                "store_code": "trr",
                "scope_type": "delivery_area",
                "area_code": "lekki",
                "area_label": "Lekki",
                "fulfillment_method_code": "delivery",
                "service_level_code": "same_day",
                "customer_charge_amount": "3000.00",
                "currency_code": "NGN",
                "priority": 10,
                "free_delivery_threshold_amount": "",
                "notes": "Seeded for pricing review.",
            },
        )

        assert created.status_code == 200
        assert "channel_code" not in created.json()
        assert created.json()["customer_charge_amount"] == "3000.00"
        assert created.json()["approval_status"] == "approved"


def test_settings_admin_can_save_free_delivery_policy() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        meta = client.get("/settings/free-delivery-policy/meta")
        assert meta.status_code == 200
        assert any(option["value"] == "woocommerce" for option in meta.json()["channel_options"])

        initial = client.get("/settings/free-delivery-policy")
        assert initial.status_code == 200
        assert initial.json()["items"] == []
        assert initial.json()["defaults"]["is_enabled"] is False
        assert initial.json()["defaults"]["threshold_amount"] == "120000.00"

        saved = client.patch(
            "/settings/free-delivery-policy",
            json={
                "policy_name": "TRR free delivery",
                "store_code": "trr",
                "channel_code": "woocommerce",
                "is_enabled": True,
                "threshold_amount": "120000.00",
                "currency_code": "NGN",
                "effective_from": None,
                "effective_to": None,
                "notes": "Enabled by operations.",
            },
        )

        assert saved.status_code == 200
        assert saved.json()["policy_name"] == "TRR free delivery"
        assert saved.json()["is_enabled"] is True
        assert saved.json()["threshold_amount"] == "120000.00"
        assert saved.json()["updated_by"] == "ops1@buybetter.ng"

        campaign = client.patch(
            "/settings/free-delivery-policy",
            json={
                "policy_name": "Lagos free delivery campaign",
                "store_code": "trr",
                "channel_code": "woocommerce",
                "is_enabled": True,
                "threshold_amount": "100000.00",
                "currency_code": "NGN",
                "effective_from": "2026-10-05T00:00:00+01:00",
                "effective_to": "2026-10-10T23:59:59+01:00",
                "notes": "Free delivery in Lagos from Monday 5 to Saturday 10 October.",
            },
        )

        # Same-area replacement now requires an explicit edit/disable, never
        # silently retires an enabled campaign (including future campaigns).
        assert campaign.status_code == 409
        listed = client.get("/settings/free-delivery-policy").json()
        assert listed["total"] == 1
        assert listed["items"][0]["is_enabled"] is True
        assert listed["items"][0]["effective_to"] is None
        disabled = client.patch("/settings/free-delivery-policy", json={
            "policy_id": saved.json()["id"], "policy_name": "TRR free delivery",
            "store_code": "trr", "channel_code": "woocommerce", "is_enabled": False,
            "threshold_amount": "120000.00", "currency_code": "NGN",
        })
        assert disabled.status_code == 200
        assert disabled.json()["id"] == saved.json()["id"]
        assert disabled.json()["effective_to"] is None
        campaign = client.patch("/settings/free-delivery-policy", json={
            "policy_name": "Lagos free delivery campaign", "store_code": "trr",
            "channel_code": "woocommerce", "is_enabled": True, "threshold_amount": "100000.00",
            "effective_from": "2026-10-05T00:00:00+01:00", "effective_to": "2026-10-10T23:59:59+01:00",
        })
        assert campaign.status_code == 200, campaign.text
        listed = client.get("/settings/free-delivery-policy").json()
        assert listed["total"] == 2
        assert next(row for row in listed["items"] if row["id"] == saved.json()["id"])["is_enabled"] is False


def test_pricing_rule_create_canonicalizes_legacy_extreme_to_extended() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        created = client.post(
            "/settings/pricing-rules",
            json={
                "rule_name": "Lekki extended",
                "store_code": "trr",
                "scope_type": "delivery_area",
                "area_code": "lekki",
                "area_label": "Lekki",
                "fulfillment_method_code": "delivery",
                "service_level_code": "extreme",
                "customer_charge_amount": "4500.00",
                "currency_code": "NGN",
                "priority": 30,
                "notes": "Legacy import compatibility.",
            },
        )

        assert created.status_code == 200
        assert created.json()["service_level_code"] == "extended"


def test_integration_setting_hides_secret_values_but_exposes_config_state() -> None:
    with _build_session() as session:
        _seed_admins(session)
        maker = _client(session)
        checker = _client(session)
        _login(maker, "ops1@buybetter.ng")
        _login(checker, "ops2@buybetter.ng")

        created = maker.post(
            "/settings/integrations",
            json={
                "connection_code": "fez_provider_pickup",
                "connection_name": "Fez provider pickup",
                "store_code": "trr",
                "purpose_code": "provider_pickup",
                "purpose_label": "Provider pickup handover",
                "update_method": "backend_api",
                "status_code": "configured",
                "backend_secret_configured": True,
                "integration_enabled": False,
                "provider_code": "fez",
                "notes": "Secrets stay on the backend.",
            },
        )
        assert created.status_code == 200
        integration_id = created.json()["id"]
        assert "secret_value" not in str(created.json()).lower()
        assert "api_key" not in str(created.json()).lower()

        submitted = maker.post(f"/settings/integrations/{integration_id}/submit")
        assert submitted.status_code == 200
        approved = checker.post(f"/settings/integrations/{integration_id}/approve")
        assert approved.status_code == 200
        assert approved.json()["approval_status"] == "approved"


def test_free_delivery_repeated_edits_keep_identity_history_and_actor() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")
        payload = {
            "policy_name": "Existing campaign", "store_code": "trr",
            "channel_code": "woocommerce", "is_enabled": True,
            "threshold_amount": "120000.00", "currency_code": "NGN",
            "effective_from": "2026-10-01T09:00:00Z",
            "effective_to": "2026-12-31T18:00:07.806095Z", "notes": "Keep this history",
        }
        created = client.patch("/settings/free-delivery-policy", json=payload)
        assert created.status_code == 200
        policy_id = created.json()["id"]
        for end in [payload["effective_to"], "2026-12-30T18:00:00Z", "2026-12-29T18:00:00Z"]:
            saved = client.patch("/settings/free-delivery-policy", json={
                **payload, "policy_id": policy_id, "is_enabled": False, "effective_to": end,
            })
            assert saved.status_code == 200
            item = saved.json()
            assert item["id"] == policy_id
            assert item["is_enabled"] is False
            assert item["updated_by"] == "ops1@buybetter.ng"
            assert item["threshold_amount"] == "120000.00"
            assert item["notes"] == "Keep this history"
            assert item["effective_from"].startswith("2026-10-01T09:00:00")
            assert item["effective_to"].startswith(str(end).removesuffix("Z"))
            assert client.get("/settings/free-delivery-policy").json()["total"] == 1
