from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base
from app.models.operations import DeliveryArea, DeliveryFallbackRule, DeliveryPriceRule, DeliveryRouteEligibility, SameDayEligibilityPolicy
from app.repositories.delivery_rules import (
    create_delivery_area,
    create_delivery_fallback_rule,
    create_delivery_price_rule,
    create_delivery_route_eligibility,
    create_same_day_eligibility_policy,
    retire_delivery_fallback_rule_with_successor,
    retire_delivery_price_rule_with_successor,
    retire_same_day_eligibility_policy_with_successor,
)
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


def _login(client: TestClient, email: str) -> None:
    response = client.post("/auth/login", json={"email": email, "password": "secret"})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def _seed_normalized_rule_history(session: Session) -> str:
    create_delivery_area(
        session,
        DeliveryArea(
            delivery_area_code="agungi",
            store_code="trr",
            state_code="LA",
            city_label="Agungi",
            zone_group_code="dual_option",
            is_active=True,
        ),
    )
    create_delivery_route_eligibility(
        session,
        DeliveryRouteEligibility(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            is_allowed=True,
            source_note="initial workbook import",
        ),
    )
    original = create_delivery_price_rule(
        session,
        DeliveryPriceRule(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("3000.00"),
            currency_code="NGN",
            priority=100,
            source_note="initial workbook import",
        ),
    )
    successor = retire_delivery_price_rule_with_successor(
        session,
        original_rule_id=original.id,
        retired_by="system_seed",
        successor=DeliveryPriceRule(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("4000.00"),
            currency_code="NGN",
            priority=100,
            source_note="fuel price update",
        ),
    )
    session.commit()
    return str(successor.id)


def test_delivery_rules_directory_lists_merged_active_rows_with_history_count() -> None:
    with _build_session() as session:
        _seed_admins(session)
        _seed_normalized_rule_history(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.get("/settings/delivery-rules")

        assert response.status_code == 200
        items = response.json()["items"]
        assert len(items) == 1
        assert items[0]["delivery_area_code"] == "agungi"
        assert items[0]["delivery_area_label"] == "Agungi"
        assert items[0]["service_level_code"] == "same_day"
        assert items[0]["customer_charge_amount"] == "4000.00"
        assert items[0]["is_allowed"] is True
        assert items[0]["price_history_count"] == 2


def test_delivery_rule_update_versions_price_and_eligibility_without_deleting_history() -> None:
    with _build_session() as session:
        _seed_admins(session)
        rule_id = _seed_normalized_rule_history(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        updated = client.patch(
            f"/settings/delivery-rules/{rule_id}",
            json={
                "customer_charge_amount": "4500.00",
                "is_allowed": False,
                "source_note": "temporary disable and uplift",
            },
        )

        assert updated.status_code == 200
        body = updated.json()
        assert body["customer_charge_amount"] == "4500.00"
        assert body["is_allowed"] is False
        assert body["price_history_count"] == 3

        detail = client.get(f"/settings/delivery-rules/{body['id']}")
        assert detail.status_code == 200
        history = detail.json()["price_history"]
        assert [row["customer_charge_amount"] for row in history] == ["4500.00", "4000.00", "3000.00"]
        assert history[0]["is_active"] is True
        assert history[1]["is_active"] is False
        assert history[2]["is_active"] is False


def _seed_fallback_rule_history(session: Session) -> str:
    original = create_delivery_fallback_rule(
        session,
        DeliveryFallbackRule(
            store_code="trr",
            state_code="LA",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("3500.00"),
            currency_code="NGN",
            requires_unresolved_area=True,
            source_note="initial lagos fallback",
        ),
    )
    successor = retire_delivery_fallback_rule_with_successor(
        session,
        original_rule_id=original.id,
        retired_by="system_seed",
        successor=DeliveryFallbackRule(
            store_code="trr",
            state_code="LA",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("4000.00"),
            currency_code="NGN",
            requires_unresolved_area=True,
            source_note="fuel uplift",
        ),
    )
    session.commit()
    return str(successor.id)


def test_fallback_rules_directory_lists_explicit_unresolved_area_rules() -> None:
    with _build_session() as session:
        _seed_admins(session)
        _seed_fallback_rule_history(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.get("/settings/fallback-rules")

        assert response.status_code == 200
        items = response.json()["items"]
        assert len(items) == 1
        assert items[0]["state_code"] == "LA"
        assert items[0]["service_level_code"] == "same_day"
        assert items[0]["customer_charge_amount"] == "4000.00"
        assert items[0]["requires_unresolved_area"] is True
        assert items[0]["history_count"] == 2


def test_fallback_rule_update_versions_charge_without_losing_prior_history() -> None:
    with _build_session() as session:
        _seed_admins(session)
        rule_id = _seed_fallback_rule_history(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        updated = client.patch(
            f"/settings/fallback-rules/{rule_id}",
            json={
                "customer_charge_amount": "4500.00",
                "source_note": "temporary surge uplift",
            },
        )

        assert updated.status_code == 200
        body = updated.json()
        assert body["customer_charge_amount"] == "4500.00"
        assert body["history_count"] == 3
        assert body["requires_unresolved_area"] is True

        detail = client.get(f"/settings/fallback-rules/{body['id']}")
        assert detail.status_code == 200
        history = detail.json()["history"]
        assert [row["customer_charge_amount"] for row in history] == ["4500.00", "4000.00", "3500.00"]
        assert all(row["requires_unresolved_area"] is True for row in history)


def test_fallback_rule_cannot_disable_unresolved_area_guard() -> None:
    with _build_session() as session:
        _seed_admins(session)
        rule_id = _seed_fallback_rule_history(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.patch(
            f"/settings/fallback-rules/{rule_id}",
            json={"requires_unresolved_area": False},
        )

        assert response.status_code == 422
        assert response.json()["detail"] == "fallback rules must remain unresolved-area only"


def test_coverage_directory_lists_default_area_rows_and_can_toggle_visibility() -> None:
    with _build_session() as session:
        _seed_admins(session)
        create_delivery_area(
            session,
            DeliveryArea(
                delivery_area_code="agungi",
                store_code="trr",
                state_code="LA",
                city_label="Agungi",
                zone_group_code="dual_option",
                is_active=True,
            ),
        )
        session.commit()

        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        directory = client.get("/settings/coverage")
        assert directory.status_code == 200
        items = directory.json()["items"]
        assert len(items) == 1
        assert items[0]["mapping_scope"] == "delivery_area_default"
        assert items[0]["visible"] is True

        updated = client.patch(
            "/settings/coverage",
            json={
                "store_code": "trr",
                "delivery_area_code": "agungi",
                "visible": False,
            },
        )
        assert updated.status_code == 200
        assert updated.json()["visible"] is False

        refreshed = client.get("/settings/coverage")
        assert refreshed.status_code == 200
        assert refreshed.json()["items"][0]["visible"] is False


def test_fallback_rule_can_be_created_for_zone_scope() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/settings/fallback-rules",
            json={
                "store_code": "trr",
                "scope_type": "zone",
                "geopolitical_zone_code": "south_west",
                "fulfillment_method_code": "delivery",
                "service_level_code": "standard",
                "customer_charge_amount": "3300.00",
                "currency_code": "NGN",
                "source_note": "regional fallback",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["scope_type"] == "zone"
        assert body["state_code"] is None
        assert body["geopolitical_zone_code"] == "south_west"
        assert body["customer_charge_amount"] == "3300.00"


def test_reference_state_bootstrap_and_geography_import_routes_work() -> None:
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        bootstrap = client.post("/settings/coverage/reference-states/bootstrap")
        assert bootstrap.status_code == 200
        assert bootstrap.json()["created"] >= 1

        imported = client.post(
            "/settings/coverage/reference-geography/import",
            json={
                "lgas": [
                    {"state_code": "LA", "lga_code": "eti_osa", "lga_name": "Eti-Osa"},
                    {"state_code": "LA", "lga_code": "ikeja", "lga_name": "Ikeja"},
                ]
            },
        )
        assert imported.status_code == 200
        assert imported.json()["created_lgas"] == 2
        assert imported.json()["lga_count"] >= 2


def _seed_same_day_policy_history(session: Session) -> str:
    original = create_same_day_eligibility_policy(
        session,
        SameDayEligibilityPolicy(
            store_code="trr",
            service_level_code="same_day",
            timezone_name="Africa/Lagos",
            weekday_numbers=[1, 2, 3, 4, 5, 6],
            cutoff_time_local="11:00",
            source_note="initial same-day policy",
        ),
    )
    successor = retire_same_day_eligibility_policy_with_successor(
        session,
        original_policy_id=original.id,
        retired_by="system_seed",
        successor=SameDayEligibilityPolicy(
            store_code="trr",
            service_level_code="same_day",
            timezone_name="Africa/Lagos",
            weekday_numbers=[1, 2, 3, 4, 5, 6],
            cutoff_time_local="12:00",
            source_note="cutoff extension",
        ),
    )
    session.commit()
    return str(successor.id)


def test_same_day_policy_directory_lists_active_policy_with_history_count() -> None:
    with _build_session() as session:
        _seed_admins(session)
        _seed_same_day_policy_history(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.get("/settings/same-day-policies")

        assert response.status_code == 200
        items = response.json()["items"]
        assert len(items) == 1
        assert items[0]["store_code"] == "trr"
        assert items[0]["service_level_code"] == "same_day"
        assert items[0]["cutoff_time_local"] == "12:00"
        assert items[0]["weekday_numbers"] == [1, 2, 3, 4, 5, 6]
        assert items[0]["history_count"] == 2


def test_same_day_policy_update_versions_cutoff_and_weekdays_without_deleting_history() -> None:
    with _build_session() as session:
        _seed_admins(session)
        policy_id = _seed_same_day_policy_history(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        updated = client.patch(
            f"/settings/same-day-policies/{policy_id}",
            json={
                "cutoff_time_local": "13:00",
                "weekday_numbers": [1, 2, 3, 4, 5],
                "source_note": "saturday removed",
            },
        )

        assert updated.status_code == 200
        body = updated.json()
        assert body["cutoff_time_local"] == "13:00"
        assert body["weekday_numbers"] == [1, 2, 3, 4, 5]
        assert body["history_count"] == 3

        detail = client.get(f"/settings/same-day-policies/{body['id']}")
        assert detail.status_code == 200
        history = detail.json()["history"]
        assert [row["cutoff_time_local"] for row in history] == ["13:00", "12:00", "11:00"]
        assert history[0]["weekday_numbers"] == [1, 2, 3, 4, 5]
        assert history[1]["weekday_numbers"] == [1, 2, 3, 4, 5, 6]
        assert history[2]["weekday_numbers"] == [1, 2, 3, 4, 5, 6]
