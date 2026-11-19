from __future__ import annotations

import json
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session
from app.services.delivery_geography import delivery_areas_for_source, delivery_coverage_code
from app.services.order_financials import PHYSICAL_OUTCOMES, ensure_review_case, observe_source_refund

from app.domain.workflow import TERMINAL_ORDER_STATUSES
from app.models.operations import DeliveryArea, FulfillmentEvent, FulfillmentRoute, OrderOperation, OrderOperationLine, Provider, ProviderAssignment
from app.models.resolutions import PaymentTransactionSnapshot, ResolutionCase, ResolutionExecutionEffect
from app.repositories.operations import get_order_operation_by_source
from app.services.zero_value_approval import approval_snapshot, has_approved_exception, normalize_charges
from app.services.service_levels import canonical_service_level_code
from app.services.source_reconciliation import fetch_source_reconciliation_envelope

logger = logging.getLogger(__name__)


class YmirOrderIngestValidationError(ValueError):
    pass


@dataclass(frozen=True)
class YmirSourceReconciliationRetryResult:
    status: str
    source_ref: str | None
    message: str | None
    block_reasons: list[str]


def ingest_ymir_normalized_order(db: Session, envelope: dict, *, commit: bool = True, update_existing: bool = True) -> tuple[UUID, bool]:
    payload = envelope.get("payload") or {}
    external_order_id = str(payload.get("external_order_id") or envelope["external_id"])
    storefront_code = str(envelope.get("source_system") or "ymir")
    existing = db.scalar(select(OrderOperation).where(
        OrderOperation.storefront_code == storefront_code, OrderOperation.external_order_ref == external_order_id,
    ).with_for_update().execution_options(populate_existing=True))
    if existing is not None:
        if not update_existing:
            return existing.id, False
        _update_existing_operation_from_ymir(db, operation=existing, payload=payload, envelope=envelope, commit=commit)
        return existing.id, False

    proof = payload.get('payment_verified_source')
    if isinstance(proof, dict) and proof.get('source') == 'odoo_cart_financial_execution':
        raise YmirOrderIngestValidationError('A native financial correction must match its existing Cart order and completed case')

    try:
        placed_at = _parse_datetime(payload.get("placed_at"))
    except (ValueError, TypeError) as exc:
        raise YmirOrderIngestValidationError("placed_at must be a valid ISO purchase timestamp") from exc

    # Keep explicitly flagged new orders visible in the existing review queue.
    # Updates to an existing order are always validated before any mutation.
    checkout_mode = None if payload.get("fulfillment_mapping_issue") else _validate_checkout_fulfillment(payload)
    route_code = _text_or_none(payload.get("route_code")) or "standard_delivery"
    route_name = _text_or_none(payload.get("route_name"))
    fulfillment_method_code = _text_or_none(payload.get("fulfillment_method_code"))
    pickup_location_code = _text_or_none(payload.get("pickup_location_code") or payload.get("locker_location_code"))
    pickup_location_label = _text_or_none(payload.get("pickup_location_label") or payload.get("locker_location_label"))
    if checkout_mode == "delivery":
        pickup_location_code = pickup_location_label = None
    _ensure_route(
        db,
        route_code=route_code,
        route_name=route_name,
        fulfillment_method_code=fulfillment_method_code,
        pickup_location_code=pickup_location_code,
    )
    customer = payload.get("customer") or {}
    raw_line_items = _normalize_line_items(payload.get("line_items"))
    line_items = _positive_quantity_line_items(raw_line_items)
    store_code = _text_or_none(payload.get("store_code")) or _text_or_none(envelope.get("store_code")) or storefront_code
    checkout_delivery_charge = _decimal_or_none(payload.get("checkout_delivery_charge_amount"))
    service_level_code = canonical_service_level_code(payload.get("service_level_code"))
    delivery_area_code = _text_or_none(payload.get("delivery_area_code"))
    state_code = _text_or_none(payload.get("state_code"))
    delivery_address = _resolve_delivery_address_snapshot(payload)
    explicit_coverage_code = _text_or_none(payload.get("coverage_code"))
    same_day_policy_version_used = _uuid_or_none(payload.get("same_day_policy_version_used"))
    line_total = sum((_decimal_or_zero(row.get("unit_price")) * _decimal_or_zero(row.get("quantity"))) for row in line_items)
    explicit_order_total = _decimal_or_none(payload.get("total"))
    order_total = explicit_order_total if explicit_order_total is not None else line_total + (checkout_delivery_charge or Decimal("0"))
    reconciliation_block_reasons = _commercial_reconciliation_block_reasons(
        raw_line_items=raw_line_items,
        line_items=line_items,
        line_total=line_total,
        order_total=order_total,
    )
    reconciliation_block_reasons += _fulfillment_mapping_reasons(payload)
    source_terminal_status = _source_terminal_order_status(payload=payload, envelope=envelope)
    current_status = source_terminal_status or ("needs_reconciliation" if reconciliation_block_reasons else "needs_printing")
    occurred_at = _parse_datetime(payload.get("occurred_at") or envelope.get("occurred_at"))
    payment_state = _normalize_payment_state(payload.get("payment_state")) or ("pending" if order_total > 0 and line_total <= 0 else "cleared")
    area = _resolve_delivery_area(db, store_code=store_code, delivery_area_code=delivery_area_code)
    if state_code is None and area is not None:
        state_code = area.state_code
    coverage_code = _resolved_ingest_coverage(explicit_coverage_code, area, state_code)

    operation = OrderOperation(
        external_order_ref=external_order_id,
        storefront_code=storefront_code,
        channel_code=str(envelope["channel_code"]),
        route_code=route_code,
        service_level_code=service_level_code,
        coverage_code=coverage_code,
        delivery_area_code=delivery_area_code,
        state_code=state_code,
        pickup_location_code=pickup_location_code,
        pickup_location_label=pickup_location_label,
        same_day_policy_version_used=same_day_policy_version_used,
        current_status=current_status,
        payment_state=payment_state,
        is_actionable=False
        if source_terminal_status or reconciliation_block_reasons or _shopify_packing_hold(payload, envelope)
        else _derive_is_actionable(payload.get("is_actionable"), payment_state=payment_state),
        customer_ref=customer.get("email") or customer.get("phone"),
        customer_email=_text_or_none(customer.get("email")),
        customer_phone=_text_or_none(customer.get("phone")),
        customer_name_snapshot=customer.get("name") or "Customer",
        delivery_address_line_1=delivery_address.get("address_1"),
        delivery_address_line_2=delivery_address.get("address_2"),
        delivery_city=delivery_address.get("city"),
        delivery_state=delivery_address.get("state"),
        delivery_postcode=delivery_address.get("postcode"),
        delivery_country=delivery_address.get("country"),
        currency_code=str(payload.get("currency_code") or "NGN"),
        order_total_amount=order_total,
        checkout_delivery_charge_amount=checkout_delivery_charge,
        reconciliation_block_reasons=reconciliation_block_reasons,
        source_charge_breakdown=normalize_charges(payload.get("commercial_charges")),
        odoo_sale_order_ref=_text_or_none(payload.get("odoo_sale_order_ref")),
        odoo_delivery_ref=_text_or_none(payload.get("odoo_delivery_ref")),
        placed_at=placed_at or occurred_at,
        payment_cleared_at=occurred_at if payment_state == "cleared" else None,
        active_attempt_key=f"{storefront_code}:{external_order_id}:1",
    )
    db.add(operation)
    db.flush()
    observe_source_refund(db, operation, payload, envelope, occurred_at)
    if source_terminal_status:
        _record_source_terminal_event(
            db,
            operation=operation,
            from_status=None,
            to_status=source_terminal_status,
            source_status=str(payload.get("source_order_status") or payload.get("order_status") or "").strip().lower(),
            occurred_at=_source_status_modified_at(payload) or occurred_at,
        )
    _upsert_payment_snapshot_from_ymir(
        db,
        operation=operation,
        payload=payload,
        envelope=envelope,
        occurred_at=occurred_at,
        payment_state=payment_state,
    )
    anomaly_note = _free_delivery_anomaly_note(payload, checkout_delivery_charge)
    if anomaly_note is not None:
        db.add(
            FulfillmentEvent(
                order_operation_id=operation.id,
                event_type="free_delivery_quote_anomaly",
                actor_type="system",
                actor_ref="ymir_ingest",
                note=anomaly_note,
                occurred_at=occurred_at or datetime.now(UTC),
            )
        )
    if reconciliation_block_reasons:
        db.add(
            FulfillmentEvent(
                order_operation_id=operation.id,
                event_type="source_reconciliation_required",
                actor_type="system",
                actor_ref="ymir_ingest",
                note=_source_reconciliation_reason_note(reconciliation_block_reasons),
                occurred_at=occurred_at or datetime.now(UTC),
            )
        )
    _replace_operation_lines(db, operation=operation, line_items=line_items)
    _upsert_checkout_provider_assignment_from_ymir(
        db,
        operation=operation,
        payload=payload,
        occurred_at=occurred_at,
    )
    if reconciliation_block_reasons and not _fulfillment_mapping_reasons(payload):
        _attempt_auto_source_reconciliation(db, operation=operation, occurred_at=occurred_at)
    _maybe_auto_submit_fez_from_woo_completed(db, operation=operation, payload=payload, envelope=envelope)
    if commit:
        db.commit()
    return operation.id, True


def _update_existing_operation_from_ymir(
    db: Session,
    *,
    operation: OrderOperation,
    payload: dict,
    envelope: dict,
    allow_auto_reconcile: bool = True,
    commit: bool = True,
) -> None:
    db.refresh(operation, with_for_update=True)
    approved_case = db.scalar(select(ResolutionCase.id).where(
        ResolutionCase.order_operation_id == operation.id,
        ResolutionCase.current_status.notin_(("closed", "rejected")),
        ResolutionCase.decision_json["decision_hash"].as_string().is_not(None)).limit(1))
    if approved_case:
        # Native financial steps can emit intermediate source snapshots. Only
        # the exact execution acknowledgement may replace the approved goods.
        # Source events remain retained by Ymir; recovery uses this same case.
        if commit:
            db.commit()
        return
    _completed_resolution_payment(db, operation, payload)
    checkout_mode = _validate_checkout_fulfillment(payload)
    updated = False
    mapping_reasons = _fulfillment_mapping_reasons(payload, operation=operation)
    previous_approval = operation.approved_zero_value_exception
    approved_facts = operation.zero_value_exception_snapshot
    occurred_at = _parse_datetime(payload.get("occurred_at") or envelope.get("occurred_at"))
    raw_line_items = _normalize_line_items(payload.get("line_items"))
    line_items = _positive_quantity_line_items(raw_line_items)

    odoo_sale_order_ref = _text_or_none(payload.get("odoo_sale_order_ref"))
    odoo_delivery_ref = _text_or_none(payload.get("odoo_delivery_ref"))
    if odoo_sale_order_ref and operation.odoo_sale_order_ref != odoo_sale_order_ref:
        operation.odoo_sale_order_ref = odoo_sale_order_ref
        updated = True
    if odoo_delivery_ref and operation.odoo_delivery_ref != odoo_delivery_ref:
        operation.odoo_delivery_ref = odoo_delivery_ref
        updated = True

    payment_state = _normalize_payment_state(payload.get("payment_state"))
    existing_has_valid_snapshot = _operation_has_valid_commercial_snapshot(db, operation)
    incoming_line_total = sum((_decimal_or_zero(row.get("unit_price")) * _decimal_or_zero(row.get("quantity"))) for row in line_items)
    incoming_order_total = _decimal_or_none(payload.get("total"))
    incoming_checkout_delivery_charge = _decimal_or_none(payload.get("checkout_delivery_charge_amount"))
    incoming_reasons = _commercial_reconciliation_block_reasons(
        raw_line_items=raw_line_items,
        line_items=line_items,
        line_total=incoming_line_total,
        order_total=(
            incoming_order_total
            if incoming_order_total is not None
            else incoming_line_total + (incoming_checkout_delivery_charge or operation.checkout_delivery_charge_amount or Decimal("0"))
        ),
    )
    if incoming_reasons and not existing_has_valid_snapshot and not line_items and not (previous_approval and "line_items" not in payload):
        _hold_for_source_reconciliation(
            db,
            operation=operation,
            reasons=incoming_reasons,
            occurred_at=occurred_at,
        )
        updated = True
    if payment_state is not None and operation.payment_state != payment_state:
        operation.payment_state = payment_state
        updated = True
    if payment_state == "cleared":
        if not operation.reconciliation_block_reasons and not operation.is_actionable:
            operation.is_actionable = True
            updated = True
        if operation.payment_cleared_at is None:
            operation.payment_cleared_at = occurred_at or datetime.now(UTC)
            updated = True
    elif payment_state is not None:
        is_actionable = _bool_or_none(payload.get("is_actionable"))
        next_actionable = bool(is_actionable) if is_actionable is not None else False
        if operation.is_actionable != next_actionable:
            operation.is_actionable = next_actionable
            updated = True
    if payment_state is not None:
        updated = (
            _upsert_payment_snapshot_from_ymir(
                db,
                operation=operation,
                payload=payload,
                envelope=envelope,
                occurred_at=occurred_at,
                payment_state=payment_state,
            )
            or updated
        )

    updated = (
        _upsert_checkout_provider_assignment_from_ymir(
            db,
            operation=operation,
            payload=payload,
            occurred_at=occurred_at,
        )
        or updated
    )

    route_code = _text_or_none(payload.get("route_code"))
    route_name = _text_or_none(payload.get("route_name"))
    fulfillment_method_code = _text_or_none(payload.get("fulfillment_method_code"))
    pickup_location_code = _text_or_none(payload.get("pickup_location_code") or payload.get("locker_location_code"))
    pickup_location_label = _text_or_none(payload.get("pickup_location_label") or payload.get("locker_location_label"))
    preserve_operational_choice = bool(operation.fulfillment_override)
    clear_pickup = checkout_mode == "delivery" and not mapping_reasons and not preserve_operational_choice
    if clear_pickup:
        pickup_location_code = pickup_location_label = None
    if route_code and not mapping_reasons and not preserve_operational_choice:
        _ensure_route(
            db,
            route_code=route_code,
            route_name=route_name,
            fulfillment_method_code=fulfillment_method_code,
            pickup_location_code=pickup_location_code,
        )
        if operation.route_code != route_code:
            operation.route_code = route_code
            updated = True
    if not preserve_operational_choice and not mapping_reasons and (pickup_location_code or clear_pickup) and operation.pickup_location_code != pickup_location_code:
        operation.pickup_location_code = pickup_location_code
        updated = True
    if not preserve_operational_choice and not mapping_reasons and (pickup_location_label or clear_pickup) and operation.pickup_location_label != pickup_location_label:
        operation.pickup_location_label = pickup_location_label
        updated = True

    service_level_code = canonical_service_level_code(payload.get("service_level_code"))
    if not preserve_operational_choice and service_level_code and operation.service_level_code != service_level_code:
        operation.service_level_code = service_level_code
        updated = True
    delivery_area_code = _text_or_none(payload.get("delivery_area_code"))
    if delivery_area_code and operation.delivery_area_code != delivery_area_code:
        operation.delivery_area_code = delivery_area_code
        updated = True
    state_code = _text_or_none(payload.get("state_code"))
    area = _resolve_delivery_area(db, store_code=_text_or_none(payload.get("store_code")) or operation.storefront_code,
                                  delivery_area_code=delivery_area_code or operation.delivery_area_code)
    resolved_state_code = state_code or (
        area.state_code if delivery_area_code and area is not None else
        operation.state_code or (area.state_code if area is not None else None)
    )
    if resolved_state_code and operation.state_code != resolved_state_code:
        operation.state_code = resolved_state_code
        updated = True
    coverage_code = _resolved_ingest_coverage(_text_or_none(payload.get("coverage_code")), area, resolved_state_code)
    if coverage_code and operation.coverage_code != coverage_code:
        operation.coverage_code = coverage_code
        updated = True

    customer = payload.get("customer") if isinstance(payload.get("customer"), Mapping) else {}
    customer_ref = customer.get("email") or customer.get("phone")
    customer_name = customer.get("name")
    if customer_ref and operation.customer_ref != customer_ref:
        operation.customer_ref = str(customer_ref)
        updated = True
    customer_email = _text_or_none(customer.get("email"))
    if customer_email and operation.customer_email != customer_email:
        operation.customer_email = customer_email
        updated = True
    customer_phone = _text_or_none(customer.get("phone"))
    if customer_phone and operation.customer_phone != customer_phone:
        operation.customer_phone = customer_phone
        updated = True
    if customer_name and operation.customer_name_snapshot != customer_name:
        operation.customer_name_snapshot = str(customer_name)
        updated = True

    delivery_address = _resolve_delivery_address_snapshot(payload)
    for field_name, value in {
        "delivery_address_line_1": delivery_address.get("address_1"),
        "delivery_address_line_2": delivery_address.get("address_2"),
        "delivery_city": delivery_address.get("city"),
        "delivery_state": delivery_address.get("state"),
        "delivery_postcode": delivery_address.get("postcode"),
        "delivery_country": delivery_address.get("country"),
    }.items():
        explicit_optional_clear = (
            (field_name == "delivery_address_line_2" and "address_2" in delivery_address)
            or (field_name == "delivery_postcode" and "postcode" in delivery_address)
        )
        if (value or explicit_optional_clear) and getattr(operation, field_name) != value:
            setattr(operation, field_name, value)
            updated = True

    currency_code = _text_or_none(payload.get("currency_code"))
    if currency_code and operation.currency_code != currency_code:
        operation.currency_code = currency_code
        updated = True

    if occurred_at is not None and _is_after_latest_operational_event(operation, occurred_at):
        operation.latest_operational_event_at = occurred_at
        updated = True

    executed_decision = db.scalar(select(ResolutionCase.id).where(
        ResolutionCase.order_operation_id == operation.id,
        ResolutionCase.current_status == "closed",
        ResolutionCase.decision_json["decision_hash"].as_string().is_not(None)).limit(1))
    if executed_decision:
        # A source snapshot cannot replace the customer-approved contents or
        # their price after execution. Execution already confirmed source lines.
        line_items = []
        incoming_order_total = None
    if previous_approval and not line_items and incoming_order_total is not None:
        operation.order_total_amount = incoming_order_total
        updated = True

    if "commercial_charges" in payload:
        operation.source_charge_breakdown = normalize_charges(payload["commercial_charges"])
        updated = True

    if line_items:
        line_total = _replace_operation_lines(db, operation=operation, line_items=line_items)
        operation.order_total_amount = (
            incoming_order_total
            if incoming_order_total is not None
            else line_total + (incoming_checkout_delivery_charge or operation.checkout_delivery_charge_amount or Decimal("0"))
        )
        if incoming_checkout_delivery_charge is not None:
            operation.checkout_delivery_charge_amount = incoming_checkout_delivery_charge
        next_reasons = _commercial_reconciliation_block_reasons(
            raw_line_items=raw_line_items,
            line_items=line_items,
            line_total=line_total,
            order_total=operation.order_total_amount,
        )
        if previous_approval:
            db.flush()
            current_lines = db.query(OrderOperationLine).filter_by(order_operation_id=operation.id).all()
            unchanged = approved_facts is not None and approved_facts == approval_snapshot(operation, current_lines)
            # Legacy approvals had no evidence snapshot; preserve only their original all-zero scope.
            legacy_zero = approved_facts is None and operation.order_total_amount == 0 and not mapping_reasons
            if (unchanged or legacy_zero) and has_approved_exception(operation):
                next_reasons = [reason for reason in next_reasons if reason not in {"missing_positive_line_total", "zero_order_total"}]
            else:
                operation.approved_zero_value_exception = False
                next_reasons.append("free_goods_approval_requires_review")
                db.add(FulfillmentEvent(order_operation_id=operation.id, event_type="zero_value_exception_invalidated", actor_type="system", actor_ref="ymir_ingest", note="Order facts or required payment changed after free-goods approval."))
        next_reasons += mapping_reasons
        operation.reconciliation_block_reasons = next_reasons
        if next_reasons:
            _hold_for_source_reconciliation(
                db,
                operation=operation,
                reasons=next_reasons,
                occurred_at=occurred_at,
            )
        else:
            if operation.current_status == "needs_reconciliation":
                operation.current_status = "needs_printing"
                db.add(
                    FulfillmentEvent(
                        order_operation_id=operation.id,
                        event_type="source_reconciliation_resolved",
                        actor_type="system",
                        actor_ref="ymir_ingest",
                        note="Commercial snapshot is now valid.",
                        occurred_at=occurred_at or datetime.now(UTC),
                    )
                )
            operation.is_actionable = (
                (operation.payment_state == "cleared" or has_approved_exception(operation)) and operation.current_status not in TERMINAL_ORDER_STATUSES
            )
        updated = True

    updated = (
        _apply_woo_processing_revival_status(
            db,
            operation=operation,
            payload=payload,
            envelope=envelope,
            occurred_at=occurred_at,
        )
        or updated
    )
    if previous_approval and operation.approved_zero_value_exception and not line_items:
        current_lines = db.query(OrderOperationLine).filter_by(order_operation_id=operation.id).all()
        changed = (approved_facts is not None and approved_facts != approval_snapshot(operation, current_lines)) or ("line_items" in payload)
        if changed or not has_approved_exception(operation):
            operation.approved_zero_value_exception = False
            db.add(FulfillmentEvent(order_operation_id=operation.id, event_type="zero_value_exception_invalidated", actor_type="system", actor_ref="ymir_ingest", note="Order facts or required payment changed after free-goods approval."))
    if previous_approval and not operation.approved_zero_value_exception:
        operation.approved_zero_value_exception = False
        reasons = list(dict.fromkeys([*(operation.reconciliation_block_reasons or []), "free_goods_approval_requires_review"]))
        _hold_for_source_reconciliation(db, operation=operation, reasons=reasons, occurred_at=occurred_at)
        updated = True
    if mapping_reasons:
        reasons = list(dict.fromkeys([*(operation.reconciliation_block_reasons or []), *mapping_reasons]))
        _hold_for_source_reconciliation(db, operation=operation, reasons=reasons, occurred_at=occurred_at)
        updated = True
    updated = _apply_source_terminal_status(db, operation=operation, payload=payload, envelope=envelope, occurred_at=occurred_at) or updated
    updated = observe_source_refund(db, operation, payload, envelope, occurred_at) or updated
    # Verified payment does not release a source fulfillment or integration hold.
    if _shopify_packing_hold(payload, envelope) and operation.is_actionable:
        operation.is_actionable = False
        updated = True
    _maybe_auto_submit_fez_from_woo_completed(db, operation=operation, payload=payload, envelope=envelope)
    if commit:
        db.commit()
    if allow_auto_reconcile and not mapping_reasons and operation.current_status == "needs_reconciliation":
        _attempt_auto_source_reconciliation(db, operation=operation, occurred_at=occurred_at)


def _validate_checkout_fulfillment(payload: dict) -> str | None:
    """Reject contradictory choices before a replay can mutate an existing order."""
    snapshot = payload.get("quote_snapshot")
    option = snapshot.get("option") if isinstance(snapshot, dict) else None
    modes = {_text_or_none(payload.get("fulfillment_mode"))}
    if isinstance(option, dict):
        modes.add(_text_or_none(option.get("mode")))
    modes.discard(None)
    if not modes:
        return None  # Older partial envelopes remain compatible.
    method_mode = {
        "provider_delivery": "delivery",
        "store_pickup": "store_pickup",
        "locker_pickup": "locker_pickup",
    }.get(payload.get("fulfillment_method_code"))
    route_mode = {
        "standard_delivery": "delivery",
        "lekki_pickup": "store_pickup",
        "surulere_pickup": "store_pickup",
        "lekki_locker_pickup": "locker_pickup",
        "abuja_fez_locker_pickup": "locker_pickup",
    }.get(payload.get("route_code"))
    modes.update(mode for mode in (method_mode, route_mode) if mode)
    if len(modes) != 1:
        raise YmirOrderIngestValidationError("fulfillment choices conflict with the saved checkout selection")
    return modes.pop()


def _fulfillment_mapping_reasons(payload: dict, *, operation: OrderOperation | None = None) -> list[str]:
    if payload.get("fulfillment_mapping_issue"):
        return ["fulfillment_mapping_requires_review"]
    route = _text_or_none(payload.get("route_code"))
    location = _text_or_none(payload.get("locker_location_code") or payload.get("pickup_location_code"))
    if route == "abuja_fez_locker_pickup" and location not in {"abuja_apo_ap_locker", "abuja_maitama_ap_locker"}:
        return ["fulfillment_mapping_requires_review"]
    # A later incomplete relay must not replace an already selected FEZ location.
    if operation is not None and operation.route_code == "abuja_fez_locker_pickup":
        if (route and route != operation.route_code) or (location and location != operation.pickup_location_code):
            return ["fulfillment_mapping_requires_review"]
    return []


def _maybe_auto_submit_fez_from_woo_completed(db: Session, *, operation: OrderOperation, payload: dict, envelope: dict) -> None:
    if not _is_woo_completed_ingest(payload=payload, envelope=envelope):
        return
    db.flush()
    from app.services.fez_locker import auto_submit_fez_locker_order

    auto_submit_fez_locker_order(db, operation=operation, actor_ref="woocommerce_order_completed", commit=False)


def _is_after_latest_operational_event(operation: OrderOperation, occurred_at: datetime) -> bool:
    current = operation.latest_operational_event_at
    if current is None:
        return True
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=UTC)
    return current < occurred_at


def _is_woo_completed_ingest(*, payload: dict, envelope: dict) -> bool:
    source_system = str(envelope.get("source_system") or "").strip().lower()
    if source_system != "woocommerce":
        return False
    source_status = str(payload.get("source_order_status") or payload.get("order_status") or "").strip().lower()
    source_context = str(payload.get("source_ingest_context") or "").strip().lower()
    return source_status == "completed" or source_context == "order_ingest_completed"


def _source_terminal_order_status(*, payload: dict, envelope: dict) -> str | None:
    if str(envelope.get("source_system") or "").strip().lower() != "woocommerce":
        return None
    source_status = str(payload.get("source_order_status") or payload.get("order_status") or "").strip().lower()
    if source_status in {"cancelled", "failed"}:
        return "cancelled_complete"
    return None


def _apply_woo_processing_revival_status(
    db: Session,
    *,
    operation: OrderOperation,
    payload: dict,
    envelope: dict,
    occurred_at: datetime | None,
) -> bool:
    if str(envelope.get("source_system") or "").strip().lower() != "woocommerce":
        return False
    source_status = str(payload.get("source_order_status") or payload.get("order_status") or "").strip().lower()
    if source_status != "processing":
        return False
    if operation.current_status not in TERMINAL_ORDER_STATUSES or operation.current_status in {"returned_complete", "closed", "refunded_complete"}:
        return False
    if operation.refund_source_snapshot:
        return False  # A refund observation cannot be undone by a processing replay.
    if db.scalar(select(ResolutionCase.id).where(ResolutionCase.order_operation_id==operation.id,
        ResolutionCase.current_status=="closed",ResolutionCase.decision_json["decision_hash"].as_string().is_not(None)).limit(1)):
        return False  # A source replay cannot undo an executed customer decision.

    previous_status = operation.current_status
    has_case=db.scalar(select(ResolutionCase.id).where(ResolutionCase.order_operation_id==operation.id,
        ResolutionCase.current_status.notin_(("closed","rejected"))).limit(1))
    operation.current_status = "needs_resolution" if has_case else "needs_printing"
    operation.is_actionable = operation.payment_state == "cleared"
    db.add(
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="source_terminal_status_reopened",
            actor_type="system",
            actor_ref="ymir_ingest",
            from_status=previous_status,
            to_status=operation.current_status,
            note=(
                "Woo returned this terminal order to processing; Cart Titan retained its open resolution case."
                if has_case else "Woo returned this terminal order to processing; Cart Titan reopened it to needs printing "
                "so operations can process it from the start of the floor workflow."
            ),
            occurred_at=_source_status_modified_at(payload) or occurred_at or datetime.now(UTC),
        )
    )
    return True


def _apply_source_terminal_status(
    db: Session,
    *,
    operation: OrderOperation,
    payload: dict,
    envelope: dict,
    occurred_at: datetime | None,
) -> bool:
    target_status = _source_terminal_order_status(payload=payload, envelope=envelope)
    if target_status is None:
        return False
    executed = db.scalar(select(ResolutionCase).where(
        ResolutionCase.order_operation_id == operation.id, ResolutionCase.current_status == "closed",
        ResolutionCase.decision_json["decision_hash"].as_string().is_not(None))
        .order_by(ResolutionCase.updated_at.desc()).limit(1))
    if executed and operation.current_status != target_status:
        source_time = _source_status_modified_at(payload) or occurred_at
        if source_time and source_time.replace(tzinfo=source_time.tzinfo or UTC) <= executed.updated_at.replace(tzinfo=executed.updated_at.tzinfo or UTC):
            return False
        ensure_review_case(db, operation, reason="source_changed_after_resolution",
            note="The source now reports cancellation after an executed customer decision. Review the new request; the agreed decision has been retained.")
        previous = operation.current_status
        if previous not in PHYSICAL_OUTCOMES:
            operation.current_status = "needs_resolution"
        operation.is_actionable = False
        if previous != operation.current_status:
            db.add(FulfillmentEvent(order_operation_id=operation.id, event_type="source_change_requires_review",
                from_status=previous, to_status=operation.current_status, actor_type="system", actor_ref="ymir_ingest",
                note="Source cancellation requires review after an executed resolution."))
        return True
    if operation.current_status == target_status and not operation.is_actionable:
        return False

    previous_status = operation.current_status
    operation.current_status = target_status
    operation.is_actionable = False
    _record_source_terminal_event(
        db,
        operation=operation,
        from_status=previous_status,
        to_status=target_status,
        source_status=str(payload.get("source_order_status") or payload.get("order_status") or "").strip().lower(),
        occurred_at=_source_status_modified_at(payload) or occurred_at,
    )
    return True


def _record_source_terminal_event(
    db: Session,
    *,
    operation: OrderOperation,
    from_status: str | None,
    to_status: str,
    source_status: str,
    occurred_at: datetime | None,
) -> None:
    progress_note = ""
    if from_status in {"ready_to_pack", "picked", "ready", "in_progress"}:
        progress_note = f" Previous Cart Titan status was {from_status}, so operations should review any stock or handover work already done."
    db.add(
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="source_terminal_status_applied",
            actor_type="system",
            actor_ref="ymir_ingest",
            from_status=from_status,
            to_status=to_status,
            note=f"Woo source status is {source_status}; Cart Titan marked the order as {to_status}.{progress_note}",
            occurred_at=occurred_at or datetime.now(UTC),
        )
    )


def _source_status_modified_at(payload: dict) -> datetime | None:
    return _parse_datetime_or_none(payload.get("source_modified_at"))


def retry_ymir_source_reconciliation(
    db: Session,
    *,
    operation: OrderOperation,
    actor_type: str,
    actor_ref: str,
    occurred_at: datetime | None = None,
) -> YmirSourceReconciliationRetryResult:
    if operation.current_status != "needs_reconciliation":
        return YmirSourceReconciliationRetryResult(
            status="not_held",
            source_ref=None,
            message="Order is not held for source reconciliation.",
            block_reasons=list(operation.reconciliation_block_reasons or []),
        )

    event_at = occurred_at or datetime.now(UTC)
    db.add(
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="source_reconciliation_attempted",
            actor_type=actor_type,
            actor_ref=actor_ref,
            note="Attempting to refresh commercial snapshot from source Woo order.",
            occurred_at=event_at,
        )
    )
    result = fetch_source_reconciliation_envelope(operation)
    if not result.available:
        db.add(
            FulfillmentEvent(
                order_operation_id=operation.id,
                event_type="source_reconciliation_failed",
                actor_type=actor_type,
                actor_ref=actor_ref,
                note=result.reason or result.status,
                occurred_at=event_at,
            )
        )
        db.commit()
        return YmirSourceReconciliationRetryResult(
            status=result.status,
            source_ref=result.source_ref,
            message=result.reason,
            block_reasons=list(operation.reconciliation_block_reasons or []),
        )

    envelope = dict(result.envelope or {})
    payload = envelope.get("payload") if isinstance(envelope.get("payload"), dict) else {}
    _update_existing_operation_from_ymir(
        db,
        operation=operation,
        payload=payload,
        envelope=envelope,
        allow_auto_reconcile=False,
    )
    db.refresh(operation)

    if operation.current_status != "needs_reconciliation":
        return YmirSourceReconciliationRetryResult(
            status="fixed",
            source_ref=result.source_ref,
            message="Source order snapshot repaired the held Cart Titan order.",
            block_reasons=[],
        )

    block_reasons = list(operation.reconciliation_block_reasons or [])
    db.add(
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="source_reconciliation_still_blocked",
            actor_type=actor_type,
            actor_ref=actor_ref,
            note=", ".join(block_reasons) or "Source order snapshot still fails commercial validation.",
            occurred_at=event_at,
        )
    )
    db.commit()
    return YmirSourceReconciliationRetryResult(
        status="still_blocked",
        source_ref=result.source_ref,
        message="Source order snapshot still fails commercial validation.",
        block_reasons=block_reasons,
    )


def _replace_operation_lines(db: Session, *, operation: OrderOperation, line_items: list[dict]) -> Decimal:
    saved_lines = list(db.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id))
    saved_barcodes = {
        (line.external_line_ref, line.product_ref): (line.barcode, line.alternate_barcodes)
        for line in saved_lines
    }
    by_identity = defaultdict(list)
    for line in saved_lines:
        by_identity[(line.external_line_ref, line.sku)].append(line)
    incoming_counts = Counter((str(row.get("id") or index), str(row.get("sku") or f"unknown-{index}"))
        for index, row in enumerate(line_items, start=1))
    retained = set()
    line_total = Decimal("0")
    for index, row in enumerate(line_items, start=1):
        quantity = int(_decimal_or_zero(row.get("quantity")))
        unit_price = _decimal_or_zero(row.get("unit_price"))
        sku = str(row.get("sku") or f"unknown-{index}")
        line_total += unit_price * Decimal(quantity)
        item_ref = str(row.get("id") or index)
        product_ref = row.get("product_ref") or f"sku:{sku}"
        matches = by_identity[(item_ref, sku)]
        # The native product reference can be enriched after the first relay.
        # Stable source line + SKU preserves the exact pending-case identity;
        # duplicate or changed identities must never choose an arbitrary row.
        current = matches[0] if len(matches) == incoming_counts[(item_ref, sku)] == 1 else None
        if current and current.product_ref != product_ref:
            references = {current.product_ref, product_ref}
            if f"sku:{sku}" not in references or not any(
                    re.fullmatch(r"product\.product:[1-9][0-9]*", value or "") for value in references):
                current = None
        old_primary, old_alternates = ((current.barcode, current.alternate_barcodes) if current else
            saved_barcodes.get((item_ref, product_ref), (None, None)))
        primary = _text_or_none(row.get("barcode")) if "barcode" in row else old_primary
        alternates = old_alternates
        if isinstance(row.get("alternate_barcodes"), list):
            alternates = row["alternate_barcodes"]
        if alternates is not None:
            alternates = sorted({value.strip() for value in alternates
                                 if isinstance(value, str) and value.strip() and value.strip() != primary})
        values = dict(
            order_operation_id=operation.id,
            external_line_ref=item_ref,
            product_ref=product_ref,
            barcode=primary,
            alternate_barcodes=alternates,
            sku=sku,
            product_name_snapshot=row.get("name") or sku,
            variant_name_snapshot=row.get("variant_name"),
            quantity_ordered=quantity,
            unit_price_amount=unit_price,
            line_total_amount=unit_price * Decimal(quantity),
        )
        if current is None:
            db.add(OrderOperationLine(**values))
        else:
            retained.add(current.id)
            for field, value in values.items():
                setattr(current, field, value)
    for previous in saved_lines:
        if previous.id not in retained:
            db.delete(previous)
    return line_total


def _upsert_checkout_provider_assignment_from_ymir(
    db: Session,
    *,
    operation: OrderOperation,
    payload: dict,
    occurred_at: datetime | None,
) -> bool:
    if operation.attempt_started_at is not None:
        return False
    quote = payload.get("quote_snapshot")
    option = quote.get("option") if isinstance(quote, dict) else None
    provider_code = (
        _text_or_none(payload.get("provider_hint"))
        or _text_or_none(payload.get("provider_code"))
        or _text_or_none(payload.get("delivery_provider_code"))
        or (_text_or_none(option.get("provider_hint")) if isinstance(option, dict) else None)
    )
    if provider_code is None:
        return False

    existing_assignment = (
        db.query(ProviderAssignment)
        .filter(ProviderAssignment.order_operation_id == operation.id)
        .order_by(ProviderAssignment.assigned_at.desc())
        .first()
    )
    if existing_assignment is not None:
        return False

    provider = db.get(Provider, provider_code)
    if provider is None:
        db.add(
            FulfillmentEvent(
                order_operation_id=operation.id,
                event_type="checkout_provider_selection_unmatched",
                actor_type="system",
                actor_ref="ymir_ingest",
                note=f"Woo selected provider {provider_code}, but Cart Titan has no provider record for it.",
                occurred_at=occurred_at or datetime.now(UTC),
            )
        )
        return True

    provider_location_label = _text_or_none(payload.get("provider_location_label"))
    provider_location_id = _text_or_none(payload.get("provider_location_id"))
    note_parts = [f"Customer selected {provider.provider_name} at checkout."]
    if provider_location_label:
        note_parts.append(f"Location: {provider_location_label}.")
    if provider_location_id:
        note_parts.append(f"Location ID: {provider_location_id}.")

    db.add(
        ProviderAssignment(
            order_operation_id=operation.id,
            provider_code=provider.provider_code,
            provider_mode=provider.provider_mode,
            assignment_status="selected_at_checkout",
            assigned_by="woo_checkout",
            assigned_at=occurred_at or datetime.now(UTC),
            estimated_delivery_cost_amount=_decimal_or_none(payload.get("checkout_delivery_charge_amount")),
            note=" ".join(note_parts),
        )
    )
    db.add(
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="checkout_provider_selected",
            from_status=operation.current_status,
            to_status=operation.current_status,
            actor_type="system",
            actor_ref="ymir_ingest",
            note=f"Customer selected delivery provider {provider.provider_code} at checkout.",
            occurred_at=occurred_at or datetime.now(UTC),
        )
    )
    return True


def _completed_resolution_payment(db, operation, payload):
    proof = payload.get('payment_verified_source')
    if not isinstance(proof, dict) or proof.get('source') != 'odoo_cart_financial_execution':
        return False
    try:
        effect = db.get(ResolutionExecutionEffect, UUID(proof['execution_id']))
        case = db.get(ResolutionCase, effect.resolution_case_id) if effect else None
        result = (effect.response_payload_json or {}) if effect else {}
        native = result.get('native') or {}
        saved_cash = (native.get('odoo') or {}).get('cash') or {}
        cash = proof['cash']
        expected_total = operation.order_total_amount
        if case and case.decision_json.get('outcome') == 'cancel_order':
            # Cancellation keeps the original commercial snapshot for history;
            # its completed native correction has zero current goods and cash.
            if (operation.current_status != 'cancelled_complete'
                    or operation.order_total_amount != _decimal_or_none(case.decision_json.get('original_total'))
                    or _decimal_or_none(case.decision_json.get('final_total')) != Decimal(0)):
                raise ValueError('The completed cancellation must retain its approved original history')
            expected_total = Decimal(0)
        valid = (case and case.order_operation_id == operation.id and case.current_status == 'closed'
            and effect.effect_status == 'completed' and effect.effect_type == 'stock_resolution' and effect.target_system == 'ymir'
            and result.get('test_adapter') is False and native.get('confirmed') is True
            and result['execution_id'] == str(effect.id)
            and result['decision_hash'] == proof['decision_hash'] == case.decision_json['decision_hash']
            and result['currency'] == proof['currency'] == operation.currency_code
            and _decimal_or_none(result['final_total']) == _decimal_or_none(proof['final_total']) == expected_total
            and cash['native_confirmed'] is True and cash['currency'] == operation.currency_code
            and set(cash['payment_ids']) == set(saved_cash['payment_ids'])
            and set(cash['invoice_ids']) == set(saved_cash['invoice_ids'])
            and _decimal_or_none(cash['residual']) == Decimal(0)
            and all(_decimal_or_none(cash[key]) == expected_total for key in ('net_cash', 'commercial_total'))
            and payload.get('payment_state') == ('cancelled' if case.decision_json['outcome'] == 'cancel_order' else 'cleared'))
    except (KeyError, ValueError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise YmirOrderIngestValidationError('The financial source update must match the exact completed native Cart execution')
    return True


def _upsert_payment_snapshot_from_ymir(
    db: Session,
    *,
    operation: OrderOperation,
    payload: dict,
    envelope: dict,
    occurred_at: datetime | None,
    payment_state: str | None,
) -> bool:
    if _completed_resolution_payment(db, operation, payload):
        # The case already records each real refund/top-up. Its current net
        # balance must never replace or duplicate the original capture.
        return False
    if not _has_payment_evidence_payload(payload):
        return False

    provider_code = (
        _text_or_none(payload.get("payment_gateway_code"))
        or _text_or_none(payload.get("gateway_code"))
        or _text_or_none(payload.get("payment_provider_code"))
        or _text_or_none(payload.get("payment_method_code"))
        or "unknown"
    ).lower()
    provider_transaction_ref = (
        _text_or_none(payload.get("payment_reference"))
        or _text_or_none(payload.get("provider_transaction_ref"))
        or _text_or_none(payload.get("provider_transaction_reference"))
        or _text_or_none(payload.get("transaction_reference"))
    )
    provider_payment_id = _text_or_none(payload.get("provider_payment_id")) or _text_or_none(
        payload.get("provider_transaction_reference")
    )
    channel_transaction_ref = _text_or_none(payload.get("channel_transaction_ref")) or _text_or_none(envelope.get("external_id"))
    merchant_reference = (
        _text_or_none(payload.get("merchant_reference"))
        or _text_or_none(payload.get("canonical_order_ref"))
        or _text_or_none(envelope.get("canonical_ref"))
    )
    amount_authorized = (
        _decimal_or_none(payload.get("amount_authorized"))
        or _decimal_or_none(payload.get("amount_expected"))
        or _decimal_or_none(payload.get("expected_amount"))
    )
    amount_captured = (
        _decimal_or_none(payload.get("amount_captured"))
        or _decimal_or_none(payload.get("amount_verified"))
        or _decimal_or_none(payload.get("verified_amount"))
        or _decimal_or_none(payload.get("captured_amount"))
        or (operation.order_total_amount if payment_state == "cleared" and operation.order_total_amount > 0 else None)
    )
    raw_payment_state = _text_or_none(payload.get("payment_state"))
    gateway_status = _text_or_none(payload.get("gateway_status_raw"))
    payment_status = (gateway_status or raw_payment_state or payment_state or "unknown").lower()
    verification_status = _derive_payment_verification_status(payment_state=payment_state, payment_status=payment_status)
    verified_at = _parse_datetime(payload.get("verified_at")) or (occurred_at if verification_status == "verified" else None)
    raw_snapshot = _payment_raw_snapshot(payload=payload, envelope=envelope)

    snapshot = _find_existing_payment_snapshot(
        db,
        operation=operation,
        provider_code=provider_code,
        provider_transaction_ref=provider_transaction_ref,
        channel_transaction_ref=channel_transaction_ref,
    )
    if snapshot is None:
        db.add(
            PaymentTransactionSnapshot(
                order_operation_id=operation.id,
                payment_provider_code=provider_code,
                payment_method_code=_text_or_none(payload.get("payment_method_code")),
                provider_transaction_ref=provider_transaction_ref,
                provider_payment_id=provider_payment_id,
                channel_transaction_ref=channel_transaction_ref,
                merchant_reference=merchant_reference,
                amount_authorized=amount_authorized,
                amount_captured=amount_captured,
                currency_code=_text_or_none(payload.get("currency_code")) or _text_or_none(payload.get("currency")) or operation.currency_code,
                payment_status=payment_status,
                verification_status=verification_status,
                verified_at=verified_at,
                verification_source="ymir_ingest",
                raw_reference_snapshot_json=raw_snapshot,
            )
        )
        return True

    changed = False
    for field_name, value in {
        "payment_method_code": _text_or_none(payload.get("payment_method_code")),
        "provider_payment_id": provider_payment_id,
        "channel_transaction_ref": channel_transaction_ref,
        "merchant_reference": merchant_reference,
        "amount_authorized": amount_authorized,
        "amount_captured": amount_captured,
        "currency_code": _text_or_none(payload.get("currency_code")) or _text_or_none(payload.get("currency")) or operation.currency_code,
        "payment_status": payment_status,
        "verification_status": verification_status,
        "verified_at": verified_at,
        "verification_source": "ymir_ingest",
        "raw_reference_snapshot_json": raw_snapshot,
    }.items():
        if value is not None and getattr(snapshot, field_name) != value:
            setattr(snapshot, field_name, value)
            changed = True
    return changed


def _has_payment_evidence_payload(payload: dict) -> bool:
    return any(
        _text_or_none(payload.get(field_name)) is not None
        for field_name in (
            "payment_gateway_code",
            "gateway_code",
            "payment_provider_code",
            "payment_reference",
            "provider_transaction_ref",
            "provider_transaction_reference",
            "transaction_reference",
            "provider_payment_id",
            "channel_transaction_ref",
            "amount_authorized",
            "amount_expected",
            "amount_captured",
            "amount_verified",
            "verified_amount",
            "captured_amount",
            "gateway_status_raw",
            "verified_at",
        )
    )


def _find_existing_payment_snapshot(
    db: Session,
    *,
    operation: OrderOperation,
    provider_code: str,
    provider_transaction_ref: str | None,
    channel_transaction_ref: str | None,
) -> PaymentTransactionSnapshot | None:
    query = db.query(PaymentTransactionSnapshot).filter(
        PaymentTransactionSnapshot.order_operation_id == operation.id,
        PaymentTransactionSnapshot.payment_provider_code == provider_code,
    )
    if provider_transaction_ref is not None:
        existing = query.filter(PaymentTransactionSnapshot.provider_transaction_ref == provider_transaction_ref).first()
        if existing is not None:
            return existing
    if channel_transaction_ref is not None:
        existing = query.filter(PaymentTransactionSnapshot.channel_transaction_ref == channel_transaction_ref).first()
        if existing is not None:
            return existing
    return None


def _derive_payment_verification_status(*, payment_state: str | None, payment_status: str) -> str:
    if payment_state == "cleared" or payment_status in {"captured", "paid", "success", "settled"}:
        return "verified"
    if payment_status in {"failed", "cancelled", "refunded"}:
        return payment_status
    return "pending"


def _payment_raw_snapshot(*, payload: dict, envelope: dict) -> dict:
    raw_gateway_payload = payload.get("raw_gateway_payload_json")
    return {
        "source": "ymir_ingest",
        "envelope_external_id": envelope.get("external_id"),
        "envelope_canonical_ref": envelope.get("canonical_ref"),
        "payload": {
            key: value
            for key, value in payload.items()
            if key
            in {
                "payment_gateway_code",
                "gateway_code",
                "payment_provider_code",
                "payment_method_code",
                "payment_reference",
                "provider_transaction_ref",
                "provider_transaction_reference",
                "transaction_reference",
                "provider_payment_id",
                "channel_transaction_ref",
                "merchant_reference",
                "canonical_order_ref",
                "amount_authorized",
                "amount_expected",
                "amount_captured",
                "amount_verified",
                "verified_amount",
                "captured_amount",
                "currency",
                "currency_code",
                "payment_state",
                "gateway_status_raw",
                "verified_at",
            }
        },
        "raw_gateway_payload_json": raw_gateway_payload if isinstance(raw_gateway_payload, dict) else None,
    }


def _ensure_route(
    db: Session,
    *,
    route_code: str,
    route_name: str | None,
    fulfillment_method_code: str | None,
    pickup_location_code: str | None = None,
) -> None:
    if db.get(FulfillmentRoute, route_code) is not None:
        return

    normalized_method = (fulfillment_method_code or "").strip().lower()
    if normalized_method == "store_pickup":
        db.add(
            FulfillmentRoute(
                route_code=route_code,
                route_name=route_name or "Store pickup",
                handover_mode="pickup",
                provider_fulfillment_method_code="store_pickup",
                pickup_readiness_policy=_pickup_readiness_policy_for_location(pickup_location_code, route_code, route_name),
                requires_provider_assignment=False,
            )
        )
    elif normalized_method == "locker_pickup":
        db.add(
            FulfillmentRoute(
                route_code=route_code,
                route_name=route_name or "Locker pickup",
                handover_mode="pickup",
                provider_fulfillment_method_code="locker_pickup",
                pickup_readiness_policy="deposit_required",
                requires_provider_assignment=False,
            )
        )
    else:
        db.add(
            FulfillmentRoute(
                route_code=route_code,
                route_name=route_name or "Standard delivery",
                handover_mode="provider_dispatch",
                provider_fulfillment_method_code=normalized_method or "provider_delivery",
                pickup_readiness_policy="immediate",
                requires_provider_assignment=True,
            )
        )
    db.flush()


def _pickup_readiness_policy_for_location(*values: str | None) -> str:
    haystack = " ".join(value or "" for value in values).lower()
    if "locker" in haystack:
        return "deposit_required"
    if "surulere" in haystack:
        return "arrival_required"
    return "immediate"


def _decimal_or_none(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _normalize_line_items(value: object) -> list[dict]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        try:
            return _normalize_line_items(json.loads(value))
        except json.JSONDecodeError:
            return []
    if isinstance(value, Mapping):
        return [dict(value)]
    if isinstance(value, list):
        normalized: list[dict] = []
        for row in value:
            if isinstance(row, str):
                try:
                    row = json.loads(row)
                except json.JSONDecodeError:
                    continue
            if isinstance(row, Mapping):
                normalized.append(dict(row))
        return normalized
    return []


def _positive_quantity_line_items(line_items: list[dict]) -> list[dict]:
    return [row for row in line_items if _decimal_or_zero(row.get("quantity")) > 0]


def _has_positive_quantity_line(line_items: list[dict]) -> bool:
    return any(_decimal_or_zero(row.get("quantity")) > 0 for row in line_items)


def _operation_has_positive_quantity_line(db: Session, operation: OrderOperation) -> bool:
    return (
        db.query(OrderOperationLine)
        .filter(OrderOperationLine.order_operation_id == operation.id, OrderOperationLine.quantity_ordered > 0)
        .first()
        is not None
    )


def _operation_has_valid_commercial_snapshot(db: Session, operation: OrderOperation) -> bool:
    if operation.order_total_amount <= 0:
        return False
    return (
        db.query(OrderOperationLine)
        .filter(OrderOperationLine.order_operation_id == operation.id)
        .filter(OrderOperationLine.quantity_ordered > 0)
        .filter(OrderOperationLine.line_total_amount > 0)
        .first()
        is not None
    )


def _operation_commercial_reconciliation_block_reasons(db: Session, operation: OrderOperation) -> list[str]:
    lines = (
        db.query(OrderOperationLine)
        .filter(OrderOperationLine.order_operation_id == operation.id)
        .all()
    )
    reasons: list[str] = []
    if not lines:
        reasons.append("missing_line_items")
    if not any(line.quantity_ordered > 0 for line in lines):
        reasons.append("missing_positive_quantity_line_items")
    if not any(line.line_total_amount > 0 for line in lines):
        reasons.append("missing_positive_line_total")
    if operation.order_total_amount <= 0:
        reasons.append("zero_order_total")
    return reasons


def _commercial_reconciliation_block_reasons(
    *,
    raw_line_items: list[dict],
    line_items: list[dict],
    line_total: Decimal,
    order_total: Decimal,
) -> list[str]:
    reasons: list[str] = []
    if not raw_line_items:
        reasons.append("missing_line_items")
    if not _has_positive_quantity_line(line_items):
        reasons.append("missing_positive_quantity_line_items")
    if line_items and any(_decimal_or_zero(row.get("quantity")) <= 0 for row in raw_line_items):
        reasons.append("invalid_line_quantity")
    if (order_total > 0 and line_total <= 0 and any(row.get("unit_price") in (None, "") for row in line_items)) or any(_decimal_or_zero(row.get("unit_price")) < 0 for row in raw_line_items):
        reasons.append("invalid_line_amount")
    if line_total <= 0:
        reasons.append("missing_positive_line_total")
    if order_total <= 0:
        reasons.append("zero_order_total")
    return reasons


SOURCE_RECONCILIATION_REASON_LABELS = {
    "free_goods_approval_requires_review": "The order changed after free-goods approval; an authorized reviewer must check it again.",
    "fulfillment_mapping_requires_review": "Shipping selection is missing or conflicts with the saved locker. Review the source order before booking.",
    "missing_line_items": "No order line items were received from Woo.",
    "missing_positive_quantity_line_items": "No item on the order has a quantity greater than zero.",
    "missing_positive_line_total": "No item on the order has a positive line total.",
    "zero_order_total": "The order total received from Woo is zero.",
}


def _source_reconciliation_reason_note(reasons: list[str]) -> str:
    labels = [SOURCE_RECONCILIATION_REASON_LABELS.get(reason, reason.replace("_", " ")) for reason in reasons]
    return "; ".join(labels)


def _hold_for_source_reconciliation(
    db: Session,
    *,
    operation: OrderOperation,
    reasons: list[str],
    occurred_at: datetime | None,
) -> None:
    if operation.current_status != "needs_reconciliation" or operation.reconciliation_block_reasons != reasons:
        db.add(
            FulfillmentEvent(
                order_operation_id=operation.id,
                event_type="source_reconciliation_required",
                actor_type="system",
                actor_ref="ymir_ingest",
                note=_source_reconciliation_reason_note(reasons),
                occurred_at=occurred_at or datetime.now(UTC),
            )
        )
    operation.current_status = "needs_reconciliation"
    operation.is_actionable = False
    operation.reconciliation_block_reasons = reasons
    operation.latest_operational_event_at = occurred_at or datetime.now(UTC)


def _attempt_auto_source_reconciliation(
    db: Session,
    *,
    operation: OrderOperation,
    occurred_at: datetime | None,
) -> None:
    if operation.current_status != "needs_reconciliation":
        return
    retry_ymir_source_reconciliation(
        db,
        operation=operation,
        actor_type="system",
        actor_ref="ymir_ingest",
        occurred_at=occurred_at,
    )


def _decimal_or_zero(value: object) -> Decimal:
    return _decimal_or_none(value) or Decimal("0")


def _normalize_payment_state(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip().lower()
    if normalized in {"captured", "settled", "paid_verified", "cleared"}:
        return "cleared"
    if normalized in {"pending", "manual_review", "cancelled", "failed", "refunded"}:
        return normalized
    return normalized


def _bool_or_none(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def _shopify_packing_hold(payload: dict, envelope: dict) -> bool:
    return str(envelope.get("source_system") or "").lower() == "shopify" and payload.get("is_actionable") is False


def _derive_is_actionable(raw_flag: object, *, payment_state: str) -> bool:
    if payment_state == "cleared":
        return True
    raw_bool = _bool_or_none(raw_flag)
    if raw_bool is not None:
        return raw_bool
    return False


def _free_delivery_anomaly_note(payload: dict, checkout_delivery_charge: Decimal | None) -> str | None:
    fulfillment_mode = _text_or_none(payload.get("fulfillment_mode")) or "delivery"
    if fulfillment_mode != "delivery":
        return None
    if checkout_delivery_charge != Decimal("0"):
        return None
    if str(payload.get("free_delivery_applied") or "").strip().lower() in {"yes", "true", "1"}:
        return None
    return "Delivery order ingested with zero checkout delivery charge but no free-delivery quote marker."


def _parse_datetime(value: object) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _parse_datetime_or_none(value: object) -> datetime | None:
    try:
        return _parse_datetime(value)
    except (TypeError, ValueError):
        return None


def _text_or_none(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _uuid_or_none(value: object) -> UUID | None:
    normalized = _text_or_none(value)
    if normalized is None:
        return None
    return UUID(normalized)


def _resolve_delivery_area(db: Session, *, store_code: str, delivery_area_code: str | None) -> DeliveryArea | None:
    if not delivery_area_code:
        return None
    return next((area for area in delivery_areas_for_source(db, store_code)
                 if area.delivery_area_code == delivery_area_code), None)



def _resolved_ingest_coverage(explicit: str | None, area: DeliveryArea | None, state_code: str | None = None) -> str | None:
    inferred = _infer_coverage_code(area)
    destination_state = state_code or (area.state_code if area is not None else None)
    if area is not None and state_code:
        inferred = delivery_coverage_code(delivery_area_code=area.delivery_area_code,
                                          state_code=state_code, zone_group_code=area.zone_group_code)
    if area is not None and str(destination_state).upper() in {"LA", "LAGOS", "NG-LA"} and explicit == "interstate":
        return inferred
    return explicit or inferred


def _infer_coverage_code(area: DeliveryArea | None) -> str | None:
    if area is None:
        return None
    return delivery_coverage_code(delivery_area_code=area.delivery_area_code,
                                  state_code=area.state_code, zone_group_code=area.zone_group_code)


def _resolve_delivery_address_snapshot(payload: dict) -> dict[str, str | None]:
    for key in ("shipping_address", "billing_address"):
        candidate = payload.get(key)
        if not isinstance(candidate, dict):
            continue
        snapshot = {field: _text_or_none(candidate.get(field)) for field in ("address_1", "address_2", "city", "state", "postcode", "country")}
        cleaned = {field: value for field, value in snapshot.items() if value}
        if cleaned:
            cleaned.update({field: snapshot[field] for field in ("address_2", "postcode") if field in candidate})
            return cleaned
    return {}
