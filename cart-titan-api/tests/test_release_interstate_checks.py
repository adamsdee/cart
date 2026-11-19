"""The real release verifier accepts configured carriers and detects wrong quotes."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import pytest
from app.config import get_settings
from app.models import Provider
from test_interstate_option_creation import admin, base_admin, add
from test_editable_interstate_prices import rates, quote

spec=importlib.util.spec_from_file_location('release_checks',Path(__file__).resolve().parents[2]/'deploy/hetzner/scripts/post_deploy_regression.py')
checks=importlib.util.module_from_spec(spec);spec.loader.exec_module(checks)


def validate(client, enabled=True):
    rows=client.get('/settings/pricing-rules').json()['items']
    meta=client.get('/settings/interstate-options/meta').json()
    lookup=checks.interstate_rate_lookup(rows,meta)
    for store in ['uby','trr']:
        expected=checks.expected_interstate_options(lookup,meta,store=store,state='FC',zone='north_central',enabled=enabled,requested_at='2026-10-18T10:00:00+01:00')
        checks.verify_interstate_options(quote(client,'FC',store=store),expected,store)
    return rows,meta,lookup


def test_release_check_accepts_baseline_then_added_gig_and_combined_mode(admin,monkeypatch):
    client,_=admin
    rows,meta,_=validate(client)
    assert len(meta['base_rate_keys'])==20
    assert add(client).status_code==200
    validate(client)
    monkeypatch.setattr(get_settings(),'interstate_provider_rate_card_enabled',False)
    validate(client,False)


def test_release_check_preserves_suspended_provider_exclusion(admin):
    client,db=admin
    assert add(client).status_code==200
    db.get(Provider,'gig').is_active=False;db.commit()
    validate(client)


@pytest.mark.parametrize('change',['missing_base','duplicate_base','duplicate_carrier','unknown_identity'])
def test_rate_identity_validation_keeps_real_failures(admin,change):
    client,_=admin;assert add(client).status_code==200
    rows,meta,_=validate(client)
    rows=deepcopy(rows);base=next(r for r in rows if r['area_code']=='abc_default');gig=next(r for r in rows if r['area_code']=='carrier:gig')
    if change=='missing_base':rows.remove(base)
    elif change=='duplicate_base':rows.append({**base,'id':'duplicate'})
    elif change=='duplicate_carrier':rows.append({**gig,'id':'duplicate'})
    else:gig['area_code']='unknown'
    with pytest.raises(AssertionError):checks.interstate_rate_lookup(rows,meta)


@pytest.mark.parametrize('change',['missing_gig','wrong_price','wrong_rule','duplicate_quote'])
def test_quote_validation_detects_missing_or_incorrect_configured_option(admin,change):
    client,_=admin;assert add(client).status_code==200
    _,meta,lookup=validate(client)
    expected=checks.expected_interstate_options(lookup,meta,store='uby',state='FC',zone='north_central',enabled=True,requested_at='2026-10-18T10:00:00+01:00')
    options=deepcopy(quote(client,'FC'));gig=next(r for r in options if r['provider_hint']=='gig')
    if change=='missing_gig':options.remove(gig)
    elif change=='wrong_price':gig['checkout_delivery_charge_amount']=1
    elif change=='wrong_rule':gig['metadata']['rule_refs']['price_rule_id']='wrong'
    else:options.append(deepcopy(gig))
    with pytest.raises(AssertionError):checks.verify_interstate_options(options,expected,'uby/FC')


@pytest.mark.parametrize('field,value',[('is_active',False),('approval_status','draft')])
def test_release_check_preserves_inactive_or_draft_custom_rate(admin,field,value):
    from sqlalchemy import select
    from app.models import DeliveryPricingRule
    from app.services.storefront_config_cache import invalidate_storefront_config_cache
    client,db=admin
    assert add(client).status_code==200
    row=db.scalar(select(DeliveryPricingRule).where(DeliveryPricingRule.area_code=='carrier:gig'))
    setattr(row,field,value);db.commit()
    invalidate_storefront_config_cache(store_code='uby',channel_code=None)
    validate(client)
