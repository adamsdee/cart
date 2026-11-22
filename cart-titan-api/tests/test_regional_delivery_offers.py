from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from app.main import app
from app.models.operations import FreeDeliveryPolicy
from app.schemas.storefront import WooQuoteRequest
from app.services.free_delivery_policy import upsert_free_delivery_policy
from app.services.storefront_woo_quotes import _apply_free_delivery_threshold, REFERENCE_STATE_ZONE_CODES
from app.services.token_auth import AuthContext
from test_storefront_woo_quotes_api import _build_session, _client, _seed_quote_foundation

AUTH = AuthContext(1, "test@buybetter.ng", "Test", None, (), frozenset({"admin.settings"}))
START = "2026-11-23T00:00:00+01:00"
END = "2026-12-01T00:00:00+01:00"

@pytest.fixture
def db():
    with _build_session() as session:
        yield session
    app.dependency_overrides.clear()

def save(db, scope="outside_lagos", **changes):
    return upsert_free_delivery_policy(db, auth=AUTH, payload={
        "policy_name": f"November {scope}", "store_code": "trr", "channel_code": "woocommerce",
        "is_enabled": True, "threshold_amount": "150000" if scope == "outside_lagos" else "100000",
        "destination_scope": scope, "discount_percent": "30" if scope == "outside_lagos" else "100",
        "currency_code": "NGN", "effective_from": START, "effective_to": END, **changes})

def fee(db, state="FC", subtotal="150000", country="NG", mode="delivery", at=START, base="12000.01", missing=False):
    cart = {"subtotal_amount": "200000", "lines": []}
    if not missing: cart["discounted_subtotal_amount"] = subtotal
    payload = WooQuoteRequest(channel="woocommerce", store_code="trr", cart=cart,
        customer_context={"country_code": country, "state_code": state}, fulfillment_intent={"mode": mode})
    snapshot = SimpleNamespace(channel_code="woocommerce", free_delivery_policies=tuple(db.scalars(select(FreeDeliveryPolicy))))
    return _apply_free_delivery_threshold(payload=payload, customer_charge_amount=Decimal(base), snapshot=snapshot,
        requested_at=datetime.fromisoformat(at), destination_state_code=state)

def test_regions_coexist_and_after_discount_threshold_boundaries(db):
    lagos, interstate = save(db, "lagos"), save(db)
    assert datetime.fromisoformat(lagos["effective_from"]) == datetime.fromisoformat(START)
    assert datetime.fromisoformat(interstate["effective_to"]) == datetime.fromisoformat(END)
    for state, value, expected in [("LA","99999.99","12000.01"),("LA","100000","0"),("LA","100000.01","0"),("FC","149999.99","12000.01"),("FC","150000","8400.01"),("FC","150000.01","8400.01")]:
        assert fee(db,state=state,subtotal=value)[0] == Decimal(expected)
    amount, metadata = fee(db)
    assert metadata["delivery_discount_percent"] == "30.00"
    assert metadata["delivery_discount_amount"] == "3600.00"
    assert not metadata["free_delivery_applied"]
    assert metadata["free_delivery_policy_id"] == interstate["id"]
    assert all(p.is_enabled for p in db.scalars(select(FreeDeliveryPolicy)))
    assert fee(db,state="LA",subtotal="100000")[1]["free_delivery_policy_id"] == lagos["id"]

@pytest.mark.parametrize("state", [s for s in REFERENCE_STATE_ZONE_CODES if s != "LA"])
def test_all_36_non_lagos_states_and_fct(db,state):
    save(db)
    assert fee(db,state=state,base="12000")[0] == Decimal("8400")

@pytest.mark.parametrize("changes",[{"state":"LA"},{"state":"XX"},{"state":None},{"country":"GB"},{"country":None},{"mode":"store_pickup"},{"mode":"locker_pickup"},{"missing":True}])
def test_ineligible_destinations_modes_or_missing_discounted_goods_keep_normal_fee(db,changes):
    save(db)
    assert fee(db,**changes)[0] == Decimal("12000.01")

@pytest.mark.parametrize("at,expected",[("2026-11-22T23:59:59+01:00","12000"),(START,"8400"),("2026-11-30T23:59:59.999999+01:00","8400"),(END,"12000")])
def test_full_eight_day_window_and_exclusive_end(db,at,expected):
    save(db)
    assert fee(db,at=at,base="12000")[0] == Decimal(expected)

def test_overlap_rejected_without_retiring_or_modifying_any_campaign(db):
    saved=save(db)
    with pytest.raises(HTTPException) as error: save(db,policy_name="Overlapping",discount_percent="50")
    assert error.value.status_code == 409
    rows=list(db.scalars(select(FreeDeliveryPolicy)))
    assert len(rows)==1 and rows[0].is_enabled and str(rows[0].id)==saved["id"]
    assert rows[0].discount_percent==Decimal("30")
    assert rows[0].effective_to.replace(tzinfo=UTC)==datetime.fromisoformat(END)

def test_adjacent_campaign_does_not_disable_current_campaign(db):
    save(db)
    save(db,effective_from=END,effective_to="2026-12-08T00:00:00+01:00")
    assert len(list(db.scalars(select(FreeDeliveryPolicy))))==2
    assert fee(db,at=END,base="12000")[0]==Decimal("8400")

@pytest.mark.parametrize("field,value",[("discount_percent","0"),("discount_percent","100.01"),("discount_percent","NaN"),("discount_percent","30.001"),("threshold_amount","Infinity"),("threshold_amount","150000.001"),("destination_scope","all"),("effective_to",START),("subtotal_basis","legacy_fallback")])
def test_invalid_terms_rejected_without_creating_records(db,field,value):
    with pytest.raises(HTTPException) as error: save(db,**{field:value})
    assert error.value.status_code==422
    assert list(db.scalars(select(FreeDeliveryPolicy)))==[]

def test_edit_and_disable_preserve_identity_and_other_region(db):
    lagos,interstate=save(db,"lagos"),save(db)
    changed=save(db,policy_id=interstate["id"],discount_percent="20")
    assert changed["id"]==interstate["id"]
    assert fee(db,base="12000")[0]==Decimal("9600")
    save(db,policy_id=interstate["id"],is_enabled=False)
    assert fee(db,base="12000")[0]==Decimal("12000")
    assert fee(db,state="LA",subtotal="100000")[1]["free_delivery_policy_id"]==lagos["id"]

def test_native_quote_contract_and_recalculation(db):
    _seed_quote_foundation(db); save(db)
    client=_client(db); client.headers.update({"Authorization":"Bearer storefront-secret"})
    payload={"channel":"woocommerce","store_code":"trr","currency":"NGN","requested_at":START,
        "cart":{"subtotal_amount":200000,"discounted_subtotal_amount":150000,"lines":[]},
        "customer_context":{"country_code":"NG","state_code":"FC","city_name":"Abuja"},"fulfillment_intent":{"mode":"delivery"}}
    for _ in range(2):
        response=client.post("/api/v1/storefront/woo/quotes",json=payload)
        assert response.status_code==200,response.text
        options=response.json()["options"]
        assert {o["provider_hint"] for o in options}=={"abc","fez_interstate"}
        for option in options:
            assert Decimal(str(option["checkout_delivery_charge_amount"]))==(Decimal(option["metadata"]["original_customer_charge_amount"])*Decimal(".70")).quantize(Decimal(".01"))
            assert option["metadata"]["delivery_discount_percent"]=="30.00"
    payload["cart"]["discounted_subtotal_amount"]=149999.99
    response=client.post("/api/v1/storefront/woo/quotes",json=payload)
    for option in response.json()["options"]:
        assert Decimal(str(option["checkout_delivery_charge_amount"]))==Decimal(option["metadata"]["original_customer_charge_amount"])

@pytest.mark.parametrize("now,boundary",[("2026-11-22T22:55:00+00:00",START),("2026-11-30T22:55:00+00:00",END)])
def test_quote_expiry_is_capped_at_campaign_transition(db,monkeypatch,now,boundary):
    from app.services import storefront_woo_quotes as quotes
    _seed_quote_foundation(db); save(db)
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None): return datetime.fromisoformat(now).astimezone(tz)
    monkeypatch.setattr(quotes,"datetime",Clock)
    payload=WooQuoteRequest(channel="woocommerce",store_code="trr",requested_at=now,
        cart={"subtotal_amount":150000,"discounted_subtotal_amount":150000,"lines":[]},
        customer_context={"country_code":"NG","state_code":"FC","city_name":"Abuja"},fulfillment_intent={"mode":"delivery"})
    assert datetime.fromisoformat(quotes.build_woo_quote(db,payload)["expires_at"])==datetime.fromisoformat(boundary)


def test_upgrade_existing_schema_preserves_every_historical_campaign_value(tmp_path,monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine,inspect,text
    url=f"sqlite:///{tmp_path/'historical.db'}"
    monkeypatch.setenv("CART_TITAN_DATABASE_URL",url)
    config=Config("alembic.ini");config.set_main_option("sqlalchemy.url",url)
    command.upgrade(config,"20261119_0046")
    engine=create_engine(url)
    new_columns=["destination_scope","discount_percent","subtotal_basis","end_exclusive"]
    with engine.begin() as conn:
        for column in new_columns: conn.execute(text(f"ALTER TABLE free_delivery_policy DROP COLUMN {column}"))
        before=[dict(r) for r in conn.execute(text("SELECT * FROM free_delivery_policy ORDER BY id")).mappings()]
    assert before
    command.upgrade(config,"head")
    with engine.connect() as conn:
        after=[dict(r) for r in conn.execute(text("SELECT * FROM free_delivery_policy ORDER BY id")).mappings()]
    assert [{k:v for k,v in r.items() if k not in new_columns} for r in after]==before
    assert all(r["destination_scope"]=="lagos" and r["discount_percent"]==100 and r["subtotal_basis"]=="legacy_fallback" and not r["end_exclusive"] for r in after)
    command.downgrade(config,"20261119_0046")
    assert not set(new_columns)&{c["name"] for c in inspect(engine).get_columns("free_delivery_policy")}
    with engine.connect() as conn:
        assert [dict(r) for r in conn.execute(text("SELECT * FROM free_delivery_policy ORDER BY id")).mappings()]==before


def test_discounted_fee_survives_native_order_ingestion_and_replay_once(db):
    from app.models.operations import OrderOperation
    save(db)
    charge,_=fee(db)
    client=_client(db)
    envelope={"channel_code":"WOO_ECOM","external_id":"delivery-offer-synthetic","canonical_ref":"woo_order:delivery-offer-synthetic","occurred_at":START,"source_system":"woocommerce",
        "payload":{"external_order_id":"delivery-offer-synthetic","occurred_at":START,"service_level_code":"extended","coverage_code":"interstate","state_code":"FC",
        "checkout_delivery_charge_amount":str(charge),"customer":{"name":"Synthetic fixture"},
        "line_items":[{"sku":"synthetic-goods","quantity":1,"unit_price":150000,"name":"Synthetic goods"}]}}
    first=client.post("/ingest/ymir/orders",json=envelope)
    replay=client.post("/ingest/ymir/orders",json=envelope)
    assert first.status_code==replay.status_code==202
    assert first.json()["order_operation_id"]==replay.json()["order_operation_id"]
    operation=db.scalar(select(OrderOperation))
    assert operation.checkout_delivery_charge_amount==Decimal("8400.01")
    assert operation.order_total_amount==Decimal("158400.01")
