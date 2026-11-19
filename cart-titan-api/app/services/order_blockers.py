"""Read-only explanations from current workflow guards; never infer a physical outcome."""
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models import FulfillmentRoute
from app.repositories.operations import get_order_operation_context, list_fulfillment_events
from app.services import operations as ops
from app.services.bulk_workflow import PERMISSIONS, eligibility
from app.services.token_auth import AuthContext


def get_order_blockers(db: Session, auth: AuthContext, order_id: UUID) -> dict:
    context = get_order_operation_context(db, order_id)
    if context is None:
        raise HTTPException(404, "order operation not found")
    order = context.operation
    events = list_fulfillment_events(db, order_id)
    latest = events[0] if events else None
    blockers = []

    def add(code, reason, owner, next_action, section, at=None):
        blockers.append(dict(code=code, reason=reason, owner=owner, next_action=next_action,
                             section=section, recorded_at=at or order.latest_operational_event_at))

    cases = [r for r in context.resolutions if r.current_status not in {"closed", "rejected"}]
    for case in cases:
        add("case:" + str(case.id), f"Open {case.resolution_type.replace('_', ' ')} case: {case.current_status.replace('_', ' ')}",
            "Customer Service / Finance", "Review the existing case and its outstanding decision.", "sec-finance", case.updated_at)
    if order.payment_state != "cleared" and not ops._has_approved_zero_value_exception(order):
        add("payment", "Payment is " + order.payment_state.replace('_', ' '), "Finance",
            "Verify payment through the existing Finance review.", "sec-payment", order.payment_cleared_at)
    if order.current_status == "needs_reconciliation" or order.reconciliation_block_reasons:
        add("source", ops._reconciliation_blocked_reason(order), "Customer Service / Operations",
            "Compare source lines, totals and delivery mapping; use source reconciliation where permitted.", "sec-fulfillment")
    if order.current_status in ops.LEGACY_OUTCOMES | {"needs_resolution"} and not cases:
        add("unexplained_hold", "Operational hold — reason needs confirmation; no open case is linked.",
            "Logistics lead / Customer Service", "Check the order history and physical outcome before changing this order.", "sec-audit")
    elif not order.is_actionable and order.payment_state == "cleared" and not cases:
        add("not_actionable", "Payment is cleared, but this order has an operational hold.",
            "Logistics lead / Customer Service", "Confirm the reason from the order history before releasing the hold.", "sec-audit")
    if order.current_status == "finance_review":
        add("finance_review", "This order is waiting for Finance review.", "Finance", "Complete the existing Finance review.", "sec-finance")
    if order.current_status == "delivery_exception":
        add("delivery_exception", "Delivery needs follow-up; this is not proof the parcel has returned.",
            "Logistics", "Confirm the parcel location and record physical receipt only when it comes back.", "sec-fulfillment")
    mapping = ops._delivery_mapping_blocked_reason(order)
    if mapping and not any(r["code"] == "source" for r in blockers):
        add("mapping", mapping, "Operations", "Confirm and save the delivery area mapping.", "sec-fulfillment")
    route = db.get(FulfillmentRoute, order.route_code)
    method = ops._resolve_required_fulfillment_method_code(route)
    if ops._is_pickup_fulfillment_method(method) and order.current_status == "ready":
        availability = ops._pickup_availability_state(order, route, events)
        if availability != "available":
            add("pickup", ops._pickup_pending_note(order, route), "Logistics / Pickup location",
                "Confirm arrival or locker deposit through the existing pickup workflow.", "sec-fulfillment")
    item = eligibility(db, auth, [order_id])["items"][0]
    actions = {key: {"allowed": value is None, "reason": value, "permission": PERMISSIONS[key]}
               for key, value in item["actions"].items()}
    for key, permission in PERMISSIONS.items():
        if key not in actions:
            actions[key] = dict(allowed=False, reason="Your role does not allow this action.", permission=permission)
    reason = ops.print_block_reason(context)
    can_print = "print_batch.create" in auth.permissions
    actions["print"] = dict(allowed=can_print and reason is None,
                            reason=reason if can_print else "Your role does not allow printing.", permission="print_batch.create")
    return dict(order_id=str(order_id), checked_at=ops.datetime.now(ops.UTC), version=item["version"],
                operational_status=order.current_status, payment_state=order.payment_state,
                latest_event=({"type": latest.event_type, "note": latest.note, "at": latest.occurred_at} if latest else None),
                blockers=blockers, actions=actions)
