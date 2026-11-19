"""Report recorded work without inferring old trips or using optional proof as a gate."""
import csv
import io
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import FulfillmentEvent, OrderOperation, ProviderAssignment, ProviderStatusUpdate
from app.models.logistics_followups import LogisticsFollowUp
from app.services.fulfillment_attempts import utc

LAGOS = ZoneInfo("Africa/Lagos")
OPEN = {"needs_printing", "ready_to_pack", "picked", "ready", "in_progress", "delivery_exception", "returned", "returned_complete", "needs_resolution", "needs_reconciliation", "finance_review"}
HOLDS = {"needs_resolution", "needs_reconciliation", "finance_review", "delivery_exception", "returned"}


def window(start: date, through: date):
    if through < start or (through - start).days > 92:
        raise HTTPException(422, "Choose an ordered date window of at most 93 days")
    return (datetime.combine(start, time.min, LAGOS).astimezone(UTC),
            datetime.combine(through + timedelta(days=1), time.min, LAGOS).astimezone(UTC))


def current(db):
    orders = db.execute(select(OrderOperation.id, OrderOperation.external_order_ref, OrderOperation.storefront_code,
        OrderOperation.current_status, OrderOperation.attempt_started_at, OrderOperation.latest_operational_event_at,
        OrderOperation.reconciliation_block_reasons).where(OrderOperation.current_status.in_(OPEN))).all()
    # Rank only recorded assignments; a new attempt with no assignment stays unassigned.
    ranked = select(ProviderAssignment.order_operation_id, ProviderAssignment.provider_code,
        ProviderAssignment.provider_reference, ProviderAssignment.assigned_at,
        func.row_number().over(partition_by=ProviderAssignment.order_operation_id,
            order_by=(ProviderAssignment.assigned_at.desc(), ProviderAssignment.id.desc())).label("position")).subquery()
    assignments = {row.order_operation_id: row for row in db.execute(select(ranked).where(ranked.c.position == 1))}
    receipts = dict(db.execute(select(FulfillmentEvent.order_operation_id, func.max(FulfillmentEvent.occurred_at))
        .where(FulfillmentEvent.event_type == "returned_parcel_received").group_by(FulfillmentEvent.order_operation_id)).all())
    followups = {row.order_operation_id: row for row in db.scalars(select(LogisticsFollowUp).where(LogisticsFollowUp.state == "open"))}
    rows = []
    for order in orders:
        assignment = assignments.get(order.id)
        if assignment and order.attempt_started_at and utc(assignment.assigned_at) < utc(order.attempt_started_at):
            assignment = None
        receipt = receipts.get(order.id)
        received = bool(receipt and (not order.attempt_started_at or utc(receipt) >= utc(order.attempt_started_at)))
        bucket = "received_back" if received else "held" if order.current_status in HOLDS else "in_progress" if order.current_status == "in_progress" else "preparing"
        followup = followups.get(order.id)
        reasons = list(order.reconciliation_block_reasons or [])
        if order.current_status == "needs_resolution": reasons.append("Confirm custody and next action with the Logistics lead")
        if received: reasons.append("Physical return received; review counted contents and next action")
        rows.append(dict(order_id=str(order.id), order=order.external_order_ref, source=order.storefront_code,
            provider=assignment.provider_code if assignment else "Unassigned", provider_reference=assignment.provider_reference if assignment else "",
            status=order.current_status, bucket=bucket, reason="; ".join(reasons) or order.current_status.replace("_", " "),
            next_action=followup.next_action if followup else "", follow_up_at=followup.follow_up_at if followup else None,
            last_action_at=order.latest_operational_event_at))
    return rows


def report(db, start: date, through: date):
    lower, upper = window(start, through)
    rows = current(db)
    providers = defaultdict(Counter)
    for row in rows: providers[row["provider"]][row["bucket"]] += 1
    delivered = db.execute(select(ProviderStatusUpdate.provider_code,
        func.count(func.distinct(ProviderStatusUpdate.provider_assignment_id)))
        .where(ProviderStatusUpdate.mapped_internal_status == "delivered",
            ProviderStatusUpdate.submitted_at >= lower, ProviderStatusUpdate.submitted_at < upper)
        .group_by(ProviderStatusUpdate.provider_code)).all()
    pickup_count = db.scalar(select(func.count(func.distinct(FulfillmentEvent.order_operation_id))).where(
        FulfillmentEvent.event_type.in_({"pickup_completed", "fez_locker_pickup_completed"}),
        FulfillmentEvent.occurred_at >= lower, FulfillmentEvent.occurred_at < upper)) or 0
    receipt_count = db.scalar(select(func.count(FulfillmentEvent.id)).where(
        FulfillmentEvent.event_type == "returned_parcel_received",
        FulfillmentEvent.occurred_at >= lower, FulfillmentEvent.occurred_at < upper)) or 0
    return dict(as_of=datetime.now(UTC), timezone="Africa/Lagos", start=start, through=through,
        window_start=lower, window_end_exclusive=upper, current_scope="Current saved stages across all dates",
        current_total=len(rows), current_by_provider=[dict(provider=provider, **{key: count[key] for key in ("preparing", "in_progress", "held", "received_back")}) for provider, count in sorted(providers.items())],
        recorded_outcomes=dict(delivered_provider_assignments=sum(count for _, count in delivered),
            delivered_by_provider=[dict(provider=provider, delivered_assignments=count) for provider, count in delivered],
            collected_orders=pickup_count, physical_receipts=receipt_count),
        limits=["Imported stage labels do not prove physical movement.",
            "Current providers describe the saved assignment now, not the carrier of every historical action.",
            "Recorded provider deliveries are distinct assignments; collections are distinct orders; receipts are actual receipt events.",
            "Missing optional proof or rider details does not change these counts."])


def exceptions_csv(db):
    output = io.StringIO(newline="")
    fields = ["Order", "Source", "Current provider", "Provider reference", "Current status", "Reason", "Next action", "Next check (Lagos)", "Last recorded action (Lagos)"]
    writer = csv.writer(output); writer.writerow(fields)
    def safe(value):
        text = str(value or "")
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else text
    def local(value): return utc(value).astimezone(LAGOS).isoformat() if value else ""
    for row in current(db):
        if row["bucket"] not in {"held", "received_back"}: continue
        writer.writerow([safe(value) for value in [row["order"], row["source"], row["provider"], row["provider_reference"], row["status"], row["reason"], row["next_action"], local(row["follow_up_at"]), local(row["last_action_at"])]] )
    return "\ufeff" + output.getvalue()
