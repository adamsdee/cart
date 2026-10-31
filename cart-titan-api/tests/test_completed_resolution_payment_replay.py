from copy import deepcopy
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models.resolutions import ResolutionCase, ResolutionExecutionEffect, PaymentTransactionSnapshot
from app.services.ymir_ingest import _upsert_payment_snapshot_from_ymir, YmirOrderIngestValidationError
from test_stock_resolutions import stock_order


@pytest.fixture
def completed(stock_order):
    db, order, line, client = stock_order
    order.order_total_amount = Decimal('80.00')
    case = ResolutionCase(order_operation_id=order.id, resolution_type='stock_exception', resolution_stage='pre_handover',
        current_status='closed', request_source='warehouse', request_channel='operator', requires_approval=True,
        decision_json={'decision_hash': 'a' * 64, 'outcome': 'resolve_items'})
    db.add(case); db.flush()
    effect = ResolutionExecutionEffect(resolution_case_id=case.id, effect_type='stock_resolution',
        effect_status='completed', target_system='ymir')
    db.add(effect); db.flush()
    cash = {'native_confirmed': True, 'currency': order.currency_code, 'payment_ids': [901, 902],
        'invoice_ids': [81, 82, 83], 'net_cash': '80.00', 'commercial_total': '80.00', 'residual': '0.00'}
    effect.response_payload_json = {'execution_id': str(effect.id), 'decision_hash': 'a' * 64, 'test_adapter': False,
        'status': 'completed', 'currency': order.currency_code, 'final_total': '80.00',
        'native': {'confirmed': True, 'odoo': {'cash': deepcopy(cash)}}}
    payment = PaymentTransactionSnapshot(order_operation_id=order.id, payment_provider_code='paystack',
        provider_transaction_ref='ORIGINAL', channel_transaction_ref=order.external_order_ref,
        amount_captured=Decimal('100.00'), currency_code=order.currency_code, payment_status='captured',
        verification_status='verified', verification_source='original_provider_verification')
    db.add(payment); db.commit()
    payload = {'payment_state': 'cleared', 'amount_captured': '80.00', 'gateway_code': 'paystack', 'payment_reference': 'ORIGINAL',
        'payment_verified_source': {'source': 'odoo_cart_financial_execution', 'execution_id': str(effect.id),
            'decision_hash': 'a' * 64, 'final_total': '80.00', 'currency': order.currency_code, 'cash': cash}}
    return db, order, payment, payload


def test_corrected_net_cash_cannot_overwrite_or_duplicate_the_original_capture(completed):
    db, order, payment, payload = completed
    assert _upsert_payment_snapshot_from_ymir(db, operation=order, payload=payload, envelope={},
        occurred_at=None, payment_state='cleared') is False
    db.refresh(payment)
    assert payment.amount_captured == Decimal('100.00')
    assert payment.verification_source == 'original_provider_verification'
    assert len(list(db.scalars(select(PaymentTransactionSnapshot).where(PaymentTransactionSnapshot.order_operation_id == order.id)))) == 1


@pytest.mark.parametrize('change', ['unknown_execution', 'another_cash_record', 'changed_total', 'wrong_decision'])
def test_unmatched_correction_claim_cannot_suppress_the_normal_payment_checks(completed, change):
    db, order, payment, payload = completed
    if change == 'unknown_execution': payload['payment_verified_source']['execution_id'] = str(uuid4())
    elif change == 'another_cash_record': payload['payment_verified_source']['cash']['payment_ids'] = [999]
    elif change == 'changed_total': payload['payment_verified_source']['final_total'] = '70.00'
    else: payload['payment_verified_source']['decision_hash'] = 'b' * 64
    with pytest.raises(YmirOrderIngestValidationError):
        _upsert_payment_snapshot_from_ymir(db, operation=order, payload=payload, envelope={}, occurred_at=None, payment_state='cleared')
    db.refresh(payment)
    assert payment.amount_captured == Decimal('100.00')
