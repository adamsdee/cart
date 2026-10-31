"""A completed cancellation has zero current cash and retains original history."""
from copy import deepcopy
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import OrderOperationLine
from app.models.resolutions import PaymentTransactionSnapshot, ResolutionCase, ResolutionExecutionEffect
from app.services.ymir_ingest import (
    YmirOrderIngestValidationError,
    _upsert_payment_snapshot_from_ymir,
    ingest_ymir_normalized_order,
)
from test_completed_resolution_payment_replay import completed
from test_stock_resolutions import stock_order


@pytest.fixture
def cancelled(completed):
    db, order, payment, original_payload = completed
    order.current_status = 'cancelled_complete'
    order.is_actionable = False
    order.order_total_amount = Decimal('100.00')
    order.checkout_delivery_charge_amount = Decimal('0.00')
    line = db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id))
    line.quantity_ordered = 1
    line.unit_price_amount = line.line_total_amount = Decimal('100.00')
    case = db.scalar(select(ResolutionCase).where(ResolutionCase.order_operation_id == order.id))
    case.decision_json = {**case.decision_json, 'outcome': 'cancel_order',
                          'original_total': '100.00', 'final_total': '0.00'}
    effect = db.scalar(select(ResolutionExecutionEffect).where(ResolutionExecutionEffect.resolution_case_id == case.id))
    receipt = deepcopy(effect.response_payload_json)
    receipt['final_total'] = '0.00'
    receipt['native']['odoo']['cash'].update(net_cash='0.00', commercial_total='0.00')
    effect.response_payload_json = receipt
    payload = deepcopy(original_payload)
    payload.update(external_order_id=order.external_order_ref, payment_state='cancelled',
                   source_order_status='cancelled', total='0.00', line_items=[], currency_code=order.currency_code)
    payload['payment_verified_source']['final_total'] = '0.00'
    payload['payment_verified_source']['cash'].update(net_cash='0.00', commercial_total='0.00')
    db.commit()
    return db, order, line, payment, case, effect, payload


def test_fully_refunded_cancellation_replay_retains_original_capture_and_commercial_history(cancelled):
    db, order, line, payment, case, effect, payload = cancelled
    line_id = line.id
    envelope = {'external_id': order.external_order_ref, 'source_system': order.storefront_code, 'payload': payload}
    for _ in range(2):
        identifier, created = ingest_ymir_normalized_order(db, envelope)
        assert identifier == order.id and created is False
    db.refresh(order)
    db.refresh(payment)
    assert order.current_status == 'cancelled_complete' and order.is_actionable is False
    assert order.order_total_amount == Decimal('100.00')
    assert db.get(OrderOperationLine, line_id).line_total_amount == Decimal('100.00')
    assert payment.amount_captured == Decimal('100.00')
    assert payment.verification_source == 'original_provider_verification'
    assert len(list(db.scalars(select(PaymentTransactionSnapshot).where(PaymentTransactionSnapshot.order_operation_id == order.id)))) == 1
    assert len(list(db.scalars(select(ResolutionCase).where(ResolutionCase.order_operation_id == order.id)))) == 1


@pytest.mark.parametrize('change', ['changed_original_history', 'nonzero_approved_final', 'nonzero_cash',
                                  'different_native_total', 'nonterminal_order', 'different_outcome'])
def test_cancelled_replay_requires_exact_completed_cancellation_and_zero_native_cash(cancelled, change):
    db, order, line, payment, case, effect, payload = cancelled
    if change == 'changed_original_history':
        order.order_total_amount = Decimal('99.00')
    elif change == 'nonzero_approved_final':
        case.decision_json = {**case.decision_json, 'final_total': '1.00'}
    elif change == 'nonzero_cash':
        payload['payment_verified_source']['cash']['net_cash'] = '1.00'
    elif change == 'different_native_total':
        effect.response_payload_json = {**effect.response_payload_json, 'final_total': '1.00'}
    elif change == 'nonterminal_order':
        order.current_status = 'ready_to_pack'
    else:
        case.decision_json = {**case.decision_json, 'outcome': 'resolve_items'}
    db.flush()
    with pytest.raises(YmirOrderIngestValidationError):
        _upsert_payment_snapshot_from_ymir(db, operation=order, payload=payload, envelope={},
                                         occurred_at=None, payment_state='cancelled')
    db.refresh(payment)
    assert payment.amount_captured == Decimal('100.00')
