from decimal import Decimal

import pytest

from app.models import DeliveryArea, FulfillmentRoute, OrderOperation, OrderOperationLine
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


def seed_service_matrix(db, status="needs_printing"):
    base = _seed_foundation(db)
    base.external_order_ref = "standard_mainland"
    base.current_status = status
    db.add_all([DeliveryArea(store_code="woocommerce", delivery_area_code="lekki", state_code="LA", city_label="Lekki", zone_group_code="lagos_island"), DeliveryArea(store_code="woocommerce", delivery_area_code="abuja", state_code="FC", city_label="Abuja", zone_group_code="interstate")])
    routes = [
        ("lekki_store_pickup", "store_pickup"),
        ("surulere_store_pickup", "store_pickup"),
        ("lekki_locker_pickup", "locker_pickup"),
        ("abuja_fez_locker_pickup", "locker_pickup"),
    ]
    for code, method in routes:
        db.add(FulfillmentRoute(route_code=code, route_name=code.replace("_", " "), handover_mode="pickup", provider_fulfillment_method_code=method))
    specs = [
        ("same_island", "same_day", "lagos_island", "standard_delivery", None),
        ("same_mainland", "same_day", "lagos_mainland", "standard_delivery", None),
        ("extended_local", "extended", "lagos_mainland", "standard_delivery", None),
        ("extended_legacy", "extreme", "lagos_island", "standard_delivery", None),
        ("extended_interstate", "extended", "interstate", "standard_delivery", None),
        ("lekki_store", "pickup", None, "lekki_store_pickup", "lekki_store"),
        ("surulere_store", "pickup", None, "surulere_store_pickup", "surulere_store"),
        ("lekki_locker", "locker", None, "lekki_locker_pickup", "lekki_smart_locker"),
        ("fez_apo", "locker", None, "abuja_fez_locker_pickup", "abuja_apo_ap_locker"),
        ("fez_maitama", "locker", None, "abuja_fez_locker_pickup", "abuja_maitama_ap_locker"),
        ("delivery_with_locker_text", "standard", "lagos_island", "standard_delivery", None),
    ]
    for name, speed, coverage, route, pickup in specs:
        op = OrderOperation(external_order_ref=name, storefront_code="woocommerce", channel_code="ECOM",
            route_code=route, service_level_code=speed, coverage_code=coverage,
            delivery_area_code="abuja" if name.startswith("fez_") or coverage=="interstate" else "lekki" if coverage=="lagos_island" else "yaba",
            state_code="FC" if name.startswith("fez_") or coverage == "interstate" else "LA",
            pickup_location_code=pickup,
            pickup_location_label="FEZ Lekki locker depot" if name=="delivery_with_locker_text" else pickup,
            current_status=status, payment_state="cleared", is_actionable=True,
            customer_name_snapshot="Service test", currency_code="NGN", order_total_amount=Decimal("1000.00"))
        db.add(op); db.flush()
        db.add(OrderOperationLine(order_operation_id=op.id, external_line_ref=name, product_ref="test:service", sku="TEST-SERVICE", product_name_snapshot="Service test", quantity_ordered=1, unit_price_amount=Decimal("1000.00"), line_total_amount=Decimal("1000.00")))
    db.commit()


@pytest.mark.parametrize("endpoint,bucket,status", [
    ("/orders", "needs_printing", "needs_printing"),
    ("/deliveries", "ready", "ready"),
    ("/orders", "finance_all", "needs_printing"),
])
def test_service_filters_match_counts_and_keep_query_paths_consistent(endpoint, bucket, status):
    with _build_session() as db:
        seed_service_matrix(db, status)
        client = _client_with_seed(db)
        _login(client, "ops@buybetter.ng")
        def read(**filters):
            response = client.get(endpoint, params={"bucket":bucket, **filters})
            assert response.status_code == 200
            return response.json()
        original = {(op.id, op.route_code, op.service_level_code, op.order_total_amount, op.current_status) for op in db.query(OrderOperation)}
        baseline = read()
        assert baseline["total"] == 12
        expected_speeds = {"same_day":2, "standard":2, "extended":3}
        assert {f["key"]:f["count"] for f in baseline["service_level_filters"] if f["key"]!="all"} == expected_speeds
        expected_routes = {"lekki_pickup":1,"surulere_pickup":1,"lekki_locker":1,"fez_locker":2,"lagos_mainland":3,"lagos_island":3,"interstate":3}
        assert {f["key"]:f["count"] for f in baseline["route_filters"] if f["key"]!="all"} == expected_routes
        for field, options in [("service_level",expected_speeds),("route_filter",expected_routes)]:
            for key, count in options.items():
                assert read(**{field:key})["total"] == count
        def refs(**filters):
            return {r["external_order_ref"] for r in read(**filters)["items"]}
        assert refs(service_level="same_day",route_filter="lagos_island") == {"same_island"}
        assert refs(service_level="standard,extended",route_filter="lagos_mainland,lagos_island") == {"standard_mainland","delivery_with_locker_text","extended_local","extended_legacy"}
        assert refs(service_level="extended",route_filter="interstate") == {"extended_interstate"}
        assert refs(route_filter="lekki_pickup,lekki_locker") == {"lekki_store","lekki_locker"}
        assert refs(service_level="same_day",route_filter="surulere_pickup") == set()
        assert {(op.id, op.route_code, op.service_level_code, op.order_total_amount, op.current_status) for op in db.query(OrderOperation)} == original
