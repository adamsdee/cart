from app.models import DeliveryArea
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


def test_legacy_woo_mapping_screen_and_update_use_agreed_store_geography():
    with _build_session() as db:
        order = _seed_foundation(db)
        db.query(DeliveryArea).delete()
        for store in ['uby', 'trr']:
            db.add(DeliveryArea(store_code=store, delivery_area_code='ikoyi', state_code='LA',
                               city_label='Ikoyi', zone_group_code='dual_option'))
        order.current_status = 'ready'
        order.delivery_area_code = 'ikoyi'
        order.coverage_code = 'interstate'
        order.service_level_code = 'same_day'
        db.commit()
        before = (order.current_status, order.payment_state, order.is_actionable,
                  order.order_total_amount, order.checkout_delivery_charge_amount, order.service_level_code)
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        options = client.get(f'/orders/{order.id}/delivery-mapping-options')
        assert options.status_code == 200, options.text
        assert [(v['delivery_area_code'], v['coverage_code']) for v in options.json()['items']] == [('ikoyi', 'lagos_island')]
        update = client.post(f'/orders/{order.id}/delivery-mapping', json={
            'delivery_area_code': 'ikoyi', 'coverage_code': 'lagos_island', 'note': 'Correct legacy Woo geography',
        })
        assert update.status_code == 200, update.text
        db.refresh(order)
        assert order.coverage_code == 'lagos_island'
        assert before == (order.current_status, order.payment_state, order.is_actionable,
                          order.order_total_amount, order.checkout_delivery_charge_amount, order.service_level_code)
        assert order.storefront_code == 'woocommerce'


def test_legacy_woo_fallback_rejects_conflicting_store_geography_and_preserves_owned_store():
    from app.services.delivery_geography import delivery_areas_for_source
    with _build_session() as db:
        order = _seed_foundation(db)
        db.query(DeliveryArea).delete()
        db.add_all([
            DeliveryArea(store_code='uby', delivery_area_code='shared', state_code='LA', city_label='Shared', zone_group_code='lagos_mainland'),
            DeliveryArea(store_code='trr', delivery_area_code='shared', state_code='LA', city_label='Shared', zone_group_code='lagos_island'),
        ])
        db.commit()
        assert delivery_areas_for_source(db, 'woocommerce') == []
        assert delivery_areas_for_source(db, 'unknown_source') == []
        assert delivery_areas_for_source(db, 'uby')[0].zone_group_code == 'lagos_mainland'
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        assert client.get(f'/orders/{order.id}/delivery-mapping-options').json()['items'] == []
        assert client.post(f'/orders/{order.id}/delivery-mapping', json={
            'delivery_area_code': 'shared', 'coverage_code': 'lagos_island',
        }).status_code == 404


def test_retired_legacy_catalogue_is_not_restored_by_fallback():
    from app.services.delivery_geography import delivery_areas_for_source
    with _build_session() as db:
        db.add_all([
            DeliveryArea(store_code='woocommerce', delivery_area_code='ikoyi', state_code='LA',
                         city_label='Ikoyi', zone_group_code='lagos_island', is_active=False),
            DeliveryArea(store_code='uby', delivery_area_code='ikoyi', state_code='LA',
                         city_label='Ikoyi', zone_group_code='dual_option'),
        ])
        db.commit()
        assert delivery_areas_for_source(db, 'woocommerce') == []


def test_legacy_woo_ingest_and_sparse_replay_do_not_reintroduce_interstate():
    from app.services.ymir_ingest import ingest_ymir_normalized_order
    with _build_session() as db:
        # Only the rule-store identity exists, matching the live catalogue.
        db.add(DeliveryArea(store_code='uby', delivery_area_code='ikoyi', state_code='LA',
                           city_label='Ikoyi', zone_group_code='dual_option'))
        db.commit()
        source = {'external_id': 'legacy-woo', 'source_system': 'woocommerce', 'channel_code': 'ECOM', 'payload': {
            'external_order_id': 'legacy-woo', 'store_code': 'uby', 'delivery_area_code': 'ikoyi',
            'state_code': 'LA', 'coverage_code': 'interstate', 'service_level_code': 'same_day',
            'checkout_delivery_charge_amount': '4000', 'total': '14000', 'payment_state': 'cleared',
            'line_items': [{'id': '1', 'sku': 'TEST', 'name': 'Fixture', 'quantity': 1, 'unit_price': '10000'}],
        }}
        oid, created = ingest_ymir_normalized_order(db, source)
        assert created
        from app.models import OrderOperation
        order = db.get(OrderOperation, oid)
        assert order.coverage_code == 'lagos_island'
        order.current_status = 'ready'
        order.coverage_code = 'interstate'
        db.commit()
        source['payload'].pop('delivery_area_code')
        source['payload'].pop('store_code')
        ingest_ymir_normalized_order(db, source)
        db.refresh(order)
        assert order.current_status == 'ready'
        assert order.coverage_code == 'lagos_island'
        assert order.storefront_code == 'woocommerce'
