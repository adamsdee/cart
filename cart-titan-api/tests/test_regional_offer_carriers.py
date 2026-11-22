from decimal import Decimal
from app.config import get_settings
from app.services.storefront_woo_quotes import REFERENCE_STATE_ZONE_CODES
from test_interstate_option_creation import admin as gig_admin, base_admin, add
from test_regional_delivery_offers import save,START


def test_all_native_carriers_discount_without_changing_base_rates_and_generic_fallback(gig_admin,monkeypatch):
    client,db=gig_admin
    assert add(client,customer_charge_amount="12001").status_code==200
    save(db,store_code="uby")
    for state in REFERENCE_STATE_ZONE_CODES:
        if state=="LA": continue
        payload={"channel":"woocommerce","store_code":"uby","currency":"NGN","requested_at":START,
            "cart":{"subtotal_amount":200000,"discounted_subtotal_amount":150000,"lines":[]},
            "customer_context":{"country_code":"NG","state_code":state},"fulfillment_intent":{"mode":"delivery"}}
        response=client.post("/api/v1/storefront/woo/quotes",headers={"Authorization":"Bearer storefront-secret"},json=payload)
        assert response.status_code==200,response.text
        options=response.json()["options"]
        assert {o["provider_hint"] for o in options}=={"abc","fez_interstate","gig"}
        for o in options:
            assert Decimal(str(o["checkout_delivery_charge_amount"]))==Decimal(o["metadata"]["original_customer_charge_amount"])*Decimal(".7")
        assert options[-1]["checkout_delivery_charge_amount"]==8400.7
    monkeypatch.setattr(get_settings(),"interstate_provider_rate_card_enabled",False)
    response=client.post("/api/v1/storefront/woo/quotes",headers={"Authorization":"Bearer storefront-secret"},json={**payload,"customer_context":{"country_code":"NG","state_code":"FC"}})
    options=response.json()["options"]
    assert len(options)==1 and options[0]["checkout_delivery_charge_amount"]==5425
    rows=client.get("/settings/pricing-rules").json()["items"]
    gig=next(r for r in rows if r["area_code"]=="carrier:gig")
    assert gig["customer_charge_amount"]=="12001.00"
