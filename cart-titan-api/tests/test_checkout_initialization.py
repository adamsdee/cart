from sqlalchemy import event, select

from app.models.operations import DeliveryPricingRule
from app.schemas.storefront import WooQuoteRequest
from app.services.checkout_initialization import initialize_checkout_configuration
from app.services.storefront_woo_quotes import build_woo_quote
from test_storefront_config_cache import _build_session
from test_storefront_cache_freshness import memory_cache as _memory_cache

memory_cache = _memory_cache


def test_initialization_preserves_prices_and_quote_requests_do_not_run_setup(memory_cache):
    with _build_session() as db:
        assert initialize_checkout_configuration(db) > 0
        rate = db.scalar(select(DeliveryPricingRule).where(DeliveryPricingRule.area_code == "abuja_apo_ap_locker", DeliveryPricingRule.store_code == "uby"))
        rate.customer_charge_amount = 3600
        db.commit()
        assert initialize_checkout_configuration(db) == 0
        db.refresh(rate)
        assert rate.customer_charge_amount == 3600
        request = WooQuoteRequest(
            store_code="uby", channel="woocommerce", currency="NGN",
            requested_at="2026-10-13T10:00:00+01:00",
            cart={"subtotal_amount":10000,"lines":[]},
            customer_context={"country_code":"NG", "state_code":"FC", "city_name":"Apo"},
            fulfillment_intent={"mode":"locker_pickup"},
        )
        first = build_woo_quote(db, request)
        statements = []
        def observe(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement.lower())
        event.listen(db.get_bind(), "before_cursor_execute", observe)
        try:
            second = build_woo_quote(db, request)
        finally:
            event.remove(db.get_bind(), "before_cursor_execute", observe)
        assert second["options"] == first["options"]
        assert next(row for row in second["options"] if row["locker_location_code"] == "abuja_apo_ap_locker")["checkout_delivery_charge_amount"] == 3600
        assert not any(sql.lstrip().startswith(("insert", "update", "delete")) for sql in statements)
        assert not any("from provider" in sql or "from integration_setting" in sql for sql in statements)
