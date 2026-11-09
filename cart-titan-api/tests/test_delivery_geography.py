import pytest

from app.models import DeliveryArea, FulfillmentRoute, ProviderAssignment
from app.services.delivery_geography import delivery_coverage_code
from app.services.operations import _infer_coverage_code_from_area
from app.services.order_mapping_backfill import backfill_order_delivery_mappings
from app.services.storefront_woo_quotes import ResolvedArea, _coverage_code_for_delivery_area
from app.services.ymir_ingest import _infer_coverage_code, _resolved_ingest_coverage
from test_api_workflow import _build_session, _seed_foundation


@pytest.mark.parametrize('code,state,group,expected', [
    ('ikoyi', 'LA', 'dual_option', 'lagos_island'),
    ('agungi', 'LA', 'dual_option', 'lagos_island'),
    ('yaba', 'LA', 'dual_option', 'lagos_mainland'),
    ('agege', 'LA', 'dual_option', 'lagos_mainland'),
    ('omole', 'LA', 'extreme_only', 'lagos_mainland'),
    ('sangotedo', 'LA', 'extreme_only', 'lagos_island'),
    ('Victoria Island', 'NG-LA', 'dual_option', 'lagos_island'),
    ('lekki', 'LA', 'lagos_island', 'lagos_island'),
    ('yaba', 'LA', 'lagos_mainland', 'lagos_mainland'),
    ('ikoyi', 'LA', 'interstate', 'lagos_island'),
    ('port_harcourt', 'RI', 'interstate', 'interstate'),
    ('unrecognised_other_state', 'FC', 'dual_option', 'interstate'),
    ('london', 'GB', 'international', 'international'),
    ('unverified_neighbourhood', 'LA', 'dual_option', None),
    ('unverified_neighbourhood', None, 'dual_option', None),
    (None, None, None, None),
])
def test_checkout_ingest_manual_mapping_and_backfill_share_geography(code, state, group, expected):
    assert delivery_coverage_code(delivery_area_code=code, state_code=state, zone_group_code=group) == expected
    area = DeliveryArea(store_code='uby', delivery_area_code=code, state_code=state, zone_group_code=group)
    quote_area = ResolvedArea(code, code, state, group, 'explicit_area')
    assert _coverage_code_for_delivery_area(quote_area) == expected
    assert _infer_coverage_code(area) == expected
    assert _infer_coverage_code_from_area(area) == expected


def test_stale_interstate_ingest_metadata_cannot_reintroduce_lagos_error():
    area = DeliveryArea(store_code='uby', delivery_area_code='ikoyi', state_code='LA', zone_group_code='dual_option')
    assert _resolved_ingest_coverage('interstate', area) == 'lagos_island'
    assert _resolved_ingest_coverage(None, area) == 'lagos_island'
    assert _resolved_ingest_coverage('lagos_island', area) == 'lagos_island'
    assert _resolved_ingest_coverage('interstate', area, 'RI') == 'interstate'
    assert _resolved_ingest_coverage(None, area, 'RI') == 'interstate'
    other = DeliveryArea(store_code='uby', delivery_area_code='port_harcourt', state_code='RI', zone_group_code='interstate')
    assert _resolved_ingest_coverage('interstate', other) == 'interstate'


@pytest.mark.parametrize('status,repair_expected', [
    ('needs_printing', True), ('ready_to_pack', True), ('picked', True), ('ready', True),
    ('in_progress', False), ('delivered', False), ('cancelled', False),
])
def test_targeted_backfill_preserves_charges_service_assignment_and_history(status, repair_expected):
    with _build_session() as db:
        order = _seed_foundation(db)
        db.query(DeliveryArea).delete()  # Live legacy Woo orders use the uby/trr area catalogue.
        route = db.get(FulfillmentRoute, order.route_code)
        route.provider_fulfillment_method_code = 'provider_delivery'
        db.add(DeliveryArea(store_code='uby', delivery_area_code='ikoyi', state_code='LA',
                            city_label='Ikoyi', zone_group_code='dual_option'))
        order.external_order_ref = '549388'
        order.current_status = status
        order.delivery_area_code = 'ikoyi'
        order.coverage_code = 'interstate'
        order.state_code = order.delivery_state = 'LA'
        order.service_level_code = 'same_day'
        db.flush()
        assignment = ProviderAssignment(order_operation_id=order.id, provider_code='fez',
                                        provider_mode='sheet_update', assignment_status='assigned', assigned_by='test')
        db.add(assignment)
        db.commit()
        original = (order.order_total_amount, order.checkout_delivery_charge_amount, order.placed_at,
                    order.latest_operational_event_at, assignment.id)
        preview = backfill_order_delivery_mappings(db, repair_lagos=True)
        assert preview.repaired_lagos == int(repair_expected)
        db.refresh(order)
        assert order.coverage_code == 'interstate'
        applied = backfill_order_delivery_mappings(db, repair_lagos=True, apply=True)
        assert applied.repaired_lagos == int(repair_expected)
        db.refresh(order)
        assert order.coverage_code == ('lagos_island' if repair_expected else 'interstate')
        assert order.current_status == status
        assert order.service_level_code == 'same_day'
        assert (order.order_total_amount, order.checkout_delivery_charge_amount, order.placed_at,
                order.latest_operational_event_at, assignment.id) == original
        assert backfill_order_delivery_mappings(db, repair_lagos=True, apply=True).updated == 0


@pytest.mark.parametrize('case', ['real_interstate', 'unknown_area', 'wrong_shipping_state', 'pickup', 'missing_mapping'])
def test_backfill_leaves_unverified_and_other_delivery_flows_untouched(case):
    with _build_session() as db:
        order = _seed_foundation(db)
        route = db.get(FulfillmentRoute, order.route_code)
        route.provider_fulfillment_method_code = 'store_pickup' if case == 'pickup' else 'provider_delivery'
        code = 'unknown_area' if case == 'unknown_area' else 'ikoyi'
        state = 'RI' if case == 'real_interstate' else 'LA'
        db.add(DeliveryArea(store_code='uby', delivery_area_code=code, state_code=state,
                            city_label=code, zone_group_code='dual_option'))
        order.current_status = 'needs_printing' if case == 'missing_mapping' else 'ready'
        order.delivery_area_code = code
        order.coverage_code = None if case == 'missing_mapping' else 'interstate'
        order.state_code = state
        order.delivery_state = 'RI' if case == 'wrong_shipping_state' else state
        db.commit()
        result = backfill_order_delivery_mappings(db, repair_lagos=True, apply=True)
        db.refresh(order)
        assert result.updated == 0
        assert order.coverage_code == (None if case == 'missing_mapping' else 'interstate')
