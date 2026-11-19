#!/usr/bin/env python3
"""Read-only deployment regression checks against the running public API.

Configuration is read from the target host, never emitted. Quote calls only
record normal quote audits; they do not create orders or contact providers.
"""
import json
import os
from decimal import Decimal
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def interstate_rate_lookup(rows, meta):
    """Check persisted identities, allowing the owner's configured carrier rows."""
    rates = [row for row in rows if row['scope_type'] == 'interstate_rate']
    lookup = {(row['store_code'], row['area_code']): row for row in rates}
    assert len(lookup) == len(rates), 'Duplicate interstate price identities'
    required = {(row['store_code'], row['area_code']) for row in meta['base_rate_keys']}
    assert required and required.issubset(lookup), 'Required interstate rate is missing'
    prefix = meta['carrier_rate_prefix']
    assert prefix, 'Carrier rate identity is missing'
    for key, row in lookup.items():
        if key in required:
            assert row['is_active'] and row['approval_status'] == 'approved', 'Required interstate rate is not ready'
        else:
            assert row['area_code'].startswith(prefix) and row['area_code'].removeprefix(prefix), 'Unknown interstate rate identity'
    return lookup


def expected_interstate_options(lookup, meta, *, store, state, zone, enabled, requested_at):
    abc = lookup[store, f'abc_{state}' if state in ('KW', 'OG', 'ON') else 'abc_default']
    fez = lookup[store, f'fez_{zone}']
    if not enabled:
        return {None: max((abc, fez), key=lambda row: Decimal(row['customer_charge_amount']))}
    expected = {'abc': abc, 'fez_interstate': fez}
    eligible = {row['value'] for row in meta['provider_options']}
    prefix = meta['carrier_rate_prefix']
    at = datetime.fromisoformat(requested_at)
    for (row_store, area), row in lookup.items():
        if row_store != store or not area.startswith(prefix):
            continue
        provider = area.removeprefix(prefix)
        if provider not in eligible or not row['is_active'] or row['approval_status'] != 'approved':
            continue
        if (row['fulfillment_method_code'], row['service_level_code'], row['currency_code']) != ('delivery', 'extended', 'NGN'):
            continue
        def timestamp(value):
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        if row.get('effective_from') and at < timestamp(row['effective_from']):
            continue
        if row.get('effective_to') and at > timestamp(row['effective_to']):
            continue
        expected[provider] = row
    return expected


def verify_interstate_options(options, expected, label):
    actual = {row.get('provider_hint'): row for row in options}
    assert len(actual) == len(options) and set(actual) == set(expected), f'{label}: configured interstate options differ'
    for provider, row in expected.items():
        option = actual[provider]
        assert Decimal(str(option['checkout_delivery_charge_amount'])) == Decimal(row['customer_charge_amount']), f'{label}: interstate quote differs from saved rate'
        assert option['metadata']['rule_refs']['price_rule_id'] == row['id'], f'{label}: interstate quote names the wrong price'


def run():
    base = os.environ['PUBLIC_API_BASE_URL'].rstrip('/')
    admin_token = os.environ['ADMIN_TOKEN']
    env = {}
    for line in Path(os.environ['BACKEND_ENV']).read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            env[key.strip()] = value.strip().strip('\"\'').replace('$$', '$')
    secret = env.get('CART_TITAN_STOREFRONT_SHARED_SECRET')
    if not secret:
        raise RuntimeError('Storefront quote credential is missing')

    def request(path, token=None, payload=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        req = Request(base + path, headers=headers,
                      data=None if payload is None else json.dumps(payload).encode())
        with urlopen(req, timeout=30) as response:
            return json.load(response)

    try:
        request('/settings/pricing-rules')
    except HTTPError as exc:
        assert exc.code in (401, 403), 'Unexpected unauthenticated settings response'
    else:
        raise AssertionError('Pricing settings became publicly accessible')

    expected_zoho = env.get('CART_TITAN_ZOHO_ENABLED', 'false').lower() == 'true'
    assert request('/auth/options')['zoho_enabled'] == expected_zoho, 'Zoho deployment configuration mismatch'
    for token in (None, 'x.a', 'ct1_invalid'):
        try:
            request('/auth/me', token)
        except HTTPError as exc:
            assert exc.code == 401, 'Invalid authentication must return 401'
        else:
            raise AssertionError('Invalid authentication was accepted')
    identity = request('/auth/me', admin_token)
    assert identity['email'], 'Deployment probe session failed'
    assert {'staff.owner', 'staff.manage'}.issubset(identity['permissions']), 'Approved owner access binding missing'
    directory = request('/settings/users?search=admin%40buybetter.ng', admin_token)
    owners = [row for row in directory['items'] if row['email'] == 'admin@buybetter.ng']
    assert len(owners) == 1 and owners[0]['access_owner'] and owners[0]['is_active'], 'Owner directory state mismatch'
    assert request('/settings/users/meta', admin_token)['role_options'], 'Role catalog missing'
    assert 'items' in request(f"/settings/users/{owners[0]['id']}/access-history", admin_token), 'Access history unavailable'
    for path in ('/settings/users', '/settings/users/meta'):
        try:
            request(path)
        except HTTPError as exc:
            assert exc.code == 401, 'Staff directory must require authentication'
        else:
            raise AssertionError('Staff directory became publicly accessible')
    print('PASS staff access: explicit owner, protected directory, role catalog and audit history')
    print('PASS authentication: configuration, protected session, malformed tokens')

    before = request('/settings/pricing-rules', admin_token)['items']
    codes = {'abuja_apo_ap_locker', 'abuja_maitama_ap_locker'}
    target = [r for r in before if r['area_code'] in codes and r['store_code'] in ('uby', 'trr')
              and r['fulfillment_method_code'] == 'locker_pickup' and r['is_active']]
    assert len(target) == 4, 'Expected exactly four active Abuja locker rates'
    assert all(r['approval_status'] == 'approved' and r['availability'] == {
        'can_edit': True, 'can_submit': False, 'can_approve': False} for r in target), 'Pricing save workflow regressed'
    expected = {(r['store_code'], r['area_code']): Decimal(r['customer_charge_amount']) for r in target}
    assert all(amount > 0 for amount in expected.values()), 'Abuja locker unexpectedly free'
    if os.environ.get('EXPECTED_FEZ_CHARGE'):
        assert set(expected.values()) == {Decimal(os.environ['EXPECTED_FEZ_CHARGE'])}, 'FEZ target price mismatch'

    for store in ('uby', 'trr'):
        for city in ('Apo', 'Maitama'):
            # A stable in-hours timestamp makes this about routing and price,
            # independent of when deployment runs.
            payload = {
                'channel': 'woocommerce', 'store_code': store, 'currency': 'NGN',
                'requested_at': '2026-10-13T10:00:00+01:00',
                'cart': {'subtotal_amount': 35500, 'lines': []},
                'customer_context': {'country_code': 'NG', 'state_code': 'FC', 'city_name': city},
                'fulfillment_intent': {'mode': 'locker_pickup'},
            }
            for _ in range(2):
                options = request('/v1/storefront/woo/quotes', secret, payload)['options']
                actual = {r['locker_location_code']: Decimal(str(r['checkout_delivery_charge_amount'])) for r in options}
                assert set(actual) == codes, f'{store}/{city}: locker locations changed'
                assert all(r.get('provider_hint') == 'fez' for r in options), 'Locker provider changed'
                assert actual == {code: expected[store, code] for code in codes}, f'{store}/{city}: cached checkout price differs from settings'
            print(f'PASS {store}/{city}: checkout charges match saved rates {dict((k, str(v)) for k, v in actual.items())}')

    meta = request('/settings/interstate-options/meta', admin_token)
    interstate = interstate_rate_lookup(before, meta)
    provider_options = env.get('CART_TITAN_INTERSTATE_PROVIDER_RATE_CARD_ENABLED', 'true').lower() == 'true'
    destinations = {'FC': 'north_central', 'KW': 'north_central', 'OG': 'south_west', 'ON': 'south_west',
                    'OY': 'south_west', 'AN': 'south_east', 'RI': 'south_south', 'KN': 'north_west', 'BO': 'north_east'}
    for store in ('uby', 'trr'):
        for state, zone in destinations.items():
            payload = {
                'channel': 'woocommerce', 'store_code': store, 'currency': 'NGN',
                'requested_at': '2026-10-13T10:00:00+01:00',
                'cart': {'subtotal_amount': 35500, 'lines': []},
                'customer_context': {'country_code': 'NG', 'state_code': state},
                'fulfillment_intent': {'mode': 'delivery'},
            }
            options = request('/v1/storefront/woo/quotes', secret, payload)['options']
            expected_rows = expected_interstate_options(interstate, meta, store=store, state=state, zone=zone,
                enabled=provider_options, requested_at=payload['requested_at'])
            verify_interstate_options(options, expected_rows, f'{store}/{state}')
        detail = request('/settings/pricing-rules/' + interstate[store, 'abc_default']['id'], admin_token)
        assert isinstance(detail['price_history'], list), 'Price change history is unavailable'
        print(f'PASS {store}: nine interstate destinations match saved charges and rule references; price history available')

    after = request('/settings/pricing-rules', admin_token)['items']
    originals = {r['id']: r for r in before}
    assert all(r == originals[r['id']] for r in after) and len(after) == len(before), 'Reading settings changed saved configuration'
    orders = request('/orders?bucket=needs_printing&limit=1&offset=0', admin_token)
    assert isinstance(orders.get('items'), list), 'Order queue response regressed'
    schema = request('/openapi.json')['components']['schemas']['OrderQueueItem']['properties']
    assert 'latest_provider_name' in schema, 'Logistics partner queue field is missing'
    for path in ('/orders?bucket=needs_printing&limit=25', '/deliveries?bucket=ready&limit=25'):
        items = request(path, admin_token)['items']
        assert all('latest_provider_name' in row for row in items), 'Logistics partner omitted from queue'
        assigned = [row for row in items if row.get('latest_provider_code')][:3]
        for row in assigned:
            detail = request('/orders/' + row['id'], admin_token)
            latest = detail['assignments'][0]
            assert row['latest_provider_code'] == latest['provider_code'], 'Queue partner differs from assignment'
            assert row['latest_provider_name'] == latest['provider_name'], 'Queue partner name differs from assignment'
        print(f'PASS logistics partner visibility: {path}, {len(assigned)} saved assignments checked')
    print('PASS admin access, direct-save capability, persistent settings, quote caches and order queue')


if __name__ == '__main__':
    run()
