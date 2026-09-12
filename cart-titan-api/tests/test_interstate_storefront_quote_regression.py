from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base
from app.models.operations import DeliveryArea, ReferenceState
from app.repositories.delivery_rules import create_delivery_area, create_reference_state
from app.services.settings_workspace import ensure_seeded_settings_workspace
from app.services.storefront_config_cache import clear_in_process_storefront_config_cache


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


def _seed_interstate_foundation(session: Session) -> None:
    ensure_seeded_settings_workspace(session)
    create_delivery_area(
        session,
        DeliveryArea(
            delivery_area_code="fc_standard_delivery",
            store_code="trr",
            state_code="FC",
            city_label="Abuja Municipal Area Council",
            zone_group_code="interstate",
            is_active=True,
        ),
    )
    create_reference_state(
        session,
        ReferenceState(
            country_code="NG",
            state_code="FC",
            state_name="FCT",
            geopolitical_zone_code="north_central",
            is_active=True,
        ),
    )
    create_reference_state(
        session,
        ReferenceState(
            country_code="NG",
            state_code="ON",
            state_name="Ondo",
            geopolitical_zone_code="south_west",
            is_active=True,
        ),
    )
    session.commit()


def test_abuja_checkout_quote_returns_explicit_interstate_provider_options() -> None:
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        _seed_interstate_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-08-17T09:30:00+01:00",
                "cart": {"subtotal_amount": 35500, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_code": "FC",
                    "city_name": "Abuja Municipal Area Council",
                    "delivery_area_code": "fc_standard_delivery",
                },
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        delivery_options = [option for option in response.json()["options"] if option["mode"] == "delivery"]
        assert [option["option_code"] for option in delivery_options] == [
            "delivery.extended.fc_standard_delivery.abc",
            "delivery.extended.fc_standard_delivery.fez_interstate",
        ]

        abc_delivery = next(option for option in delivery_options if option["provider_hint"] == "abc")
        fez_delivery = next(option for option in delivery_options if option["provider_hint"] == "fez_interstate")

        assert abc_delivery["label"] == "ABC Logistics Terminal Pickup (5-7 working days)"
        assert abc_delivery["checkout_delivery_charge_amount"] == 6500
        assert abc_delivery["metadata"]["resolution_source"] == "interstate_rate_card"
        assert abc_delivery["metadata"]["terminal_pickup"] is True

        assert fez_delivery["label"] == "FEZ Delivery (5-7 working days)"
        assert fez_delivery["checkout_delivery_charge_amount"] == 7750
        assert fez_delivery["metadata"]["resolution_source"] == "interstate_rate_card"
        assert fez_delivery["metadata"]["terminal_pickup"] is False


def test_abuja_checkout_quote_returns_only_approved_fez_locker_pickup_options() -> None:
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        _seed_interstate_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-08-27T10:30:00+01:00",
                "cart": {"subtotal_amount": 35500, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_code": "FC",
                    "city_name": "Abuja Municipal Area Council",
                    "delivery_area_code": "fc_standard_delivery",
                },
                "fulfillment_intent": {"mode": "locker_pickup"},
            },
        )

        assert response.status_code == 200
        locker_options = [option for option in response.json()["options"] if option["mode"] == "locker_pickup"]
        assert [option["option_code"] for option in locker_options] == [
            "locker_pickup.abuja_apo_ap_locker",
            "locker_pickup.abuja_maitama_ap_locker",
        ]

        apo = next(option for option in locker_options if option["locker_location_code"] == "abuja_apo_ap_locker")
        maitama = next(option for option in locker_options if option["locker_location_code"] == "abuja_maitama_ap_locker")

        assert apo["label"] == "AP Filling Station, Apo"
        assert apo["checkout_delivery_charge_amount"] == 3500
        assert apo["service_level_code"] == "locker"
        assert apo["provider_hint"] == "fez"
        assert apo["metadata"]["provider_location_id"] == "2100016566"
        assert apo["metadata"]["provider_location_address"] == "AP Apo - Opp GTBank, Along GUDU ROAD, Abuja."

        assert maitama["label"] == "AP Filling Station, Maitama"
        assert maitama["checkout_delivery_charge_amount"] == 3500
        assert maitama["service_level_code"] == "locker"
        assert maitama["provider_hint"] == "fez"
        assert maitama["metadata"]["provider_location_id"] == "2100016567"
        assert maitama["metadata"]["provider_location_address"] == (
            "AP Maitama - Aguiyi Ironsi Street, Opp Transcorp Hilton, Maitama, Abuja."
        )


def test_abuja_checkout_quote_can_revalidate_single_selected_fez_locker() -> None:
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        _seed_interstate_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-08-27T10:30:00+01:00",
                "cart": {"subtotal_amount": 35500, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_code": "FC",
                    "city_name": "Abuja Municipal Area Council",
                    "delivery_area_code": "fc_standard_delivery",
                },
                "fulfillment_intent": {
                    "mode": "locker_pickup",
                    "locker_location_code": "abuja_maitama_ap_locker",
                },
            },
        )

        assert response.status_code == 200
        assert [option["locker_location_code"] for option in response.json()["options"]] == ["abuja_maitama_ap_locker"]


def test_abuja_locker_intent_for_default_woo_store_does_not_show_lagos_locker() -> None:
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        ensure_seeded_settings_workspace(session)
        session.commit()
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "uby",
                "currency": "NGN",
                "requested_at": "2026-08-27T10:30:00+01:00",
                "cart": {"subtotal_amount": 35500, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_code": "FC",
                    "city_name": "Abuja Municipal Area Council",
                },
                "fulfillment_intent": {"mode": "locker_pickup"},
            },
        )

        assert response.status_code == 200
        assert [option["locker_location_code"] for option in response.json()["options"]] == [
            "abuja_apo_ap_locker",
            "abuja_maitama_ap_locker",
        ]


@pytest.mark.parametrize(
    "city_name",
    [
        "Abaji",
        "Abuja Municipal Area Council",
        "Apo",
        "Asokoro",
        "Bwari",
        "Garki",
        "Gwagwalada",
        "Gwarinpa",
        "Gwarimpa",
        "Jabi",
        "Kuje",
        "Kubwa",
        "Kwali",
        "Life Camp",
        "Lugbe",
        "Maitama",
        "Utako",
        "Wuse",
        "Wuye",
    ],
)
def test_abuja_city_names_return_fez_locker_options(city_name: str) -> None:
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        ensure_seeded_settings_workspace(session)
        session.commit()
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "uby",
                "currency": "NGN",
                "requested_at": "2026-08-27T10:30:00+01:00",
                "cart": {"subtotal_amount": 35500, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "city_name": city_name,
                },
                "fulfillment_intent": {"mode": "locker_pickup"},
            },
        )

        assert response.status_code == 200
        assert [option["locker_location_code"] for option in response.json()["options"]] == [
            "abuja_apo_ap_locker",
            "abuja_maitama_ap_locker",
        ]
        assert [option["checkout_delivery_charge_amount"] for option in response.json()["options"]] == [3500, 3500]


def test_abuja_state_name_without_state_code_returns_fez_locker_options() -> None:
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        ensure_seeded_settings_workspace(session)
        session.commit()
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "uby",
                "currency": "NGN",
                "requested_at": "2026-08-27T10:30:00+01:00",
                "cart": {"subtotal_amount": 35500, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_name": "Federal Capital Territory",
                    "city_name": "Not separately mapped",
                },
                "fulfillment_intent": {"mode": "locker_pickup"},
            },
        )

        assert response.status_code == 200
        assert [option["locker_location_code"] for option in response.json()["options"]] == [
            "abuja_apo_ap_locker",
            "abuja_maitama_ap_locker",
        ]
        assert [option["checkout_delivery_charge_amount"] for option in response.json()["options"]] == [3500, 3500]


def test_ondo_checkout_quote_uses_preferred_abc_rate_and_south_west_fez_rate() -> None:
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        _seed_interstate_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-08-17T09:30:00+01:00",
                "cart": {"subtotal_amount": 35500, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_code": "ON",
                    "city_name": "Akure",
                },
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        delivery_options = [option for option in response.json()["options"] if option["mode"] == "delivery"]
        abc_delivery = next(option for option in delivery_options if option["provider_hint"] == "abc")
        fez_delivery = next(option for option in delivery_options if option["provider_hint"] == "fez_interstate")

        assert abc_delivery["checkout_delivery_charge_amount"] == 5500
        assert abc_delivery["metadata"]["terminal_pickup"] is True
        assert abc_delivery["metadata"]["original_customer_charge_amount"] == f"{Decimal('5500.00'):.2f}"

        assert fez_delivery["checkout_delivery_charge_amount"] == 5500
        assert fez_delivery["metadata"]["terminal_pickup"] is False
        assert fez_delivery["metadata"]["original_customer_charge_amount"] == f"{Decimal('5500.00'):.2f}"


def test_port_harcourt_quote_uses_rivers_state_name_when_state_code_missing() -> None:
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        _seed_interstate_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-09-11T10:30:00+01:00",
                "cart": {"subtotal_amount": 35500, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_name": "Rivers",
                    "city_name": "Port Harcourt",
                },
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        delivery_options = [option for option in response.json()["options"] if option["mode"] == "delivery"]
        assert {option["provider_hint"] for option in delivery_options} == {"abc", "fez_interstate"}
        assert all(option["metadata"]["state_code"] == "RI" for option in delivery_options)

        abc_delivery = next(option for option in delivery_options if option["provider_hint"] == "abc")
        fez_delivery = next(option for option in delivery_options if option["provider_hint"] == "fez_interstate")
        assert abc_delivery["checkout_delivery_charge_amount"] == 6500
        assert fez_delivery["checkout_delivery_charge_amount"] == 6500


def test_interstate_rate_card_can_be_disabled_for_strict_revert(monkeypatch) -> None:
    monkeypatch.setenv("CART_TITAN_INTERSTATE_PROVIDER_RATE_CARD_ENABLED", "false")
    get_settings.cache_clear()
    clear_in_process_storefront_config_cache()
    try:
        with _build_session() as session:
            _seed_interstate_foundation(session)
            client = _client(session)
            client.headers.update({"Authorization": "Bearer storefront-secret"})

            response = client.post(
                "/api/v1/storefront/woo/quotes",
                json={
                    "channel": "woocommerce",
                    "store_code": "trr",
                    "currency": "NGN",
                    "requested_at": "2026-08-17T09:30:00+01:00",
                    "cart": {"subtotal_amount": 35500, "lines": []},
                    "customer_context": {
                        "country_code": "NG",
                        "state_code": "FC",
                        "city_name": "Abuja Municipal Area Council",
                        "delivery_area_code": "fc_standard_delivery",
                    },
                    "fulfillment_intent": {"mode": "delivery"},
                },
            )

            assert response.status_code == 200
            delivery_options = [option for option in response.json()["options"] if option["mode"] == "delivery"]
            assert [option["option_code"] for option in delivery_options] == ["delivery.extended.fc_standard_delivery"]
            delivery = delivery_options[0]
            assert delivery["label"] == "Interstate Delivery (5-7 working days)"
            assert delivery["checkout_delivery_charge_amount"] == 7750
            assert delivery["provider_hint"] is None
            assert delivery["metadata"]["resolution_source"] == "interstate_generic_revert"
    finally:
        monkeypatch.delenv("CART_TITAN_INTERSTATE_PROVIDER_RATE_CARD_ENABLED", raising=False)
        get_settings.cache_clear()
