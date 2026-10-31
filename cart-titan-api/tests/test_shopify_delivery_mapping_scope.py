"""Customer Service must use Shopify's canonical delivery rules for Ymir orders."""
import pytest

from app.models import DeliveryArea, OrderOperation
from app.services.ymir_ingest import ingest_ymir_normalized_order
from test_api_workflow import _build_session, _client_with_seed, _login, _seed_foundation


@pytest.mark.parametrize("storefront", ["shopify", "buybetter_shopify"])
def test_shopify_mapping_uses_canonical_store_and_remains_printable(storefront):
    with _build_session() as session:
        order = _seed_foundation(session)
        order.storefront_code = storefront
        order.channel_code = "SHOPIFY_WHOLESALE"
        order.delivery_area_code = order.coverage_code = None
        session.add(DeliveryArea(store_code="buybetter_shopify", delivery_area_code="yaba", state_code="LA",
                                 city_label="Shopify Yaba", zone_group_code="lagos_mainland", is_active=True))
        session.commit()
        client = _client_with_seed(session)
        _login(client, "cs@buybetter.ng")
        path = f"/orders/{order.id}"
        options = client.get(path + "/delivery-mapping-options")
        assert options.status_code == 200
        assert [(row["delivery_area_code"], row["delivery_area_label"]) for row in options.json()["items"]] == [("yaba", "Shopify Yaba")]
        response = client.post(path + "/delivery-mapping", json={"delivery_area_code": "yaba", "coverage_code": "lagos_mainland"})
        assert response.status_code == 200
        detail = client.get(path).json()
        assert detail["delivery_area_label"] == "Shopify Yaba"
        assert detail["state_code"] == "LA" and detail["coverage_code"] == "lagos_mainland"
        _login(client, "processor@buybetter.ng")
        printed = client.post("/orders/print-batches", json={"order_operation_ids": [str(order.id)], "note": "Shopify mapping regression"})
        assert printed.status_code == 200


def test_shopify_customer_service_cannot_select_a_woo_only_area():
    with _build_session() as session:
        order = _seed_foundation(session)
        order.storefront_code = "shopify"
        order.channel_code = "SHOPIFY_WHOLESALE"
        order.delivery_area_code = order.coverage_code = None
        session.commit()
        client = _client_with_seed(session)
        _login(client, "cs@buybetter.ng")
        response = client.post(f"/orders/{order.id}/delivery-mapping", json={"delivery_area_code": "yaba", "coverage_code": "lagos_mainland"})
        assert response.status_code == 404
        session.refresh(order)
        assert order.delivery_area_code is None and order.coverage_code is None


def test_shopify_detail_does_not_borrow_the_same_named_woo_area():
    with _build_session() as session:
        order = _seed_foundation(session)
        order.storefront_code = "shopify"
        order.channel_code = "SHOPIFY_WHOLESALE"
        session.commit()
        client = _client_with_seed(session)
        _login(client, "cs@buybetter.ng")
        assert client.get(f"/orders/{order.id}").json()["delivery_area_label"] is None


def test_shopify_ingest_and_update_resolve_the_canonical_area():
    with _build_session() as session:
        _seed_foundation(session)
        session.add(DeliveryArea(store_code="buybetter_shopify", delivery_area_code="shopify_yaba", state_code="LA",
                                 city_label="Shopify Yaba", zone_group_code="lagos_mainland", is_active=True))
        session.commit()
        envelope = {"channel_code": "SHOPIFY_WHOLESALE", "source_system": "shopify", "external_id": "SHOP-123",
                    "payload": {"delivery_area_code": "shopify_yaba", "currency_code": "NGN",
                                "line_items": [{"sku": "SKU-001", "quantity": 1, "unit_price": "1000.00"}]}}
        identifier, created = ingest_ymir_normalized_order(session, envelope)
        assert created
        order = session.get(OrderOperation, identifier)
        assert order.state_code == "LA" and order.coverage_code == "lagos_mainland"
        order.state_code = order.coverage_code = None
        session.commit()
        second_identifier, created = ingest_ymir_normalized_order(session, envelope)
        assert second_identifier == identifier and not created
        session.refresh(order)
        assert order.state_code == "LA" and order.coverage_code == "lagos_mainland"
