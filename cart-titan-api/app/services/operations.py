from __future__ import annotations

from app.services.fulfillment_attempts import current_events

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
import html
import logging
import re
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException, status
from sqlalchemy import and_, case, func, not_, or_, select
from sqlalchemy.orm import Session, object_session

from app.config import get_settings
from app.domain.workflow import DELIVERY_ATTENTION_STATUSES, DELIVERY_QUEUE_BUCKETS, ORDER_QUEUE_BUCKETS, TERMINAL_ORDER_STATUSES
from app.models.operations import (
    DeliveryArea,
    FulfillmentEvent,
    FulfillmentRoute,
    HandoverRecord,
    OrderOperation,
    PrintBatch,
    PrintBatchItem,
    Provider,
    ProviderAssignment,
    ProviderStatusUpdate,
    QualityCheck,
    SameDayEligibilityPolicy,
)
from app.models.resolutions import ResolutionCase, ResolutionEvent, ResolutionItem
from app.models.resolutions import PaymentTransactionSnapshot, ResolutionExecutionEffect
from app.repositories.providers import list_providers
from app.repositories.operations import (
    OrderOperationContext,
    create_fulfillment_event,
    create_handover_record,
    create_print_batch,
    create_provider_assignment,
    create_provider_status_update,
    create_quality_check,
    create_payment_snapshot,
    create_resolution_case,
    create_resolution_event,
    create_resolution_execution_effect,
    get_fulfillment_event,
    get_resolution_case,
    get_order_operation,
    get_order_operation_context,
    list_contexts_for_operations,
    list_fulfillment_events,
    list_order_operations,
    list_resolution_events,
)
from app.schemas.operations import (
    AssignmentResponse,
    CustomerCommAttemptResponse,
    CustomerCommItemResponse,
    CustomerCommsResponse,
    CustomerCommsSummaryResponse,
    DeliveryAssignmentOptionResponse,
    DeliveryAssignmentOptionsResponse,
    DeliveryMappingOptionResponse,
    DeliveryMappingOptionsResponse,
    FulfillmentFilterSummary,
    OrderDetailResponse,
    OrderLineResponse,
    OrderQueueItem,
    OrderSourceReconciliationRetryResponse,
    OrderSourceTruthResponse,
    PaymentSnapshotResponse,
    PickupWorkspaceLookupResponse,
    ProviderOrderSubmissionResponse,
    ProviderWorkspaceOrderResponse,
    ProviderWorkspaceOrdersResponse,
    QueueBucketSummary,
    ResolutionCaseResponse,
    SourceTruthLineResponse,
    SourceTruthNoteResponse,
    TimelineEntry,
    ZeroValueExceptionApprovalResponse,
)
from app.services.delivery_geography import delivery_areas_for_source, delivery_coverage_code
from app.services.service_levels import canonical_service_level_code, compatible_service_level_codes
from app.services.token_auth import AuthContext
from app.services.order_feedback import get_order_feedback_summary, request_order_feedback_notification
from app.services.provider_directory import provider_supports_assignment
from app.services.source_reconciliation import fetch_source_reconciliation_envelope
from app.services.ymir_ingest import retry_ymir_source_reconciliation
from app.services.storefront_scope import BUYBETTER_SHOPIFY_STORE_CODE, delivery_store_code_for_source

from app.services.zero_value_approval import approval_snapshot, has_approved_exception, paid_free_goods_error
from app.services.order_financials import LEGACY_OUTCOMES, can_review_refunds, physical_outcome, refund_summary, additional_payment_summary

logger = logging.getLogger(__name__)


QUEUE_LABELS = {
    "finance_all": "All Finance Records",
    "payment_mismatch": "Payment Mismatch",
    "missing_reference": "Missing Reference",
    "pending_settlement": "Pending Settlement",
    "settlement_exception": "Settlement Exception",
    "refund_ready": "Refund Ready",
    "needs_reconciliation": "Needs Reconciliation",
    "needs_printing": "Needs Printing",
    "ready_to_pack": "Ready to Pack",
    "picked": "Picked",
    "ready": "Ready",
    "needs_resolution": "Needs Resolution",
    "completed": "Completed",
    "cancelled": "Cancelled",
    "returned": "Returned",
    "finance_refunds": "Refunds",
    "finance_review": "Finance Review",
    "in_progress": "In Progress",
    "needs_attention": "Needs Attention",
}

QUEUE_OWNER_ROLES = {
    "needs_reconciliation": ["CS", "OP lead"],
    "needs_printing": ["OP"],
    "ready_to_pack": ["OP"],
    "picked": ["QC"],
    "ready": ["Logistics"],
    "needs_resolution": ["CS", "OP lead", "Logistics lead"],
    "completed": ["OP", "Logistics", "CS"],
    "cancelled": ["CS", "Logistics lead", "Finance", "OP lead"],
    "returned": ["Logistics", "CS", "Finance"],
    "finance_refunds": ["Finance", "Finance lead"],
    "finance_review": ["Finance"],
    "finance_all": ["Finance"],
    "payment_mismatch": ["Finance"],
    "missing_reference": ["Finance"],
    "pending_settlement": ["Finance"],
    "settlement_exception": ["Finance"],
    "refund_ready": ["Finance lead"],
    "in_progress": ["Logistics"],
    "needs_attention": ["Logistics lead", "CS"],
}

QUEUE_ALLOWED_ACTIONS = {
    "needs_reconciliation": ["Retry source sync", "Fix mapping", "Escalate"],
    "needs_printing": ["Print slip", "Batch print"],
    "ready_to_pack": ["Pick and pack", "Mark picked"],
    "picked": ["QC pass", "Return for rework"],
    "ready": ["Assign provider", "Send pickup email", "Record handover"],
    "needs_resolution": ["Create/resolve case", "Send to finance"],
    "completed": ["View audit", "Customer follow-up"],
    "cancelled": ["View source reason", "Refund review", "Confirm no handover"],
    "returned": ["Review return", "Refund/exchange case"],
    "finance_refunds": ["Review refund status and evidence"],
    "finance_review": ["Review payment evidence", "Add finance note"],
    "finance_all": ["Review payment evidence"],
    "payment_mismatch": ["Investigate payment"],
    "missing_reference": ["Add missing reference"],
    "pending_settlement": ["Track settlement"],
    "settlement_exception": ["Resolve settlement"],
    "refund_ready": ["Initiate/approve refund"],
    "in_progress": ["Update provider status", "Record cost"],
    "needs_attention": ["Resolve delivery exception"],
}

ORDER_WORKSPACE_ROLE_CODES = frozenset(
    {
        "order_processor",
        "order_processing_lead",
        "qc_operator",
        "customer_service",
        "finance_officer",
        "finance_lead",
        "head_ops",
    }
)

LOGISTICS_WORKSPACE_ROLE_CODES = frozenset(
    {
        "logistics_coordinator",
        "logistics_tracker",
        "logistics_lead",
        "head_ops",
    }
)

OVERDUE_WORKSPACE_LABELS = {
    "order_processing": {
        "packing_overdue",
        "pickup_ready_overdue",
    },
    "logistics": {
        "dispatch_overdue",
        "delivery_completion_overdue",
        "customer_collection_overdue",
    },
}

OVERDUE_SUMMARY_LABELS = {
    "packing_overdue": "Packing overdue",
    "pickup_ready_overdue": "Pickup ready overdue",
    "customer_collection_overdue": "Customer collection overdue",
    "dispatch_overdue": "Dispatch overdue",
    "delivery_completion_overdue": "Delivery completion overdue",
}

CUSTOMER_COMM_EVENT_TYPES = frozenset({"pickup_ready_email_requested", "delivery_dispatch_notification_requested"})
CUSTOMER_COMM_EVENT_LABELS = {
    "pickup_ready_email_requested": "Pickup ready email",
    "delivery_dispatch_notification_requested": "Dispatch update email",
}
CUSTOMER_COMM_SUBJECTS = {
    "pickup_ready_email_requested": "Your order is ready for pickup",
    "delivery_dispatch_notification_requested": "Your order is on the way",
}

FINANCE_QUEUE_BUCKETS = [
    "finance_all",
    "finance_review",
    "payment_mismatch",
    "missing_reference",
    "pending_settlement",
    "settlement_exception",
    "refund_ready",
    "finance_refunds",
]

FULFILLMENT_FILTER_DEFINITIONS = (
    ("all", "All fulfillment"),
    ("locker", "Locker"),
    ("delivery", "Delivery"),
    ("pickup", "Pickup"),
)

SERVICE_LEVEL_FILTER_DEFINITIONS = (
    ("all", "All service levels"),
    ("same_day", "Same-day"),
    ("standard", "Standard"),
    ("extended", "Extended"),
)

ROUTE_FILTER_DEFINITIONS = (
    ("all", "All routes"),
    ("lekki_pickup", "Lekki pickup"),
    ("surulere_pickup", "Surulere pickup"),
    ("lekki_locker", "Lekki smart locker"),
    ("fez_locker", "FEZ locker"),
    ("lagos_mainland", "Mainland"),
    ("lagos_island", "Island"),
    ("interstate", "Interstate"),
)

FULFILLMENT_GROUP_LABELS = {
    "delivery": "Delivery",
    "pickup": "Pickup",
    "locker": "Locker",
}

DELIVERY_ZONE_LABELS = {
    "lagos_mainland": "Mainland",
    "lagos_island": "Island",
    "interstate": "Interstate",
    "international": "Interstate",
}

PICKUP_READINESS_POLICIES = frozenset({"immediate", "arrival_required", "deposit_required"})
PICKUP_AVAILABILITY_EVENT_TYPES = frozenset({"pickup_available", "pickup_arrived_at_location", "locker_deposited"})
OVERDUE_CANDIDATE_STATUSES = frozenset({"needs_printing", "ready_to_pack", "picked", "ready", "in_progress"})


@dataclass(frozen=True)
class ClassifiedOperation:
    bucket: str
    blocked_reason: str | None


@dataclass(frozen=True)
class OverdueState:
    reason_code: str
    label: str
    target_at: datetime


@dataclass(frozen=True)
class FulfillmentDisplayContext:
    method_code: str | None
    group_code: str
    group_label: str
    option_label: str | None
    delivery_area_label: str | None
    pickup_location_label: str | None
    destination_label: str | None


def _bucket_summary(key: str, count: int) -> QueueBucketSummary:
    return QueueBucketSummary(
        key=key,
        label=QUEUE_LABELS[key],
        count=count,
        is_visible=True,
        owner_roles=QUEUE_OWNER_ROLES.get(key, []),
        allowed_actions=QUEUE_ALLOWED_ACTIONS.get(key, []),
    )


def get_overview_queue_counts(db: Session, *, auth: AuthContext) -> dict[str, int]:
    order_counts: dict[str, int] = {}
    if can_access_orders_workspace(auth):
        order_counts = _count_bucket_clauses(db, {key: _order_bucket_clause(key) for key in _visible_order_buckets(auth)})

    delivery_counts: dict[str, int] = {}
    if can_access_logistics_workspace(auth):
        delivery_counts = _count_bucket_clauses(db, {key: _delivery_bucket_clause(key) for key in DELIVERY_QUEUE_BUCKETS})

    return {
        "ready_to_pack": order_counts.get("ready_to_pack", 0),
        "picked": order_counts.get("picked", 0),
        "ready": order_counts.get("ready", 0),
        "in_progress": delivery_counts.get("in_progress", 0),
        "needs_attention": delivery_counts.get("needs_attention", 0) + order_counts.get("needs_resolution", 0),
    }


def get_route_breakdown(db: Session, *, auth: AuthContext) -> dict:
    if not (can_access_orders_workspace(auth) or can_access_logistics_workspace(auth)):
        return {"total": 0, "items": []}
    keys = tuple(key for key, _ in ROUTE_FILTER_DEFINITIONS if key != "all")
    counts = _count_route_filters(db, [], keys=keys)
    return {
        "total": sum(counts.get(key, 0) for key in keys),
        "items": [FulfillmentFilterSummary(key=key, label=label, count=counts.get(key, 0)) for key, label in ROUTE_FILTER_DEFINITIONS if key in keys],
    }


def _latest_assignment_value(column):
    return (select(column).where(ProviderAssignment.order_operation_id == OrderOperation.id)
            .order_by(ProviderAssignment.assigned_at.desc()).limit(1).correlate(OrderOperation).scalar_subquery())


def queue_provider_filters(db: Session) -> list[dict]:
    return [{"key": "unassigned", "label": "Unassigned"}] + [
        {"key": p.provider_code, "label": p.provider_name} for p in list_providers(db)
    ]


def _operation_base_clauses(
    *,
    search: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    provider_filter: str | None = None,
) -> list:
    clauses: list = []
    if provider_filter:
        selected = {value.strip().lower() for value in provider_filter.split(",") if value.strip()}
        provider = _latest_assignment_value(ProviderAssignment.provider_code)
        choices = []
        if "unassigned" in selected:
            choices.append(provider.is_(None))
        selected.discard("unassigned")
        if selected:
            choices.append(provider.in_(selected))
        if choices:
            clauses.append(or_(*choices))
    normalized_search = (search or "").strip()
    if normalized_search:
        pattern = f"%{normalized_search}%"
        clauses.append(
            or_(
                OrderOperation.external_order_ref.ilike(pattern),
                OrderOperation.customer_name_snapshot.ilike(pattern),
                OrderOperation.route_code.ilike(pattern),
                OrderOperation.channel_code.ilike(pattern),
                _latest_assignment_value(ProviderAssignment.provider_reference).ilike(pattern),
            )
        )
    if date_from is not None:
        start_at = datetime(date_from.year, date_from.month, date_from.day, tzinfo=ZoneInfo("Africa/Lagos")).astimezone(UTC)
        clauses.append(OrderOperation.placed_at >= start_at)
    if date_to is not None:
        end_at = (
            datetime(date_to.year, date_to.month, date_to.day, tzinfo=ZoneInfo("Africa/Lagos")) + timedelta(days=1)
        ).astimezone(UTC)
        clauses.append(OrderOperation.placed_at < end_at)
    return clauses


def _open_resolution_exists_clause():
    return (
        select(ResolutionCase.id)
        .where(
            ResolutionCase.order_operation_id == OrderOperation.id,
            ResolutionCase.current_status.notin_(("closed", "rejected")),
        )
        .exists()
    )


def _commercial_clearance_clause():
    return or_(
        and_(OrderOperation.approved_zero_value_exception.is_(True), OrderOperation.order_total_amount == 0),
        and_(OrderOperation.is_actionable.is_(True), OrderOperation.payment_state == "cleared"),
    )


def _delivery_mapping_blocked_clause():
    return and_(
        OrderOperation.current_status == "needs_printing",
        or_(OrderOperation.service_level_code.is_(None), OrderOperation.service_level_code.notin_(("pickup", "locker"))),
        or_(
            OrderOperation.delivery_area_code.is_(None),
            OrderOperation.delivery_area_code == "",
            OrderOperation.state_code.is_(None),
            OrderOperation.state_code == "",
            OrderOperation.coverage_code.is_(None),
            OrderOperation.coverage_code == "",
        ),
        _commercial_clearance_clause(),
    )


def _order_bucket_clause(bucket: str):
    open_resolution = _open_resolution_exists_clause()
    no_open_resolution = not_(open_resolution)
    if bucket == "needs_reconciliation":
        return or_(OrderOperation.current_status == "needs_reconciliation", _delivery_mapping_blocked_clause())
    if bucket == "finance_review":
        return OrderOperation.current_status == "finance_review"
    if bucket == "needs_resolution":
        return and_(
            OrderOperation.current_status.notin_(("needs_reconciliation", "finance_review")),
            or_(OrderOperation.current_status.in_(("needs_resolution", "closed", "refunded_complete")), open_resolution),
        )
    if bucket == "completed":
        return OrderOperation.current_status.in_(("delivered", "pickup_completed"))
    if bucket == "cancelled":
        return OrderOperation.current_status == "cancelled_complete"
    if bucket == "returned":
        return and_(OrderOperation.current_status == "returned_complete", no_open_resolution)
    if bucket in {"picked", "ready", "ready_to_pack"}:
        return and_(OrderOperation.current_status == bucket, no_open_resolution)
    if bucket == "needs_printing":
        return and_(
            OrderOperation.current_status.notin_(
                (
                    "needs_reconciliation",
                    "finance_review",
                    "picked",
                    "ready",
                    "ready_to_pack",
                    "in_progress",
                    *DELIVERY_ATTENTION_STATUSES,
                )
            ),
            OrderOperation.current_status.notin_(tuple(TERMINAL_ORDER_STATUSES)),
            no_open_resolution,
            _commercial_clearance_clause(),
            not_(_delivery_mapping_blocked_clause()),
        )
    return OrderOperation.current_status == bucket


def _delivery_bucket_clause(bucket: str):
    if bucket == "ready":
        return OrderOperation.current_status == "ready"
    if bucket == "in_progress":
        return OrderOperation.current_status == "in_progress"
    if bucket == "needs_attention":
        return OrderOperation.current_status.in_(tuple(DELIVERY_ATTENTION_STATUSES))
    if bucket == "completed":
        return OrderOperation.current_status.in_(("delivered", "pickup_completed"))
    if bucket == "cancelled":
        return OrderOperation.current_status == "cancelled_complete"
    if bucket == "returned":
        return OrderOperation.current_status == "returned_complete"
    return OrderOperation.current_status == bucket


def _resolved_fulfillment_method_code(method_code: str | None, handover_mode: str | None) -> str:
    if method_code:
        return method_code
    if handover_mode == "pickup":
        return "store_pickup"
    if handover_mode == "provider_pickup":
        return "provider_pickup"
    return "provider_delivery"


def _operation_fulfillment_clauses(requested: tuple[str, ...]) -> list:
    if "all" in requested:
        return []
    clauses = []
    if "pickup" in requested:
        clauses.append(
            or_(
                FulfillmentRoute.provider_fulfillment_method_code.in_(("store_pickup", "provider_pickup")),
                and_(
                    FulfillmentRoute.provider_fulfillment_method_code.is_(None),
                    FulfillmentRoute.handover_mode.in_(("pickup", "provider_pickup")),
                ),
            )
        )
    if "locker" in requested:
        clauses.append(FulfillmentRoute.provider_fulfillment_method_code == "locker_pickup")
    if "delivery" in requested:
        clauses.append(
            or_(
                FulfillmentRoute.route_code.is_(None),
                and_(
                    FulfillmentRoute.provider_fulfillment_method_code.is_not(None),
                    FulfillmentRoute.provider_fulfillment_method_code.notin_(("store_pickup", "provider_pickup", "locker_pickup")),
                ),
                and_(
                    FulfillmentRoute.provider_fulfillment_method_code.is_(None),
                    or_(FulfillmentRoute.handover_mode.is_(None), FulfillmentRoute.handover_mode.notin_(("pickup", "provider_pickup"))),
                ),
            )
        )
    return [or_(*clauses)] if clauses else []


def _service_level_filter_clause_for_key(key: str):
    return OrderOperation.service_level_code.in_(compatible_service_level_codes(key))


def _operation_service_level_clauses(requested: tuple[str, ...]) -> list:
    if "all" in requested:
        return []
    return [or_(*(_service_level_filter_clause_for_key(key) for key in requested))]


def _operation_route_filter_clauses(requested: tuple[str, ...]) -> list:
    if "all" in requested:
        return []
    clauses = [_route_filter_clause_for_key(key) for key in requested]
    clauses = [clause for clause in clauses if clause is not None]
    return [or_(*clauses)] if clauses else []


def _operation_owner_filter_clauses(auth: AuthContext, owner_filter: str) -> list:
    if owner_filter == "all_work":
        return []
    actor = auth.email.casefold()
    return [
        or_(
            select(PrintBatch.id)
            .join(PrintBatchItem, PrintBatchItem.print_batch_id == PrintBatch.id)
            .where(PrintBatchItem.order_operation_id == OrderOperation.id, func.lower(PrintBatch.printed_by) == actor)
            .exists(),
            select(FulfillmentEvent.id)
            .where(FulfillmentEvent.order_operation_id == OrderOperation.id, func.lower(FulfillmentEvent.actor_ref) == actor)
            .exists(),
            select(QualityCheck.id)
            .where(QualityCheck.order_operation_id == OrderOperation.id, func.lower(QualityCheck.checked_by) == actor)
            .exists(),
            select(HandoverRecord.id)
            .where(HandoverRecord.order_operation_id == OrderOperation.id, func.lower(HandoverRecord.handed_over_by) == actor)
            .exists(),
        )
    ]


def _normalize_owner_filter(value: str | None) -> str:
    normalized = str(value or "all_work").strip().lower()
    if normalized not in {"all_work", "my_work"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="unknown owner filter")
    return normalized


def _pickup_location_clause(token: str):
    return and_(_route_text_clause(token), *_operation_fulfillment_clauses(("pickup",)))


def _route_text_clause(token: str):
    pattern = f"%{token.strip().lower()}%"
    return or_(
        func.lower(func.coalesce(OrderOperation.route_code, "")).like(pattern),
        func.lower(func.coalesce(OrderOperation.coverage_code, "")).like(pattern),
        func.lower(func.coalesce(OrderOperation.delivery_area_code, "")).like(pattern),
        func.lower(func.coalesce(OrderOperation.pickup_location_code, "")).like(pattern),
        func.lower(func.coalesce(OrderOperation.pickup_location_label, "")).like(pattern),
    )


def _route_filter_clause_for_key(key: str):
    if key == "lekki_pickup":
        return _pickup_location_clause("lekki")
    if key == "surulere_pickup":
        return _pickup_location_clause("surulere")
    if key == "lekki_locker":
        return and_(_route_text_clause("lekki"), *_operation_fulfillment_clauses(("locker",)))
    if key == "fez_locker":
        return and_(
            or_(_route_text_clause("fez"), _route_text_clause("abuja")),
            *_operation_fulfillment_clauses(("locker",)),
        )
    if key == "lagos_mainland":
        return _route_text_clause("mainland")
    if key == "lagos_island":
        return _route_text_clause("island")
    if key == "interstate":
        return or_(
            _route_text_clause("interstate"),
            and_(
                OrderOperation.state_code.is_not(None),
                func.lower(OrderOperation.state_code).notin_(("la", "lagos", "ng-la")),
            ),
        )
    return None


def _count_operations(db: Session, clauses: list, *, join_fulfillment_route: bool = False) -> int:
    stmt = select(func.count()).select_from(OrderOperation)
    if join_fulfillment_route:
        stmt = stmt.outerjoin(FulfillmentRoute, OrderOperation.route_code == FulfillmentRoute.route_code)
    if clauses:
        stmt = stmt.where(*clauses)
    return int(db.scalar(stmt) or 0)


def _count_bucket_clauses(db: Session, bucket_clauses: dict[str, object]) -> dict[str, int]:
    if not bucket_clauses:
        return {}
    expressions = [
        func.coalesce(func.sum(case((clause, 1), else_=0)), 0).label(key)
        for key, clause in bucket_clauses.items()
    ]
    row = db.execute(select(*expressions).select_from(OrderOperation)).mappings().one()
    return {key: int(row[key] or 0) for key in bucket_clauses}


def _list_operations_page(
    db: Session,
    clauses: list,
    *,
    limit: int,
    offset: int,
    join_fulfillment_route: bool = False,
    resolution_entry_first: bool = False,
) -> list[OrderOperation]:
    ordering = [OrderOperation.placed_at.desc().nullslast(), OrderOperation.latest_operational_event_at.desc(), OrderOperation.created_at.desc()]
    if resolution_entry_first:
        entered_at = select(func.max(FulfillmentEvent.occurred_at)).where(
            FulfillmentEvent.order_operation_id == OrderOperation.id,
            FulfillmentEvent.to_status == "needs_resolution",
            or_(FulfillmentEvent.from_status.is_(None), FulfillmentEvent.from_status != "needs_resolution"),
        ).correlate(OrderOperation).scalar_subquery()
        case_opened_at = select(func.max(ResolutionCase.created_at)).where(
            ResolutionCase.order_operation_id == OrderOperation.id,
            ResolutionCase.current_status.notin_(("closed", "rejected")),
        ).correlate(OrderOperation).scalar_subquery()
        # Some cases enter this queue without replacing the physical order state.
        # Use the later recorded entry/case creation, never routine activity time.
        entry_time = func.coalesce(case(
            (case_opened_at.is_(None), entered_at),
            (entered_at > case_opened_at, entered_at),
            else_=case_opened_at,
        ), OrderOperation.created_at)
        ordering = [entry_time.desc(), OrderOperation.created_at.desc(), OrderOperation.id.desc()]
    stmt = select(OrderOperation)
    if join_fulfillment_route:
        stmt = stmt.outerjoin(FulfillmentRoute, OrderOperation.route_code == FulfillmentRoute.route_code)
    return list(
        db.scalars(
            stmt.where(*clauses)
            .order_by(*ordering)
            .limit(limit)
            .offset(offset)
        )
    )


def _empty_fulfillment_counts() -> dict[str, int]:
    return {key: 0 for key, _ in FULFILLMENT_FILTER_DEFINITIONS}


def _empty_service_level_counts() -> dict[str, int]:
    return {key: 0 for key, _ in SERVICE_LEVEL_FILTER_DEFINITIONS}


def _empty_route_counts() -> dict[str, int]:
    return {key: 0 for key, _ in ROUTE_FILTER_DEFINITIONS}


def _count_fulfillment_filters(db: Session, clauses: list) -> dict[str, int]:
    counts = _empty_fulfillment_counts()
    rows = db.execute(
        select(
            FulfillmentRoute.provider_fulfillment_method_code,
            FulfillmentRoute.handover_mode,
            func.count(),
        )
        .select_from(OrderOperation)
        .outerjoin(FulfillmentRoute, OrderOperation.route_code == FulfillmentRoute.route_code)
        .where(*clauses)
        .group_by(FulfillmentRoute.provider_fulfillment_method_code, FulfillmentRoute.handover_mode)
    )
    for method_code, handover_mode, count in rows:
        group_code = _fulfillment_group_code(_resolved_fulfillment_method_code(method_code, handover_mode))
        counts["all"] += int(count)
        counts[group_code] = counts.get(group_code, 0) + int(count)
    return counts


def _count_service_level_filters(db: Session, clauses: list) -> dict[str, int]:
    keys = [key for key, _ in SERVICE_LEVEL_FILTER_DEFINITIONS if key != "all"]
    stmt = select(
        func.count(OrderOperation.id).label("all"),
        *(func.coalesce(func.sum(case((_service_level_filter_clause_for_key(key), 1), else_=0)), 0).label(key) for key in keys),
    ).select_from(OrderOperation).where(*clauses)
    row = db.execute(stmt).mappings().one()
    return {key: int(row[key] or 0) for key in ["all", *keys]}


def _count_route_filters(db: Session, clauses: list, *, keys: tuple[str, ...] | None = None) -> dict[str, int]:
    counts = _empty_route_counts()
    selected_keys = keys or tuple(key for key, _ in ROUTE_FILTER_DEFINITIONS if key != "all")
    expressions = [func.count(OrderOperation.id).label("all")]
    expressions.extend(
        func.coalesce(func.sum(case((_route_filter_clause_for_key(key), 1), else_=0)), 0).label(key)
        for key in selected_keys
    )
    stmt = (
        select(*expressions)
        .select_from(OrderOperation)
        .outerjoin(FulfillmentRoute, OrderOperation.route_code == FulfillmentRoute.route_code)
    )
    if clauses:
        stmt = stmt.where(*clauses)
    row = db.execute(stmt).mappings().one()
    counts["all"] = int(row["all"] or 0)
    for key in selected_keys:
        counts[key] = int(row[key] or 0)
    return counts


def list_orders_queue(
    db: Session,
    *,
    auth: AuthContext,
    bucket: str,
    search: str | None = None,
    fulfillment: str | None = None,
    service_level: str | None = None,
    route_filter: str | None = None,
    provider_filter: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    owner_filter: str = "all_work",
    limit: int = 100,
    offset: int = 0,
) -> tuple[
    list[QueueBucketSummary],
    list[OrderQueueItem],
    int,
    list[FulfillmentFilterSummary],
    list[FulfillmentFilterSummary],
    list[FulfillmentFilterSummary],
]:
    if bucket in FINANCE_QUEUE_BUCKETS:
        return list_finance_orders_queue(
            db,
            auth=auth,
            bucket=bucket,
            search=search,
            fulfillment=fulfillment,
            service_level=service_level,
            route_filter=route_filter,
            provider_filter=provider_filter,
            date_from=date_from,
            date_to=date_to,
            owner_filter=owner_filter,
            limit=limit,
            offset=offset,
        )
    if bucket not in ORDER_QUEUE_BUCKETS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown queue bucket")
    if not can_access_orders_workspace(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    normalized_fulfillment = _normalize_fulfillment_filter(fulfillment)
    normalized_service_level = _normalize_service_level_filter(service_level)
    normalized_route_filter = _normalize_route_filter(route_filter)
    normalized_owner_filter = _normalize_owner_filter(owner_filter)
    visible_buckets = _visible_order_buckets(auth)
    base_clauses = [
        *_operation_base_clauses(search=search, date_from=date_from, date_to=date_to, provider_filter=provider_filter),
        *_operation_owner_filter_clauses(auth, normalized_owner_filter),
    ]
    counts = {
        key: _count_operations(db, [*base_clauses, _order_bucket_clause(key)])
        for key in visible_buckets
    }

    bucket_clauses = [*base_clauses, _order_bucket_clause(bucket)]
    fulfillment_counts = _count_fulfillment_filters(db, bucket_clauses) if bucket in visible_buckets else _empty_fulfillment_counts()
    service_level_counts = _count_service_level_filters(db, bucket_clauses) if bucket in visible_buckets else _empty_service_level_counts()
    route_counts = _count_route_filters(db, bucket_clauses) if bucket in visible_buckets else _empty_route_counts()
    fulfillment_clauses = _operation_fulfillment_clauses(normalized_fulfillment)
    route_clauses = _operation_route_filter_clauses(normalized_route_filter)
    filtered_clauses = [
        *bucket_clauses,
        *fulfillment_clauses,
        *_operation_service_level_clauses(normalized_service_level),
        *route_clauses,
    ]
    join_fulfillment_route = bool(fulfillment_clauses or route_clauses)
    total = _count_operations(db, filtered_clauses, join_fulfillment_route=join_fulfillment_route) if bucket in visible_buckets else 0
    operations = (
        _list_operations_page(db, filtered_clauses, limit=limit, offset=offset, join_fulfillment_route=join_fulfillment_route,
                              resolution_entry_first=bucket == "needs_resolution")
        if bucket in visible_buckets
        else []
    )
    contexts = list_contexts_for_operations(db, operations)
    route_cache: dict[str, FulfillmentRoute | None] = {}
    area_cache: dict[tuple[str, str], DeliveryArea | None] = {}
    items: list[OrderQueueItem] = []
    for operation in operations:
        context = contexts[operation.id]
        classified = classify_order_bucket(context)
        fulfillment_display = _build_fulfillment_display_context(
            db,
            context.operation,
            route_cache=route_cache,
            area_cache=area_cache,
        )
        items.append(_build_queue_item(db, context, classified, fulfillment_display=fulfillment_display))

    summaries = [_bucket_summary(key, counts.get(key, 0)) for key in visible_buckets]
    return (
        summaries,
        items,
        total,
        _build_fulfillment_filter_summaries(fulfillment_counts),
        _build_service_level_filter_summaries(service_level_counts),
        _build_route_filter_summaries(route_counts),
    )


def list_finance_orders_queue(
    db: Session,
    *,
    auth: AuthContext,
    bucket: str,
    search: str | None = None,
    fulfillment: str | None = None,
    service_level: str | None = None,
    route_filter: str | None = None,
    provider_filter: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    owner_filter: str = "all_work",
    limit: int = 100,
    offset: int = 0,
) -> tuple[
    list[QueueBucketSummary],
    list[OrderQueueItem],
    int,
    list[FulfillmentFilterSummary],
    list[FulfillmentFilterSummary],
    list[FulfillmentFilterSummary],
]:
    if bucket not in FINANCE_QUEUE_BUCKETS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown queue bucket")
    if not _can_view_finance_lane(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if bucket == "finance_refunds" and not can_review_refunds(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Finance refund review permission required")

    normalized_owner_filter = _normalize_owner_filter(owner_filter)
    owner_clauses = _operation_owner_filter_clauses(auth, normalized_owner_filter)
    base_clauses = [
        *_operation_base_clauses(search=search, date_from=date_from, date_to=date_to, provider_filter=provider_filter),
        *owner_clauses,
    ]
    operations = list(db.scalars(select(OrderOperation).where(*base_clauses)
        .order_by(OrderOperation.latest_operational_event_at.desc(), OrderOperation.created_at.desc())))
    route_keys_by_id = _route_filter_keys_by_id(db, base_clauses) if operations else {}
    contexts = list_contexts_for_operations(db, operations)
    normalized_fulfillment = _normalize_fulfillment_filter(fulfillment)
    normalized_service_level = _normalize_service_level_filter(service_level)
    normalized_route_filter = _normalize_route_filter(route_filter)

    counts = {"finance_all": 0, "finance_review": 0}
    for key in FINANCE_QUEUE_BUCKETS[2:]:
        counts[key] = 0
    fulfillment_counts = {key: 0 for key, _ in FULFILLMENT_FILTER_DEFINITIONS}
    service_level_counts = {key: 0 for key, _ in SERVICE_LEVEL_FILTER_DEFINITIONS}
    route_counts = {key: 0 for key, _ in ROUTE_FILTER_DEFINITIONS}
    items: list[OrderQueueItem] = []
    total = 0
    route_cache: dict[str, FulfillmentRoute | None] = {}
    area_cache: dict[tuple[str, str], DeliveryArea | None] = {}
    for operation in operations:
        context = contexts[operation.id]
        classified = classify_order_bucket(context)
        counts["finance_all"] += 1
        if _include_in_finance_bucket(context, classified, "finance_review"):
            counts["finance_review"] += 1
        for finance_bucket in FINANCE_QUEUE_BUCKETS[2:]:
            if _matches_finance_bucket(context, classified, finance_bucket):
                counts[finance_bucket] += 1
        if not _include_in_finance_bucket(context, classified, bucket):
            continue
        fulfillment_display = _build_fulfillment_display_context(
            db,
            context.operation,
            route_cache=route_cache,
            area_cache=area_cache,
        )
        fulfillment_counts["all"] += 1
        fulfillment_counts[fulfillment_display.group_code] = fulfillment_counts.get(fulfillment_display.group_code, 0) + 1
        if not _matches_fulfillment_filter(fulfillment_display.group_code, normalized_fulfillment):
            continue
        service_level_counts["all"] += 1
        service_level_key = _service_level_filter_key(operation.service_level_code)
        if service_level_key:
            service_level_counts[service_level_key] = service_level_counts.get(service_level_key, 0) + 1
        if not _matches_service_level_filter(operation.service_level_code, normalized_service_level):
            continue
        route_keys = route_keys_by_id[operation.id]
        route_counts["all"] += 1
        for route_key in route_keys:
            route_counts[route_key] = route_counts.get(route_key, 0) + 1
        if not _matches_route_filter(route_keys, normalized_route_filter):
            continue
        total += 1
        if total <= offset or len(items) >= limit:
            continue
        items.append(_build_queue_item(db, context, classified, fulfillment_display=fulfillment_display))

    summaries = [_bucket_summary(key, counts[key]) for key in FINANCE_QUEUE_BUCKETS
                 if key != "finance_refunds" or can_review_refunds(auth)]
    return (
        summaries,
        items,
        total,
        _build_fulfillment_filter_summaries(fulfillment_counts),
        _build_service_level_filter_summaries(service_level_counts),
        _build_route_filter_summaries(route_counts),
    )


def list_deliveries_queue(
    db: Session,
    *,
    auth: AuthContext,
    bucket: str,
    search: str | None = None,
    fulfillment: str | None = None,
    service_level: str | None = None,
    route_filter: str | None = None,
    provider_filter: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    owner_filter: str = "all_work",
    limit: int = 100,
    offset: int = 0,
) -> tuple[
    list[QueueBucketSummary],
    list[OrderQueueItem],
    int,
    list[FulfillmentFilterSummary],
    list[FulfillmentFilterSummary],
    list[FulfillmentFilterSummary],
]:
    if bucket not in DELIVERY_QUEUE_BUCKETS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown delivery bucket")
    if not can_access_logistics_workspace(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    normalized_fulfillment = _normalize_fulfillment_filter(fulfillment)
    normalized_service_level = _normalize_service_level_filter(service_level)
    normalized_route_filter = _normalize_route_filter(route_filter)
    normalized_owner_filter = _normalize_owner_filter(owner_filter)
    base_clauses = [
        *_operation_base_clauses(search=search, date_from=date_from, date_to=date_to, provider_filter=provider_filter),
        *_operation_owner_filter_clauses(auth, normalized_owner_filter),
    ]
    counts = {
        key: _count_operations(db, [*base_clauses, _delivery_bucket_clause(key)])
        for key in DELIVERY_QUEUE_BUCKETS
    }
    bucket_clauses = [*base_clauses, _delivery_bucket_clause(bucket)]
    fulfillment_counts = _count_fulfillment_filters(db, bucket_clauses)
    service_level_counts = _count_service_level_filters(db, bucket_clauses)
    route_counts = _count_route_filters(db, bucket_clauses)
    fulfillment_clauses = _operation_fulfillment_clauses(normalized_fulfillment)
    route_clauses = _operation_route_filter_clauses(normalized_route_filter)
    filtered_clauses = [
        *bucket_clauses,
        *fulfillment_clauses,
        *_operation_service_level_clauses(normalized_service_level),
        *route_clauses,
    ]
    join_fulfillment_route = bool(fulfillment_clauses or route_clauses)
    total = _count_operations(db, filtered_clauses, join_fulfillment_route=join_fulfillment_route)
    operations = _list_operations_page(db, filtered_clauses, limit=limit, offset=offset, join_fulfillment_route=join_fulfillment_route)
    contexts = list_contexts_for_operations(db, operations)
    route_cache: dict[str, FulfillmentRoute | None] = {}
    area_cache: dict[tuple[str, str], DeliveryArea | None] = {}
    items: list[OrderQueueItem] = []
    for operation in operations:
        context = contexts[operation.id]
        classified = classify_delivery_bucket(context)
        if classified is None:
            continue
        fulfillment_display = _build_fulfillment_display_context(
            db,
            context.operation,
            route_cache=route_cache,
            area_cache=area_cache,
        )
        items.append(_build_queue_item(db, context, classified, fulfillment_display=fulfillment_display))
    summaries = [_bucket_summary(key, counts[key]) for key in DELIVERY_QUEUE_BUCKETS]
    return (
        summaries,
        items,
        total,
        _build_fulfillment_filter_summaries(fulfillment_counts),
        _build_service_level_filter_summaries(service_level_counts),
        _build_route_filter_summaries(route_counts),
    )


def list_provider_workspace_orders(db: Session, *, auth: AuthContext) -> ProviderWorkspaceOrdersResponse:
    if not auth.provider_code:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="provider account is not linked")

    operations = list_order_operations(db)
    contexts = list_contexts_for_operations(db, operations)
    items: list[ProviderWorkspaceOrderResponse] = []
    for operation in operations:
        context = contexts[operation.id]
        if not context.assignments or not context.handovers:
            continue
        latest_assignment = context.assignments[0]
        if latest_assignment.provider_code != auth.provider_code:
            continue
        classified = classify_delivery_bucket(context)
        recent_completion = operation.current_status == "delivered" and _as_utc(operation.latest_operational_event_at) >= datetime.now(UTC) - timedelta(days=30)
        if classified is None or (classified.bucket not in {"in_progress", "needs_attention"} and not recent_completion):
            continue
        destination_bits = [context.operation.delivery_area_code, context.operation.state_code]
        destination_label = " · ".join(bit for bit in destination_bits if bit) or context.operation.route_code
        items.append(
            ProviderWorkspaceOrderResponse(
                id=context.operation.id,
                external_order_ref=context.operation.external_order_ref,
                customer_name=context.operation.customer_name_snapshot,
                destination_label=destination_label,
                current_status=context.operation.current_status,
                latest_provider_code=latest_assignment.provider_code,
                provider_assignment_id=latest_assignment.id,
                attempt_number=operation.attempt_number,
                provider_instruction=latest_assignment.note,
                actual_delivery_cost_amount=latest_assignment.actual_delivery_cost_amount,
            )
        )
    return ProviderWorkspaceOrdersResponse(items=items)


def submit_provider_workspace_update(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    provider_status_code: str,
    delivery_fee_amount: Decimal | None,
    note: str | None,
    expected_assignment_id: UUID | None = None,
) -> UUID:
    context = _require_operation_context(db, order_operation_id, lock=True)
    if not auth.provider_code:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="provider account is not linked")
    assignment = next((candidate for candidate in context.assignments if candidate.provider_code == auth.provider_code), None)
    if assignment is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="order is not assigned to this provider")
    if (expected_assignment_id is not None and expected_assignment_id != assignment.id) or (context.operation.attempt_started_at is not None and expected_assignment_id is None):
        raise HTTPException(409, "The delivery attempt changed. Refresh before sending this status.")
    if not context.handovers:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="handover must be recorded before provider updates")

    normalized_status = provider_status_code.strip().lower()
    status_map = {
        "delivered": "delivered",
        "customer_unavailable": "delivery_exception",
        "returned": "delivery_exception",
    }
    mapped_internal_status = status_map.get(normalized_status)
    if mapped_internal_status is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="unsupported provider status")

    return add_provider_status_update(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        provider_code=auth.provider_code,
        provider_assignment_id=assignment.id,
        update_source_type="provider_workspace",
        provider_status_code=normalized_status,
        mapped_internal_status=mapped_internal_status,
        submitted_by_ref=auth.email,
        submitted_by_display=auth.name,
        status_note=note,
        actual_delivery_cost_amount=delivery_fee_amount,
    )


def lookup_pickup_workspace_order(db: Session, *, order_reference: str) -> PickupWorkspaceLookupResponse:
    normalized = order_reference.strip()
    if not normalized:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="order reference is required")
    operation = db.query(OrderOperation).filter(OrderOperation.external_order_ref == normalized).first()
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="pickup order not found")
    context = _require_operation_context(db, operation.id)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    _require_pickup_order(context.operation, route)
    events = current_events(context.operation, list_fulfillment_events(db, context.operation.id))
    pickup_completed_event = next(
        (event for event in events if event.event_type in {"pickup_completed", "pickup_collected"}),
        None,
    )
    if context.operation.current_status != "pickup_completed":
        _require_pickup_available(context.operation, route, db)
    availability_state = "collected" if context.operation.current_status == "pickup_completed" else _pickup_availability_state(context.operation, route, events)
    return PickupWorkspaceLookupResponse(
        attempt_number=context.operation.attempt_number,
        id=context.operation.id,
        external_order_ref=context.operation.external_order_ref,
        customer_name=context.operation.customer_name_snapshot,
        pickup_location_code=_pickup_location_code(context.operation, route),
        pickup_location_label=_pickup_location_label(context.operation, route),
        pickup_readiness_policy=_pickup_readiness_policy(context.operation, route),
        pickup_availability_state=availability_state,
        item_count=sum(line.quantity_ordered for line in context.lines),
        current_status=context.operation.current_status,
        pickup_completed_at=pickup_completed_event.occurred_at if pickup_completed_event else None,
        pickup_completed_by=pickup_completed_event.actor_ref if pickup_completed_event else None,
        pickup_completion_note=pickup_completed_event.note if pickup_completed_event else None,
    )


def get_overdue_summary(db: Session, *, auth: AuthContext) -> dict:
    operations = list(
        db.scalars(
            select(OrderOperation)
            .where(OrderOperation.current_status.in_(tuple(OVERDUE_CANDIDATE_STATUSES)))
            .order_by(OrderOperation.latest_operational_event_at.desc(), OrderOperation.created_at.desc())
        )
    )
    contexts = list_contexts_for_operations(db, operations)
    scope = _overdue_workspace_scope(auth)
    allowed_reason_codes = None if scope == "system" else OVERDUE_WORKSPACE_LABELS[scope]
    counts: dict[str, dict[str, int | str]] = {}
    same_day_policy_cache: dict[str, SameDayEligibilityPolicy | None] = {}

    for operation in operations:
        context = contexts[operation.id]
        overdue = _compute_overdue_state(db, context, same_day_policy_cache=same_day_policy_cache)
        if overdue is None:
            continue
        if allowed_reason_codes is not None and overdue.reason_code not in allowed_reason_codes:
            continue
        row = counts.setdefault(
            overdue.reason_code,
            {
                "reason_code": overdue.reason_code,
                "label": OVERDUE_SUMMARY_LABELS.get(overdue.reason_code, overdue.label),
                "count": 0,
            },
        )
        row["count"] = int(row["count"]) + 1

    items = sorted(counts.values(), key=lambda row: (str(row["label"]), str(row["reason_code"])))
    return {
        "scope": scope,
        "total": sum(int(row["count"]) for row in items),
        "items": items,
    }


def _fulfilment_status(db, context, events):
    current = context.operation.current_status
    if current in LEGACY_OUTCOMES:
        return "outcome_needs_review"
    if current != "needs_resolution":
        return current
    for event in sorted(events, key=lambda row: row.occurred_at, reverse=True):
        if event.to_status == "needs_resolution" and event.from_status and event.from_status not in LEGACY_OUTCOMES | {"needs_resolution", "finance_review"}:
            return event.from_status
    return "outcome_needs_review"


def _resolution_history(db, context):
    events = list_resolution_events(db, context.operation.id)
    case_ids = [case.id for case in context.resolutions]
    items = list(db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id.in_(case_ids)))) if case_ids else []
    history = []
    for case in context.resolutions:
        decision = case.decision_json or {}
        original_lines = {line.get("sku"): line for line in decision.get("original_lines", [])}
        current_lines = {line.id: line for line in context.lines}
        choices = {choice.get("resolution_item_id"): choice for choice in decision.get("items", [])}
        replacements = {line.get("external_line_ref"): line for line in decision.get("final_lines", [])}
        history_items = []
        for item in items:
            if item.resolution_case_id != case.id:
                continue
            choice = choices.get(str(item.id), {})
            original = original_lines.get(item.sku_snapshot, {})
            current = current_lines.get(item.order_operation_line_id)
            replacement = choice.get("replacement") or {}
            replacement_line = replacements.get("resolution:" + str(item.id), {})
            original_amount = choice.get("original_amount")
            if original_amount is None:
                total = original.get("line_total_amount") if original else current.line_total_amount if current else None
                quantity = original.get("quantity_ordered") if original else current.quantity_ordered if current else None
                if total is not None and quantity:
                    original_amount = str((Decimal(str(total)) * item.quantity_requested / quantity).quantize(Decimal(".01")))
            history_items.append({"sku": item.sku_snapshot,
                "name": original.get("product_name_snapshot") or (current.product_name_snapshot if current else item.sku_snapshot),
                "quantity": item.quantity_requested, "outcome": item.requested_outcome,
                "original_amount": original_amount, "replacement_sku": item.replacement_sku_snapshot,
                "replacement_name": replacement.get("name"), "replacement_amount": replacement_line.get("line_total_amount")})
        # Reuse the financial authority, restricted to this case, rather than an order-wide refund label.
        case_refund = refund_summary(replace(context, resolutions=[case]))
        history.append({"id": str(case.id), "type": case.resolution_type, "status": case.current_status,
            "problem": case.request_reason_note or case.request_reason_code,
            "reported_by": case.requested_by_actor_ref or case.request_source,
            "created_at": case.created_at.isoformat(), "outcome": case.customer_visible_outcome,
            "customer_decision": decision.get("outcome"), "customer_confirmed": decision.get("customer_confirmed", False),
            "contact_channel": decision.get("contact_channel"), "decision_by": decision.get("recorded_by"),
            "decision_at": decision.get("recorded_at"), "refund_due": decision.get("refund_due"),
            "refund_confirmed_amount": case_refund["confirmed_amount"], "resume_status": decision.get("return_status"),
            "additional_payment_due": decision.get("additional_payment_due"),
            "additional_payment_confirmed_amount":case_refund["additional_payment"]["confirmed_amount"],
            "local_test_adapter": get_settings().resolution_test_adapter_allowed,
            "approved_by": case.approved_by_actor_ref,
            "approved_at": case.approved_at.isoformat() if case.approved_at else None,
            "items": history_items,
            "actions": [{"id": str(effect.id), "type": effect.effect_type, "status": effect.effect_status}
                for effect in context.resolution_effects if effect.resolution_case_id == case.id],
            "events": [{"type": event.event_type, "note": event.event_note, "actor": event.actor_ref,
                "at": event.created_at.isoformat()} for event in reversed(events) if event.resolution_case_id == case.id
                and event.event_type != "shortage_intake_received"]})
    return history


def get_order_detail(db: Session, order_operation_id: UUID) -> OrderDetailResponse:
    from app.services.notification_handoff import list_notification_handoffs
    from app.services.logistics_records import can_receive_return
    from app.services.woo_fulfillment_sync import sync_summary
    from app.services.shopify_fulfillment_sync import sync_summary as shopify_sync_summary
    context = get_order_operation_context(db, order_operation_id)
    if context is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    operation = context.operation
    route = db.get(FulfillmentRoute, operation.route_code)
    area = _get_delivery_area_cached(
        db,
        operation.storefront_code,
        operation.delivery_area_code,
        area_cache={},
    )
    fulfillment_display = _build_fulfillment_display_context(
        db,
        operation,
        route_cache={operation.route_code: route},
        area_cache={(operation.storefront_code, operation.delivery_area_code): area} if operation.delivery_area_code else {},
    )
    fulfillment_method_code = _resolve_required_fulfillment_method_code(route)
    pickup_events = list_fulfillment_events(db, operation.id)
    pickup_availability_state = _pickup_availability_state(operation, route, pickup_events)
    pickup_readiness_policy = _pickup_readiness_policy(operation, route) if _is_pickup_fulfillment_method(fulfillment_method_code) else None
    pickup_available = pickup_availability_state == "available"
    return OrderDetailResponse(
        attempt_number=operation.attempt_number,
        id=operation.id,
        external_order_ref=operation.external_order_ref,
        storefront_code=operation.storefront_code,
        channel_code=operation.channel_code,
        route_code=operation.route_code,
        route_name=route.route_name if route else None,
        fulfillment_method_code=fulfillment_method_code,
        service_level_code=operation.service_level_code,
        coverage_code=operation.coverage_code,
        delivery_area_code=operation.delivery_area_code,
        delivery_area_label=fulfillment_display.delivery_area_label,
        state_code=operation.state_code,
        pickup_location_code=_pickup_location_code(operation, route) if _is_pickup_fulfillment_method(fulfillment_method_code) else None,
        pickup_location_label=fulfillment_display.pickup_location_label,
        pickup_readiness_policy=pickup_readiness_policy,
        pickup_availability_state=pickup_availability_state,
        pickup_available=pickup_available,
        fulfillment_label=fulfillment_display.group_label,
        fulfillment_option_label=fulfillment_display.option_label,
        destination_label=fulfillment_display.destination_label,
        delivery_address_label=_format_delivery_address_label(operation),
        delivery_address_line_1=operation.delivery_address_line_1,
        delivery_address_line_2=operation.delivery_address_line_2,
        delivery_city=operation.delivery_city,
        delivery_state=operation.delivery_state,
        delivery_postcode=operation.delivery_postcode,
        delivery_country=operation.delivery_country,
        same_day_policy_version_used=operation.same_day_policy_version_used,
        current_status=operation.current_status,
        payment_state=operation.payment_state,
        refund_summary=refund_summary(context),
        print_block_reason=print_block_reason(context),
        fulfilment_status=_fulfilment_status(db, context, pickup_events),
        fulfilment_on_hold=operation.current_status not in {"delivered", "pickup_completed", "cancelled_complete", "returned_complete"}
            and (any(row.current_status not in {"closed", "rejected"} for row in context.resolutions)
                 or operation.current_status in LEGACY_OUTCOMES | {"needs_resolution"}),
        resolution_history=_resolution_history(db, context),
        customer_name_snapshot=operation.customer_name_snapshot,
        customer_ref=operation.customer_ref,
        currency_code=operation.currency_code,
        order_total_amount=operation.order_total_amount,
        checkout_delivery_charge_amount=operation.checkout_delivery_charge_amount,
        source_charge_breakdown=operation.source_charge_breakdown,
        reconciliation_block_reasons=operation.reconciliation_block_reasons or [],
        approved_zero_value_exception=operation.approved_zero_value_exception,
        zero_value_exception_reason_code=operation.zero_value_exception_reason_code,
        zero_value_exception_note=operation.zero_value_exception_note,
        zero_value_exception_approved_by=operation.zero_value_exception_approved_by,
        zero_value_exception_approved_at=operation.zero_value_exception_approved_at,
        odoo_sale_order_ref=operation.odoo_sale_order_ref,
        odoo_delivery_ref=operation.odoo_delivery_ref,
        placed_at=operation.placed_at,
        created_at=operation.created_at,
        is_actionable=operation.is_actionable,
        lines=[
            OrderLineResponse(
                id=line.id,
                sku=line.sku,
                product_name_snapshot=line.product_name_snapshot,
                variant_name_snapshot=line.variant_name_snapshot,
                quantity_ordered=line.quantity_ordered,
                line_total_amount=line.line_total_amount,
            )
            for line in context.lines
        ],
        assignments=[
            AssignmentResponse(
                id=row.id,
                provider_code=row.provider_code,
                provider_name=(db.get(Provider, row.provider_code).provider_name if db.get(Provider, row.provider_code) else None),
                provider_mode=row.provider_mode,
                assignment_status=row.assignment_status,
                provider_reference=row.provider_reference,
                estimated_delivery_cost_amount=row.estimated_delivery_cost_amount,
                actual_delivery_cost_amount=row.actual_delivery_cost_amount,
                assigned_at=row.assigned_at,
                note=row.note,
            )
            for row in context.assignments
        ],
        resolutions=[
            ResolutionCaseResponse(
                id=row.id,
                resolution_type=row.resolution_type,
                current_status=row.current_status,
                request_channel=row.request_channel,
                request_source=row.request_source,
                request_reason_code=row.request_reason_code,
                request_reason_note=row.request_reason_note,
                financial_effect_mode=row.financial_effect_mode,
                created_at=row.created_at,
            )
            for row in context.resolutions
        ],
        payment_snapshots=[
            PaymentSnapshotResponse(
                id=row.id,
                payment_provider_code=row.payment_provider_code,
                payment_method_code=row.payment_method_code,
                provider_transaction_ref=row.provider_transaction_ref,
                amount_captured=row.amount_captured,
                currency_code=row.currency_code,
                payment_status=row.payment_status,
                verification_status=row.verification_status,
                settlement_status=_derive_settlement_status(row),
                verified_at=row.verified_at,
            )
            for row in context.payment_snapshots
        ],
        provider_order_submissions=[
            ProviderOrderSubmissionResponse(
                id=row.id,
                provider_code=row.provider_code,
                provider_location_id=row.provider_location_id,
                provider_reference=row.provider_reference,
                submission_status=row.submission_status,
                attempt_count=row.attempt_count,
                failure_reason=row.failure_reason,
                submitted_by=row.submitted_by,
                submitted_at=row.submitted_at,
                last_attempted_at=row.last_attempted_at,
            )
            for row in context.provider_order_submissions
        ],
        print_batch_ids=context.print_batch_ids,
        notification_handoffs=list_notification_handoffs(db, operation.id),
        can_receive_return=can_receive_return(context),
        woo_fulfillment_sync=sync_summary(db, operation.id),
        shopify_fulfillment_sync=shopify_sync_summary(db, operation.id),
        feedback=get_order_feedback_summary(db, order_operation_id=operation.id),
    )


def list_delivery_assignment_options(db: Session, *, order_operation_id: UUID, matching_only: bool = False) -> DeliveryAssignmentOptionsResponse:
    context = _require_operation_context(db, order_operation_id)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    required_fulfillment_method_code = _resolve_required_fulfillment_method_code(route)
    required_service_code = context.operation.service_level_code
    required_coverage_code = context.operation.coverage_code
    items: list[DeliveryAssignmentOptionResponse] = []
    if required_fulfillment_method_code == "store_pickup":
        return DeliveryAssignmentOptionsResponse(
            order_operation_id=context.operation.id,
            route_code=context.operation.route_code,
            required_fulfillment_method_code=required_fulfillment_method_code,
            required_service_code=required_service_code,
            required_coverage_code=required_coverage_code,
            items=[],
        )
    for provider in list_providers(db):
        is_supported, _ = provider_supports_assignment(
            provider,
            required_fulfillment_method_code=required_fulfillment_method_code,
            required_service_code=required_service_code,
            required_coverage_code=required_coverage_code,
            matching_only=matching_only,
        )
        if not is_supported:
            continue
        items.append(
            DeliveryAssignmentOptionResponse(
                provider_code=provider.provider_code,
                provider_name=provider.provider_name,
                provider_mode=provider.provider_mode,
                fulfillment_method_codes=list(provider.fulfillment_method_codes or []),
                service_codes=list(provider.service_codes or []),
                coverage_codes=list(provider.coverage_codes or []),
                default_cost_policy=provider.default_cost_policy,
                supports_api=provider.supports_api,
                requires_manual_update=provider.requires_manual_update,
                integration_enabled=provider.integration_enabled,
                matches_order=provider_supports_assignment(
                    provider, required_fulfillment_method_code=required_fulfillment_method_code,
                    required_service_code=required_service_code, required_coverage_code=required_coverage_code,
                    matching_only=True,
                )[0],
            )
        )
    return DeliveryAssignmentOptionsResponse(
        order_operation_id=context.operation.id,
        route_code=context.operation.route_code,
        required_fulfillment_method_code=required_fulfillment_method_code,
        required_service_code=required_service_code,
        required_coverage_code=required_coverage_code,
        items=items,
    )


def list_delivery_mapping_options(db: Session, *, order_operation_id: UUID) -> DeliveryMappingOptionsResponse:
    context = _require_operation_context(db, order_operation_id)
    operation = context.operation
    areas = delivery_areas_for_source(db, operation.storefront_code)
    state_areas = [area for area in areas if area.state_code == operation.state_code]
    areas = sorted(state_areas or areas, key=lambda area: (area.state_code, area.city_label, area.delivery_area_code))
    return DeliveryMappingOptionsResponse(
        order_operation_id=operation.id,
        current_delivery_area_code=operation.delivery_area_code,
        current_state_code=operation.state_code,
        current_coverage_code=operation.coverage_code,
        items=[
            DeliveryMappingOptionResponse(
                delivery_area_code=area.delivery_area_code,
                delivery_area_label=area.city_label,
                state_code=area.state_code,
                coverage_code=_infer_coverage_code_from_area(area),
                coverage_label=_coverage_label(_infer_coverage_code_from_area(area)),
            )
            for area in areas
            if _infer_coverage_code_from_area(area)
        ],
    )


def update_order_delivery_mapping(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    delivery_area_code: str,
    coverage_code: str,
    note: str | None = None,
) -> None:
    context = _require_operation_context(db, order_operation_id)
    operation = context.operation
    route = db.get(FulfillmentRoute, operation.route_code)
    if _fulfillment_group_code(_resolve_required_fulfillment_method_code(route)) != "delivery":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="delivery mapping only applies to delivery orders")

    normalized_area_code = str(delivery_area_code or "").strip()
    normalized_coverage_code = str(coverage_code or "").strip()
    if not normalized_area_code or not normalized_coverage_code:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="delivery area code and coverage code are required")

    area = next((area for area in delivery_areas_for_source(db, operation.storefront_code)
                 if area.delivery_area_code == normalized_area_code), None)
    if area is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="delivery area code is not active for this storefront")

    expected_coverage_code = _infer_coverage_code_from_area(area)
    if not expected_coverage_code or normalized_coverage_code != expected_coverage_code:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="coverage code does not match the selected delivery area")

    previous_status = operation.current_status
    operation.delivery_area_code = area.delivery_area_code
    operation.state_code = area.state_code
    operation.coverage_code = expected_coverage_code
    operation.reconciliation_block_reasons = [
        reason for reason in (operation.reconciliation_block_reasons or []) if reason != "missing_delivery_mapping"
    ]
    if operation.current_status == "needs_reconciliation" and not operation.reconciliation_block_reasons:
        operation.current_status = "needs_printing"
        operation.is_actionable = operation.payment_state == "cleared" or _has_approved_zero_value_exception(operation)
    operation.latest_operational_event_at = datetime.now(UTC)
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="delivery_mapping_updated",
            from_status=previous_status,
            to_status=operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note
            or f"Delivery mapping set to {area.delivery_area_code} / {area.state_code} / {expected_coverage_code}.",
        ),
    )
    db.commit()


def get_timeline(db: Session, order_operation_id: UUID) -> list[TimelineEntry]:
    context = get_order_operation_context(db, order_operation_id)
    if context is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    workflow_rows = list_fulfillment_events(db, order_operation_id)
    workflow_ids = {row.id for row in workflow_rows}
    workflow_events = [
        TimelineEntry(
            source="workflow",
            event_type=row.event_type,
            occurred_at=row.occurred_at,
            actor=row.actor_ref,
            from_status=row.from_status,
            to_status=row.to_status,
            note=row.note,
        )
        for row in workflow_rows
        if row.event_type != "bulk_workflow_completed"
    ]
    events = list(workflow_events)
    events.extend(
        TimelineEntry(
            source="resolution",
            event_type=row.event_type,
            occurred_at=row.created_at,
            actor=row.actor_ref,
            from_status=None,
            to_status=None,
            note=row.event_note,
        )
        for row in list_resolution_events(db, order_operation_id)
        if row.id not in workflow_ids and row.event_type != "shortage_intake_received"
    )
    events.extend(_build_overdue_timeline_entries(db, context, workflow_events))
    events.sort(key=lambda row: (_as_utc(row.occurred_at), _timeline_event_sort_rank(row.event_type)), reverse=True)
    return events


def _timeline_event_sort_rank(event_type: str) -> int:
    ranks = {
        "source_reconciliation_resolved": 30,
        "source_reconciliation_still_blocked": 25,
        "source_reconciliation_failed": 25,
        "source_reconciliation_attempted": 20,
        "source_reconciliation_required": 10,
    }
    return ranks.get(event_type, 0)


def get_order_source_truth(db: Session, order_operation_id: UUID) -> OrderSourceTruthResponse:
    context = _require_operation_context(db, order_operation_id)
    operation = context.operation
    cart_valid_line_count = sum(1 for line in context.lines if line.quantity_ordered > 0)
    result = fetch_source_reconciliation_envelope(operation)
    base = {
        "status": result.status,
        "source_ref": result.source_ref,
        "cart_total_amount": operation.order_total_amount,
        "cart_line_count": cart_valid_line_count,
    }
    if not result.available:
        return OrderSourceTruthResponse(
            **base,
            unavailable_reason=result.reason,
            mismatch_reasons=list(operation.reconciliation_block_reasons or []),
        )

    payload = dict((result.envelope or {}).get("payload") or {})
    source_lines = _source_truth_lines(payload)
    source_total = _source_decimal(payload.get("total"))
    source_delivery = _source_decimal(payload.get("checkout_delivery_charge_amount"))
    mismatch_reasons = _source_truth_mismatch_reasons(
        operation=operation,
        cart_valid_line_count=cart_valid_line_count,
        source_line_count=len(source_lines),
        source_total=source_total,
    )
    return OrderSourceTruthResponse(
        **base,
        source_status=result.source_status or _source_text(payload.get("source_order_status") or payload.get("order_status")),
        source_total_amount=source_total,
        source_delivery_charge_amount=source_delivery,
        source_paid_at=_source_datetime(payload.get("verified_at") or payload.get("date_paid_gmt") or payload.get("date_paid")),
        source_modified_at=_source_datetime(payload.get("source_modified_at") or payload.get("date_modified_gmt") or payload.get("date_modified")),
        source_line_count=len(source_lines),
        mismatch_reasons=mismatch_reasons,
        lines=source_lines,
        notes=_source_truth_notes(result.source_notes or []),
    )


def _source_truth_lines(payload: dict) -> list[SourceTruthLineResponse]:
    rows = payload.get("line_items") if isinstance(payload.get("line_items"), list) else []
    lines: list[SourceTruthLineResponse] = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            continue
        quantity = _source_int(row.get("quantity"))
        unit_price = _source_decimal(row.get("unit_price") or row.get("price")) or Decimal("0")
        line_total = _source_decimal(row.get("line_total") or row.get("total"))
        if line_total is None:
            line_total = unit_price * Decimal(quantity)
        lines.append(
            SourceTruthLineResponse(
                sku=_source_text(row.get("sku")),
                name=_source_text(row.get("name")) or _source_text(row.get("product_name")) or f"Source line {index}",
                quantity=quantity,
                line_total_amount=line_total,
            )
        )
    return [line for line in lines if line.quantity > 0]


def _source_truth_notes(rows: list[dict]) -> list[SourceTruthNoteResponse]:
    notes: list[SourceTruthNoteResponse] = []
    for row in rows[:12]:
        note = _source_text(row.get("note"))
        if not note:
            continue
        notes.append(
            SourceTruthNoteResponse(
                occurred_at=_source_datetime(row.get("date_created_gmt") or row.get("date_created")),
                author=_source_text(row.get("author")),
                note=_clean_source_note(note),
            )
        )
    return notes


def _source_truth_mismatch_reasons(
    *,
    operation: OrderOperation,
    cart_valid_line_count: int,
    source_line_count: int,
    source_total: Decimal | None,
) -> list[str]:
    reasons = list(operation.reconciliation_block_reasons or [])
    if source_line_count and cart_valid_line_count != source_line_count:
        reasons.append("source_line_count_mismatch")
    if source_total is not None and operation.order_total_amount != source_total:
        reasons.append("source_total_mismatch")
    if source_line_count and cart_valid_line_count == 0:
        reasons.append("cart_missing_product_lines")
    return list(dict.fromkeys(reasons))


def _source_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _source_int(value: object) -> int:
    try:
        return int(Decimal(str(value)))
    except Exception:  # noqa: BLE001
        return 0


def _source_decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except Exception:  # noqa: BLE001
        return None


def _source_datetime(value: object) -> datetime | None:
    text = _source_text(value)
    if text is None:
        return None
    normalized = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _clean_source_note(value: str) -> str:
    without_breaks = re.sub(r"<br\\s*/?>", " ", value, flags=re.IGNORECASE)
    without_tags = re.sub(r"<[^>]+>", "", without_breaks)
    return " ".join(html.unescape(without_tags).split())


def get_customer_comms(db: Session, *, order_operation_id: UUID) -> CustomerCommsResponse:
    context = _require_operation_context(db, order_operation_id)
    events = [event for event in list_fulfillment_events(db, order_operation_id) if event.event_type in CUSTOMER_COMM_EVENT_TYPES]
    customer_email = _normalize_customer_email(context.operation.customer_ref)
    items = [
        CustomerCommItemResponse(
            notification_id=event.id,
            event_type=event.event_type,
            event_label=CUSTOMER_COMM_EVENT_LABELS.get(event.event_type, event.event_type.replace("_", " ").title()),
            status="sent",
            subject=CUSTOMER_COMM_SUBJECTS.get(event.event_type),
            recipient_email=customer_email,
            attempt_count=1,
            max_attempts=3,
            created_at=event.occurred_at,
            last_attempted_at=event.occurred_at,
            can_retry=_can_retry_customer_comm(context, event),
            attempts=[
                CustomerCommAttemptResponse(
                    attempt_number=1,
                    status="sent",
                    started_at=event.occurred_at,
                    completed_at=event.occurred_at,
                    provider_code="ymir",
                )
            ],
        )
        for event in events
    ]
    return CustomerCommsResponse(
        status="available",
        source_ref=context.operation.external_order_ref,
        customer_name=context.operation.customer_name_snapshot,
        customer_email=customer_email,
        summary=CustomerCommsSummaryResponse(
            total_notifications=len(items),
            sent=len(items),
            pending=0,
            processing=0,
            failed=0,
            suppressed=0,
            retryable=sum(1 for item in items if item.can_retry),
        ),
        items=items,
    )


def retry_customer_comm(db: Session, *, auth: AuthContext, order_operation_id: UUID, notification_id: UUID) -> None:
    context = _require_operation_context(db, order_operation_id)
    event = get_fulfillment_event(db, notification_id)
    if event is None or event.order_operation_id != order_operation_id or event.event_type not in CUSTOMER_COMM_EVENT_TYPES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="customer communication not found")
    _require_customer_comm_retry_permission(auth, event)
    if not _can_retry_customer_comm(context, event):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="customer communication can no longer be retried")
    if event.event_type == "pickup_ready_email_requested":
        send_pickup_ready_notification(
            db,
            auth=auth,
            order_operation_id=order_operation_id,
            note=(event.note or "Pickup ready notification requested") + " (retried)",
        )
        return
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="delivery_dispatch_notification_requested",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=(event.note or "Dispatch update requested") + " (retried)",
        ),
    )
    context.operation.latest_operational_event_at = datetime.now(UTC)
    db.commit()


def require_printable_order(context: OrderOperationContext) -> None:
    classified = classify_order_bucket(context)
    has_printed_before = bool(context.print_batch_ids)
    can_reprint = has_printed_before and context.operation.current_status not in TERMINAL_ORDER_STATUSES
    can_late_print = (
        not has_printed_before
        and context.operation.current_status in PRINTABLE_PROGRESS_STATUSES
        and context.operation.current_status not in TERMINAL_ORDER_STATUSES
    )
    if classified.bucket != "needs_printing" and not can_reprint and not can_late_print:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only needs-printing orders can be printed")
    if classified.bucket == "needs_printing" and classified.blocked_reason:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=classified.blocked_reason)
    _require_actionable(context.operation)
    _require_printable_commercial_snapshot(context)


def print_block_reason(context: OrderOperationContext) -> str | None:
    try:
        require_printable_order(context)
    except HTTPException as exc:
        return str(exc.detail)
    return None


def create_print_batch_for_orders(db: Session, *, auth: AuthContext, order_operation_ids: list[UUID], note: str | None = None) -> UUID:
    contexts = _require_operations(db, order_operation_ids)
    had_print_batch = {context.operation.id: bool(context.print_batch_ids) for context in contexts}
    for context in contexts:
        require_printable_order(context)

    is_reprint_run = all(context.print_batch_ids for context in contexts)
    batch = PrintBatch(
        batch_type="reprint_run" if is_reprint_run else "daily_slip_run" if len(order_operation_ids) > 1 else "single_order_slip",
        printed_by=auth.email,
        document_count=len(order_operation_ids),
        note=note,
    )
    create_print_batch(db, batch, [context.operation.id for context in contexts])
    for context in contexts:
        if had_print_batch[context.operation.id]:
            _transition_operation(
                db,
                context.operation,
                to_status=context.operation.current_status,
                event_type="slip_reprinted",
                actor_ref=auth.email,
                note=note,
            )
            continue
        if context.operation.current_status in PRINTABLE_PROGRESS_STATUSES:
            _transition_operation(
                db,
                context.operation,
                to_status=context.operation.current_status,
                event_type="slip_printed",
                actor_ref=auth.email,
                note=note,
            )
            continue
        _transition_operation(
            db,
            context.operation,
            to_status="ready_to_pack",
            event_type="slip_printed",
            actor_ref=auth.email,
            note=note,
        )
    db.commit()
    return batch.id


def mark_picked(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None = None, commit: bool = True) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    _require_current_free_goods_approval(context)
    if context.operation.current_status != "ready_to_pack":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="finish printing before marking this order picked")
    _transition_operation(db, context.operation, "picked", "order_picked", auth.email, note)
    if commit:
        db.commit()


def mark_ready(db: Session, *, auth: AuthContext, order_operation_id: UUID, qc_reason_code: str | None = None, qc_note: str | None = None, commit: bool = True) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    _require_current_free_goods_approval(context)
    if context.operation.current_status != "picked":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="this order has not been picked yet")
    _require_independent_qc_actor(db, context=context, auth=auth)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    create_quality_check(
        db,
        QualityCheck(
            order_operation_id=order_operation_id,
            qc_result="passed",
            qc_reason_code=qc_reason_code,
            qc_note=qc_note,
            checked_by=auth.email,
        ),
    )
    _transition_operation(db, context.operation, "ready", "qc_passed", auth.email, qc_note)
    _maybe_auto_submit_ready_fez_locker_order(db, operation=context.operation, actor_ref=auth.email, commit=commit)
    if _is_pickup_fulfillment_method(_resolve_required_fulfillment_method_code(route)):
        readiness_policy = _pickup_readiness_policy(context.operation, route)
        if readiness_policy == "immediate":
            _record_pickup_availability_event(
                db,
                context.operation,
                event_type="pickup_available",
                actor_ref=auth.email,
                note=qc_note or f"Pickup available at {_pickup_location_label(context.operation, route)}",
            )
            send_pickup_ready_notification(db, auth=auth, order_operation_id=order_operation_id, note=qc_note, commit=commit)
            return
        event_type = "locker_deposit_required" if readiness_policy == "deposit_required" else "pickup_transfer_required"
        _record_pickup_availability_event(
            db,
            context.operation,
            event_type=event_type,
            actor_ref=auth.email,
            note=qc_note or _pickup_pending_note(context.operation, route),
        )
        if commit:
            db.commit()
        return
    if commit:
        db.commit()


def _require_independent_qc_actor(db: Session, *, context: OrderOperationContext, auth: AuthContext) -> None:
    actor = auth.email.casefold()
    picked_by_actor = db.scalar(
        select(FulfillmentEvent.id)
        .where(
            FulfillmentEvent.order_operation_id == context.operation.id,
            FulfillmentEvent.event_type == "order_picked",
            func.lower(FulfillmentEvent.actor_ref) == actor,
            *([FulfillmentEvent.occurred_at >= context.operation.attempt_started_at] if context.operation.attempt_started_at else []),
        )
        .limit(1)
    )
    if picked_by_actor:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="QC must be completed by someone who did not pick this order",
        )


def _maybe_auto_submit_ready_fez_locker_order(db: Session, *, operation: OrderOperation, actor_ref: str, commit: bool = True) -> None:
    from app.services.fez_locker import auto_submit_fez_locker_order

    auto_submit_fez_locker_order(db, operation=operation, actor_ref=actor_ref, commit=False)


def return_for_rework(db: Session, *, auth: AuthContext, order_operation_id: UUID, qc_reason_code: str | None = None, qc_note: str | None = None, commit: bool = True) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    if context.operation.current_status != "picked":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="this order has not been picked yet")
    create_quality_check(
        db,
        QualityCheck(
            order_operation_id=order_operation_id,
            qc_result="failed",
            qc_reason_code=qc_reason_code,
            qc_note=qc_note,
            checked_by=auth.email,
        ),
    )
    _transition_operation(db, context.operation, "ready_to_pack", "qc_rework_requested", auth.email, qc_note)
    if commit:
        db.commit()


def override_order_status(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    target_status: str,
    note: str | None = None,
) -> None:
    if target_status not in {"needs_printing", "ready_to_pack", "picked", "ready"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid override target")
    context = _require_operation_context(db, order_operation_id)
    current_status = context.operation.current_status
    workflow = ["needs_printing", "ready_to_pack", "picked", "ready"]
    if current_status not in workflow:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="this order is outside the controlled pre-dispatch workflow")
    if workflow.index(target_status) >= workflow.index(current_status):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="override target must move the order backward")
    _transition_operation(db, context.operation, target_status, "status_overridden", auth.email, note)
    db.commit()


def retry_order_source_reconciliation(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
) -> OrderSourceReconciliationRetryResponse:
    context = _require_operation_context(db, order_operation_id)
    if "order.reconciliation.retry" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if context.operation.current_status != "needs_reconciliation":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order is not held for source reconciliation")

    result = retry_ymir_source_reconciliation(
        db,
        operation=context.operation,
        actor_type="user",
        actor_ref=auth.email,
    )
    db.refresh(context.operation)
    return OrderSourceReconciliationRetryResponse(
        status=result.status,
        order_operation_id=context.operation.id,
        source_ref=result.source_ref,
        current_status=context.operation.current_status,
        is_actionable=context.operation.is_actionable,
        block_reasons=list(context.operation.reconciliation_block_reasons or result.block_reasons),
        message=result.message,
    )


ZERO_VALUE_EXCEPTION_REASONS = {
    "replacement",
    "exchange",
    "goodwill",
    "correction",
}

ZERO_VALUE_RECONCILIATION_REASONS = {
    "free_goods_approval_requires_review",
    "missing_positive_line_total",
    "zero_order_total",
}

PRINTABLE_PROGRESS_STATUSES = {"ready"}


def approve_zero_value_exception(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    reason_code: str,
    note: str,
) -> ZeroValueExceptionApprovalResponse:
    context = _require_operation_context(db, order_operation_id, lock=True)
    if "zero_value_exception.approve" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")

    normalized_reason = str(reason_code or "").strip().lower()
    normalized_note = str(note or "").strip()
    if normalized_reason not in ZERO_VALUE_EXCEPTION_REASONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"reason_code must be one of: {', '.join(sorted(ZERO_VALUE_EXCEPTION_REASONS))}",
        )
    if not normalized_note:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="note is required")

    operation = context.operation
    previous_status = operation.current_status
    if operation.order_total_amount < 0:
        raise HTTPException(status_code=409, detail="negative order totals cannot be approved as free goods")
    if not context.lines:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="line items are required before zero-value approval")
    if not any(line.quantity_ordered > 0 for line in context.lines):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="positive item quantity is required before zero-value approval")

    if any(line.quantity_ordered <= 0 or line.unit_price_amount < 0 or line.line_total_amount < 0 for line in context.lines):
        raise HTTPException(status_code=409, detail="valid nonnegative items and positive quantities are required")
    if operation.current_status not in {"needs_reconciliation", "needs_printing"}:
        raise HTTPException(status_code=409, detail="resolve the current business hold before approving free goods")
    if {"invalid_line_quantity", "invalid_line_amount"}.intersection(operation.reconciliation_block_reasons or []):
        raise HTTPException(status_code=409, detail="repair invalid source item quantities or amounts before approval")
    if operation.order_total_amount > 0:
        error = paid_free_goods_error(operation, context.lines)
        if error:
            raise HTTPException(status_code=409, detail=error)
    operation.zero_value_exception_snapshot = approval_snapshot(operation, context.lines)

    remaining_reasons = [
        reason
        for reason in (operation.reconciliation_block_reasons or [])
        if reason not in ZERO_VALUE_RECONCILIATION_REASONS
    ]
    approved_at = datetime.now(UTC)
    operation.approved_zero_value_exception = True
    operation.zero_value_exception_reason_code = normalized_reason
    operation.zero_value_exception_note = normalized_note
    operation.zero_value_exception_approved_by = auth.email
    operation.zero_value_exception_approved_at = approved_at
    operation.reconciliation_block_reasons = remaining_reasons
    operation.is_actionable = not remaining_reasons
    if operation.current_status == "needs_reconciliation" and not remaining_reasons:
        operation.current_status = "needs_printing"
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="zero_value_exception_approved",
            from_status=previous_status,
            to_status=operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=f"{normalized_reason}: {normalized_note}",
        ),
    )
    operation.latest_operational_event_at = approved_at
    db.commit()
    db.refresh(operation)
    return ZeroValueExceptionApprovalResponse(
        status="approved",
        order_operation_id=operation.id,
        current_status=operation.current_status,
        is_actionable=operation.is_actionable,
        approved_zero_value_exception=operation.approved_zero_value_exception,
        reason_code=operation.zero_value_exception_reason_code or normalized_reason,
        note=operation.zero_value_exception_note or normalized_note,
        approved_by=operation.zero_value_exception_approved_by or auth.email,
        approved_at=operation.zero_value_exception_approved_at or approved_at,
        remaining_block_reasons=list(operation.reconciliation_block_reasons or []),
    )


def send_to_finance_review(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None = None) -> None:
    context = _require_operation_context(db, order_operation_id)
    _require_finance_lane_access(auth)
    _transition_operation(db, context.operation, "finance_review", "sent_to_finance_review", auth.email, note)
    db.commit()


def add_finance_note(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None) -> None:
    _require_finance_lane_access(auth)
    if not note or not note.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="finance note is required")
    context = _require_operation_context(db, order_operation_id)
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="finance_note_added",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note.strip(),
        ),
    )
    context.operation.latest_operational_event_at = datetime.now(UTC)
    db.commit()


def open_resolution_case(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    resolution_type: str,
    request_source: str,
    request_channel: str,
    request_reason_code: str | None,
    request_reason_note: str | None,
    financial_effect_mode: str | None,
    commit: bool = True,
) -> UUID:
    context = _require_operation_context(db, order_operation_id, lock=True)
    if resolution_type not in {"cancellation", "refund", "replacement", "exchange", "redelivery"}:
        raise HTTPException(422,"Unsupported resolution type")
    open_cases=list(db.scalars(select(ResolutionCase).where(ResolutionCase.order_operation_id==order_operation_id,
        ResolutionCase.current_status.notin_(("closed","rejected")))))
    for existing in open_cases:
        if existing.resolution_type=="stock_exception":
            raise HTTPException(409,"Record the customer choice in the existing product resolution case")
        if existing.resolution_type==resolution_type and existing.financial_effect_mode==financial_effect_mode:
            return existing.id
    row = create_resolution_case(
        db,
        ResolutionCase(
            order_operation_id=order_operation_id,
            resolution_type=resolution_type,
            resolution_stage="pre_handover" if context.operation.current_status in {"needs_printing", "ready_to_pack", "picked", "ready"} else "post_handover",
            current_status="requested",
            requested_by_actor_ref=auth.email,
            requested_by_actor_role=",".join(auth.role_codes),
            request_source=request_source,
            request_channel=request_channel,
            request_reason_code=request_reason_code,
            request_reason_note=request_reason_note,
            requires_approval=True,
            financial_effect_mode=financial_effect_mode,
        ),
    )
    create_resolution_event(
        db,
        ResolutionEvent(
            resolution_case_id=row.id,
            event_type="request_opened",
            event_note=request_reason_note,
            actor_ref=auth.email,
            actor_role=",".join(auth.role_codes),
            event_source="internal",
        ),
    )
    _transition_operation(db, context.operation, "needs_resolution", "resolution_case_opened", auth.email, request_reason_note)
    if commit:
        db.commit()
    return row.id


def record_payment_snapshot(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    payment_provider_code: str,
    payment_method_code: str | None,
    provider_transaction_ref: str | None,
    provider_payment_id: str | None,
    channel_transaction_ref: str | None,
    merchant_reference: str | None,
    amount_authorized: Decimal | None,
    amount_captured: Decimal | None,
    currency_code: str,
    payment_status: str,
    verification_status: str,
    verification_source: str | None,
    raw_reference_snapshot_json: dict | None,
) -> UUID:
    context = _require_operation_context(db, order_operation_id)
    snapshot = create_payment_snapshot(
        db,
        PaymentTransactionSnapshot(
            order_operation_id=order_operation_id,
            payment_provider_code=payment_provider_code,
            payment_method_code=payment_method_code,
            provider_transaction_ref=provider_transaction_ref,
            provider_payment_id=provider_payment_id,
            channel_transaction_ref=channel_transaction_ref,
            merchant_reference=merchant_reference,
            amount_authorized=amount_authorized,
            amount_captured=amount_captured,
            currency_code=currency_code,
            payment_status=payment_status,
            verification_status=verification_status,
            verified_at=datetime.now(UTC) if verification_status == "verified" else None,
            verification_source=verification_source,
            raw_reference_snapshot_json=raw_reference_snapshot_json,
        ),
    )
    if verification_status == "verified" and payment_status in {"paid", "captured", "success"}:
        context.operation.payment_state = "cleared"
        context.operation.is_actionable = True
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="payment_snapshot_recorded",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=f"{payment_provider_code}:{verification_status}",
        ),
    )
    db.commit()
    return snapshot.id


def approve_resolution_case(
    db: Session,
    *,
    auth: AuthContext,
    resolution_case_id: UUID,
    note: str | None,
    customer_visible_outcome: str | None,
) -> UUID:
    case = _require_resolution_case(db, resolution_case_id)
    context = _require_operation_context(db, case.order_operation_id)
    _require_resolution_approval_permission(auth, case)
    if case.current_status not in {"requested", "awaiting_review"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="resolution case is not awaiting approval")
    case.current_status = "approved"
    case.approved_by_actor_ref = auth.email
    case.approved_at = datetime.now(UTC)
    case.customer_visible_outcome = customer_visible_outcome
    create_resolution_event(
        db,
        ResolutionEvent(
            resolution_case_id=case.id,
            event_type="approved",
            event_note=note,
            actor_ref=auth.email,
            actor_role=",".join(auth.role_codes),
            event_source="internal",
        ),
    )
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=context.operation.id,
            event_type="resolution_case_approved",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note,
        ),
    )
    db.commit()
    return context.operation.id


def record_resolution_effect(
    db: Session,
    *,
    auth: AuthContext,
    resolution_case_id: UUID,
    effect_type: str,
    effect_status: str,
    target_system: str,
    target_reference: str | None,
    failure_reason: str | None,
    note: str | None,
) -> tuple[UUID, UUID]:
    case = _require_resolution_case(db, resolution_case_id)
    if case.resolution_type == "stock_exception" or case.financial_effect_mode == "partial_refund":
        raise HTTPException(409, "Use the line-level product resolution workflow and verified execution receipt")
    context = _require_operation_context(db, case.order_operation_id)
    if effect_type in {"refund", "payment_reversal"} and ("refund.initiate" not in auth.permissions or not can_review_refunds(auth)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if case.current_status != "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="resolution case must be approved first")
    effect = create_resolution_execution_effect(
        db,
        ResolutionExecutionEffect(
            resolution_case_id=resolution_case_id,
            effect_type=effect_type,
            effect_status=effect_status,
            target_system=target_system,
            target_reference=target_reference,
            failure_reason=failure_reason,
        ),
    )
    create_resolution_event(
        db,
        ResolutionEvent(
            resolution_case_id=case.id,
            event_type=f"{effect_type}_{effect_status}",
            event_note=note or failure_reason,
            actor_ref=auth.email,
            actor_role=",".join(auth.role_codes),
            event_source="internal",
        ),
    )
    if effect_status in {"succeeded", "completed"}:
        outcome = physical_outcome(db, context.operation)
        case.current_status = "needs_review"  # A manual success label is not verified execution evidence.
        _transition_operation(db, context.operation, outcome or "needs_resolution", "resolution_effect_completed", auth.email,
            note or "Effect recorded; actual fulfilment outcome requires review")
        context.operation.is_actionable = False
    db.commit()
    return context.operation.id, effect.id


def assign_provider(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    provider_code: str,
    provider_mode: str | None,
    estimated_delivery_cost_amount: Decimal | None,
    note: str | None,
    commit: bool = True,
) -> UUID:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    if context.operation.current_status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only ready orders can be assigned")
    if context.assignments:
        raise HTTPException(status_code=409, detail="provider already assigned; use controlled reassignment")
    provider = db.get(Provider, provider_code)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="provider not found")
    route = db.get(FulfillmentRoute, context.operation.route_code)
    required_fulfillment_method_code = _resolve_required_fulfillment_method_code(route)
    is_supported, blocked_reason = provider_supports_assignment(
        provider,
        required_fulfillment_method_code=required_fulfillment_method_code,
        required_service_code=context.operation.service_level_code,
        required_coverage_code=context.operation.coverage_code,
    )
    if not is_supported:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=blocked_reason or "provider cannot be assigned")
    if provider_mode and provider_mode != provider.provider_mode:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="provider mode does not match provider configuration")
    row = create_provider_assignment(
        db,
        ProviderAssignment(
            order_operation_id=order_operation_id,
            provider_code=provider_code,
            provider_mode=provider.provider_mode,
            assignment_status="assigned",
            assigned_by=auth.email,
            estimated_delivery_cost_amount=estimated_delivery_cost_amount,
            note=note,
        ),
    )
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="provider_assigned",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note or provider_code,
        ),
    )
    context.operation.latest_operational_event_at = datetime.now(UTC)
    if commit:
        db.commit()
    return row.id


def record_handover(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    handover_mode: str,
    handover_party_type: str,
    handover_party_ref: str | None,
    note: str | None,
    commit: bool = True,
) -> UUID:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    if context.operation.current_status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only ready orders can be handed over")
    route = db.get(FulfillmentRoute, context.operation.route_code)
    if _resolve_required_fulfillment_method_code(route) != "provider_delivery":
        raise HTTPException(status_code=409, detail="pickup orders must use the pickup workflow")
    if handover_mode != "provider_dispatch" or handover_party_type != "provider":
        raise HTTPException(status_code=409, detail="delivery requires provider dispatch handover")
    if not context.assignments:
        raise HTTPException(status_code=409, detail="assign a provider before handover")
    assignment = context.assignments[0]
    provider = db.get(Provider, assignment.provider_code)
    if provider is None:
        raise HTTPException(status_code=409, detail="assigned provider no longer exists")
    supported, reason = provider_supports_assignment(
        provider, required_fulfillment_method_code="provider_delivery",
        required_service_code=context.operation.service_level_code,
        required_coverage_code=context.operation.coverage_code,
    )
    if not supported:
        raise HTTPException(status_code=409, detail=reason or "assigned provider is no longer eligible")
    if not handover_party_ref or not handover_party_ref.strip():
        raise HTTPException(status_code=409, detail="handover reference is required")
    row = create_handover_record(
        db,
        HandoverRecord(
            order_operation_id=order_operation_id,
            handover_mode=handover_mode,
            handover_party_type=handover_party_type,
            handover_party_ref=handover_party_ref,
            handover_status="completed",
            handed_over_by=auth.email,
            note=note,
        ),
    )
    if _resolve_required_fulfillment_method_code(route) == "provider_delivery":
        provider = db.get(Provider, context.assignments[0].provider_code) if context.assignments else None
        _emit_fulfillment_notification_to_ymir(
            db=db,
            context=context,
            route=route,
            event_type="delivery_dispatched",
            handover=row,
            provider=provider,
        )
        create_fulfillment_event(
            db,
            FulfillmentEvent(
                order_operation_id=order_operation_id,
                event_type="delivery_dispatch_notification_requested",
                from_status=context.operation.current_status,
                to_status=context.operation.current_status,
                actor_type="user",
                actor_ref=auth.email,
                note=_delivery_dispatch_notification_note(
                    route_name=route.route_name if route else None,
                    handover_party_ref=handover_party_ref,
                    fallback_note=note,
                ),
            ),
        )
    _transition_operation(db, context.operation, "in_progress", "handover_recorded", auth.email, note)
    if commit:
        db.commit()
    return row.id


def add_provider_status_update(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    provider_code: str,
    provider_assignment_id: UUID,
    update_source_type: str,
    provider_status_code: str,
    mapped_internal_status: str,
    submitted_by_ref: str | None,
    submitted_by_display: str | None,
    status_note: str | None,
    actual_delivery_cost_amount: Decimal | None,
    commit: bool = True,
) -> UUID:
    context = _require_operation_context(db, order_operation_id, lock=True)
    if context.operation.current_status == "returned_complete":
        raise HTTPException(status_code=409, detail="Parcel receipt is complete; provider updates cannot reopen it")
    if context.operation.current_status in TERMINAL_ORDER_STATUSES:
        raise HTTPException(status_code=409, detail="This order is complete or closed; provider updates cannot reopen it")
    assignment = next((candidate for candidate in context.assignments if candidate.id == provider_assignment_id), None)
    if assignment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="provider assignment not found")
    if provider_code != assignment.provider_code or not context.assignments or assignment.id != context.assignments[0].id:
        raise HTTPException(status_code=409, detail="status update must use the current provider assignment")
    if mapped_internal_status == "delivered":
        _require_actionable(context.operation)
        route = db.get(FulfillmentRoute, context.operation.route_code)
        if _resolve_required_fulfillment_method_code(route) != "provider_delivery":
            raise HTTPException(status_code=409, detail="pickup orders must use collection completion")
        if context.operation.current_status != "in_progress":
            raise HTTPException(status_code=409, detail="only in-progress deliveries can be completed")
    if actual_delivery_cost_amount is not None:
        assignment.actual_delivery_cost_amount = actual_delivery_cost_amount
        assignment.actual_delivery_cost_confirmed_at = datetime.now(UTC)
    row = create_provider_status_update(
        db,
        ProviderStatusUpdate(
            order_operation_id=order_operation_id,
            provider_assignment_id=provider_assignment_id,
            provider_code=provider_code,
            update_source_type=update_source_type,
            submitted_by_ref=submitted_by_ref or auth.email,
            submitted_by_display=submitted_by_display,
            provider_status_code=provider_status_code,
            mapped_internal_status=mapped_internal_status,
            status_note=status_note,
            actual_delivery_cost_amount=actual_delivery_cost_amount,
        ),
    )
    if mapped_internal_status in {"in_progress", "delivered", "delivery_exception", "returned"}:
        if context.operation.current_status in {"needs_resolution", "needs_reconciliation"}:
            # Physical tracking does not release a commercial or Finance hold.
            context.operation.latest_operational_event_at = datetime.now(UTC)
            create_fulfillment_event(db, FulfillmentEvent(order_operation_id=order_operation_id,
                event_type="provider_status_updated", from_status=context.operation.current_status,
                to_status=mapped_internal_status, actor_type="provider" if update_source_type != "internal_manual" else "user",
                actor_ref=auth.email, note=status_note))
        else:
            _transition_operation(
                db, context.operation, mapped_internal_status, "provider_status_updated", auth.email, status_note,
                actor_type="provider" if update_source_type != "internal_manual" else "user")
        if mapped_internal_status == "delivered":
            route = db.get(FulfillmentRoute, context.operation.route_code)
            provider = db.get(Provider, provider_code)
            request_order_feedback_notification(
                db,
                context=context,
                route=route,
                trigger_event_type="delivered",
                auth=auth,
                provider=provider,
            )
    else:
        create_fulfillment_event(
            db,
            FulfillmentEvent(
                order_operation_id=order_operation_id,
                event_type="provider_status_updated",
                from_status=context.operation.current_status,
                to_status=context.operation.current_status,
                actor_type="provider" if update_source_type != "internal_manual" else "user",
                actor_ref=submitted_by_ref or auth.email,
                note=status_note or provider_status_code,
            ),
        )
    if commit:
        db.commit()
    return row.id


def record_actual_delivery_cost(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    provider_assignment_id: UUID,
    actual_delivery_cost_amount: Decimal,
    note: str | None,
) -> None:
    context = _require_operation_context(db, order_operation_id)
    assignment = next((row for row in context.assignments if row.id == provider_assignment_id), None)
    if assignment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="provider assignment not found")
    assignment.actual_delivery_cost_amount = actual_delivery_cost_amount
    assignment.actual_delivery_cost_confirmed_at = datetime.now(UTC)
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="actual_delivery_cost_recorded",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note or str(actual_delivery_cost_amount),
        ),
    )
    db.commit()


def convert_pickup_to_delivery(db: Session, *, auth: AuthContext, order_operation_id: UUID, address: str, fee: Decimal, customer_confirmed: bool) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    order = context.operation
    _require_actionable(order)
    old_route = db.get(FulfillmentRoute, order.route_code)
    if _resolve_required_fulfillment_method_code(old_route) != "store_pickup" or order.current_status != "ready" or context.assignments:
        raise HTTPException(status_code=409, detail="only unassigned ready store pickups can be changed to delivery")
    if not customer_confirmed or not address.strip():
        raise HTTPException(status_code=422, detail="customer confirmation and delivery address are required")
    routes = list(db.scalars(select(FulfillmentRoute).where(FulfillmentRoute.is_active.is_(True))))
    route = next((r for r in routes if r.route_code == "sandbox_delivery" and _resolve_required_fulfillment_method_code(r) == "provider_delivery"), None)
    route = route or next((r for r in routes if _resolve_required_fulfillment_method_code(r) == "provider_delivery"), None)
    if route is None:
        raise HTTPException(status_code=409, detail="no delivery route is configured")
    previous = {"route_code": order.route_code, "pickup_location_code": order.pickup_location_code, "pickup_location_label": order.pickup_location_label, "address": order.delivery_address_line_1, "service_level_code": order.service_level_code, "coverage_code": order.coverage_code, "delivery_area_code": order.delivery_area_code, "state_code": order.state_code, "fulfillment_override": order.fulfillment_override}
    order.fulfillment_override = {"kind": "pickup_to_delivery", "previous": previous, "address": address.strip(), "delivery_fee": str(fee), "fee_payment_status": "not_verified", "confirmed_by": auth.email}
    order.route_code = route.route_code
    order.delivery_address_line_1 = address.strip()
    order.delivery_address_line_2 = None
    order.delivery_city = None
    order.delivery_state = None
    order.service_level_code = None
    order.coverage_code = None
    order.delivery_area_code = None
    order.state_code = None
    order.delivery_postcode = None
    order.pickup_location_code = None
    order.pickup_location_label = None
    _record_pickup_availability_event(db, order, event_type="pickup_changed_to_delivery", actor_ref=auth.email, note=f"Customer requested delivery to {address.strip()}; delivery fee {fee} {order.currency_code}, payment not verified. Previous pickup route: {previous['route_code']}")
    db.commit()


def ship_to_surulere(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None = None) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    _require_pickup_pending_availability(context.operation, route, expected_policy="arrival_required")
    if "surulere" not in f"{_pickup_location_code(context.operation, route)} {_pickup_location_label(context.operation, route)}".lower():
        raise HTTPException(status_code=409, detail="this is not a Surulere pickup")
    events = current_events(context.operation, list_fulfillment_events(db, order_operation_id))
    if any(event.event_type in {"pickup_shipped_to_surulere", "pickup_arrived_at_location"} for event in events):
        raise HTTPException(status_code=409, detail="shipment or arrival is already recorded")
    _record_pickup_availability_event(db, context.operation, event_type="pickup_shipped_to_surulere", actor_ref=auth.email, note=note or "Shipped to Surulere store")
    db.commit()


def record_pickup_arrival(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None = None, commit: bool = True) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    _require_pickup_pending_availability(context.operation, route, expected_policy="arrival_required")
    events = current_events(context.operation, list_fulfillment_events(db, order_operation_id))
    if "surulere" in f"{_pickup_location_code(context.operation, route)} {_pickup_location_label(context.operation, route)}".lower() and not any(event.event_type == "pickup_shipped_to_surulere" for event in events):
        raise HTTPException(status_code=409, detail="record shipment to Surulere before arrival")
    if any(event.event_type == "pickup_arrived_at_location" for event in events):
        raise HTTPException(status_code=409, detail="this readiness step is already recorded")
    _record_pickup_availability_event(
        db,
        context.operation,
        event_type="pickup_arrived_at_location",
        actor_ref=auth.email,
        note=note or f"Pickup arrived at {_pickup_location_label(context.operation, route)}",
    )
    if commit:
        db.commit()


def record_locker_deposit(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None = None, commit: bool = True) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    _require_pickup_pending_availability(context.operation, route, expected_policy="deposit_required")
    if any(event.event_type == "locker_deposited" for event in current_events(context.operation, list_fulfillment_events(db, order_operation_id))):
        raise HTTPException(status_code=409, detail="this readiness step is already recorded")
    if context.operation.route_code == "abuja_fez_locker_pickup":
        raise HTTPException(status_code=409, detail="FEZ locker deposit is confirmed by the provider")
    _record_pickup_availability_event(
        db,
        context.operation,
        event_type="locker_deposited",
        actor_ref=auth.email,
        note=note or f"Order deposited at {_pickup_location_label(context.operation, route)}",
    )
    if commit:
        db.commit()


def send_pickup_ready_notification(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None, commit: bool = True) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    _require_pickup_available(context.operation, route, db)
    _emit_fulfillment_notification_to_ymir(
        db=db,
        context=context,
        route=route,
        event_type="pickup_ready",
        handover=None,
        provider=None,
    )
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="pickup_ready_email_requested",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note or (route.route_name if route else "Pickup ready notification requested"),
        ),
    )
    context.operation.latest_operational_event_at = datetime.now(UTC)
    if commit:
        db.commit()


def mark_collected(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None = None, commit: bool = True) -> None:
    context = _require_operation_context(db, order_operation_id, lock=True)
    _require_actionable(context.operation)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    _require_pickup_available(context.operation, route, db)
    _transition_operation(db, context.operation, "pickup_completed", "pickup_completed", auth.email, note)
    request_order_feedback_notification(
        db,
        context=context,
        route=route,
        trigger_event_type="pickup_completed",
        auth=auth,
        provider=None,
    )
    if commit:
        db.commit()


def classify_order_bucket(context: OrderOperationContext) -> ClassifiedOperation:
    operation = context.operation
    open_resolutions = [row for row in context.resolutions if row.current_status not in {"closed", "rejected"}]
    if operation.current_status == "needs_reconciliation":
        return ClassifiedOperation("needs_reconciliation", _reconciliation_blocked_reason(operation))
    if operation.current_status == "finance_review":
        return ClassifiedOperation("finance_review", "Only finance can complete the next step on this order.")
    if operation.current_status in {"delivered", "pickup_completed"}:
        return ClassifiedOperation("completed", None)
    if operation.current_status == "cancelled_complete":
        return ClassifiedOperation("cancelled", None)
    if open_resolutions or operation.current_status in LEGACY_OUTCOMES | {"needs_resolution"}:
        return ClassifiedOperation("needs_resolution", None)
    if operation.current_status == "returned_complete":
        return ClassifiedOperation("returned", None)
    if operation.current_status == "picked":
        return ClassifiedOperation("picked", None)
    if operation.current_status == "ready":
        return ClassifiedOperation("ready", None)
    if operation.current_status == "ready_to_pack":
        return ClassifiedOperation("ready_to_pack", None)
    blocked_reason = _delivery_mapping_blocked_reason(operation)
    if blocked_reason and _has_printing_commercial_clearance(operation):
        return ClassifiedOperation("needs_reconciliation", blocked_reason)
    if not _has_approved_zero_value_exception(operation):
        if operation.payment_state != "cleared":
            blocked_reason = "This order cannot move forward because payment is still on hold."
        elif not operation.is_actionable:
            blocked_reason = "Operational hold: confirm the reason and next action with the Logistics lead"
    return ClassifiedOperation("needs_printing", blocked_reason)


def classify_delivery_bucket(context: OrderOperationContext) -> ClassifiedOperation | None:
    operation = context.operation
    if operation.current_status == "ready":
        return ClassifiedOperation("ready", None)
    if operation.current_status == "in_progress":
        return ClassifiedOperation("in_progress", None)
    if operation.current_status in DELIVERY_ATTENTION_STATUSES:
        return ClassifiedOperation("needs_attention", None)
    if operation.current_status in {"delivered", "pickup_completed"}:
        return ClassifiedOperation("completed", None)
    if operation.current_status == "cancelled_complete":
        return ClassifiedOperation("cancelled", None)
    if operation.current_status == "returned_complete":
        return ClassifiedOperation("returned", None)
    return None


def _build_queue_item(
    db: Session,
    context: OrderOperationContext,
    classified: ClassifiedOperation,
    *,
    fulfillment_display: FulfillmentDisplayContext | None = None,
) -> OrderQueueItem:
    latest_assignment = context.assignments[0] if context.assignments else None
    provider = db.get(Provider, latest_assignment.provider_code) if latest_assignment else None
    latest_payment_snapshot = context.payment_snapshots[0] if context.payment_snapshots else None
    proof_status = "Proof Missing" if context.operation.current_status in {"ready", "in_progress"} and not context.handovers else "Complete"
    overdue = _compute_overdue_state(db, context)
    display = fulfillment_display or _build_fulfillment_display_context(
        db,
        context.operation,
        route_cache={},
        area_cache={},
    )
    return OrderQueueItem(
        id=context.operation.id,
        external_order_ref=context.operation.external_order_ref,
        customer_name=context.operation.customer_name_snapshot,
        channel_code=context.operation.channel_code,
        route_code=context.operation.route_code,
        fulfillment_method_code=display.method_code,
        fulfillment_group_code=display.group_code,
        fulfillment_label=display.group_label,
        fulfillment_option_label=display.option_label,
        service_level_code=context.operation.service_level_code,
        coverage_code=context.operation.coverage_code,
        delivery_area_code=context.operation.delivery_area_code,
        delivery_area_label=display.delivery_area_label,
        state_code=context.operation.state_code,
        pickup_location_label=display.pickup_location_label,
        current_status=context.operation.current_status,
        payment_state=context.operation.payment_state,
        refund_summary=refund_summary(context),
        verification_status=latest_payment_snapshot.verification_status if latest_payment_snapshot else None,
        settlement_status=_derive_settlement_status(latest_payment_snapshot),
        item_count=sum(line.quantity_ordered for line in context.lines),
        order_total_amount=context.operation.order_total_amount,
        checkout_delivery_charge_amount=context.operation.checkout_delivery_charge_amount,
        latest_operational_event_at=context.operation.latest_operational_event_at,
        placed_at=context.operation.placed_at,
        latest_provider_code=latest_assignment.provider_code if latest_assignment else None,
        latest_provider_name=provider.provider_name if provider else None,
        latest_provider_reference=latest_assignment.provider_reference if latest_assignment else None,
        proof_status=proof_status,
        print_batch_count=len(context.print_batch_ids),
        is_actionable=context.operation.is_actionable,
        bucket=classified.bucket,
        blocked_reason=classified.blocked_reason,
        is_overdue=overdue is not None,
        overdue_reason_code=overdue.reason_code if overdue else None,
        overdue_label=overdue.label if overdue else None,
        sla_target_at=overdue.target_at if overdue else None,
    )


def _build_fulfillment_display_context(
    db: Session,
    operation: OrderOperation,
    *,
    route_cache: dict[str, FulfillmentRoute | None],
    area_cache: dict[tuple[str, str], DeliveryArea | None],
) -> FulfillmentDisplayContext:
    route = _get_route_cached(db, operation.route_code, route_cache)
    area = _get_delivery_area_cached(db, operation.storefront_code, operation.delivery_area_code, area_cache)
    method_code = _resolve_required_fulfillment_method_code(route)
    group_code = _fulfillment_group_code(method_code)
    group_label = _fulfillment_group_label(group_code)
    delivery_area_label = area.city_label if area is not None else None
    pickup_location_label = _pickup_display_label(operation, route, group_code) if group_code in {"pickup", "locker"} else None

    if group_code == "delivery":
        option_label = _delivery_zone_label(operation, area) or (
            _service_level_label(operation.service_level_code) if operation.service_level_code else group_label
        )
        destination_bits = [
            delivery_area_label or _delivery_area_code_label(operation.delivery_area_code),
            _delivery_zone_label(operation, area, include_delivery_suffix=False),
            operation.state_code,
        ]
        destination_label = " · ".join(bit for bit in destination_bits if bit) or route.route_name or operation.route_code
    else:
        option_label = pickup_location_label or route.route_name or operation.route_code
        destination_label = pickup_location_label or route.route_name or operation.route_code

    return FulfillmentDisplayContext(
        method_code=method_code,
        group_code=group_code,
        group_label=group_label,
        option_label=option_label,
        delivery_area_label=delivery_area_label,
        pickup_location_label=pickup_location_label,
        destination_label=destination_label,
    )


def _build_fulfillment_filter_summaries(counts: dict[str, int]) -> list[FulfillmentFilterSummary]:
    return [FulfillmentFilterSummary(key=key, label=label, count=counts.get(key, 0)) for key, label in FULFILLMENT_FILTER_DEFINITIONS]


def _build_service_level_filter_summaries(counts: dict[str, int]) -> list[FulfillmentFilterSummary]:
    return [FulfillmentFilterSummary(key=key, label=label, count=counts.get(key, 0)) for key, label in SERVICE_LEVEL_FILTER_DEFINITIONS]


def _build_route_filter_summaries(counts: dict[str, int]) -> list[FulfillmentFilterSummary]:
    return [FulfillmentFilterSummary(key=key, label=label, count=counts.get(key, 0)) for key, label in ROUTE_FILTER_DEFINITIONS]


def _format_delivery_address_label(operation: OrderOperation) -> str | None:
    parts = [
        operation.delivery_address_line_1,
        operation.delivery_address_line_2,
        operation.delivery_city,
        operation.delivery_state or operation.state_code,
        operation.delivery_postcode,
        operation.delivery_country,
    ]
    normalized = [str(part).strip() for part in parts if str(part or "").strip()]
    return ", ".join(normalized) or None


def _delivery_area_code_label(value: str | None) -> str | None:
    normalized = str(value or "").strip()
    if not normalized:
        return None
    return _title_case(normalized)


def _delivery_zone_key(operation: OrderOperation, area: DeliveryArea | None = None) -> str | None:
    candidates = [
        operation.coverage_code,
        area.zone_group_code if area is not None else None,
        operation.route_code,
        operation.delivery_area_code,
    ]
    for candidate in candidates:
        normalized = str(candidate or "").strip().lower()
        if normalized in DELIVERY_ZONE_LABELS:
            return "interstate" if normalized == "international" else normalized
        if "mainland" in normalized:
            return "lagos_mainland"
        if "island" in normalized:
            return "lagos_island"
        if "interstate" in normalized or "international" in normalized:
            return "interstate"

    normalized_state = str(operation.state_code or "").strip().lower()
    if normalized_state and normalized_state not in {"la", "lagos", "ng-la"}:
        return "interstate"
    return None


def _delivery_zone_label(
    operation: OrderOperation,
    area: DeliveryArea | None = None,
    *,
    include_delivery_suffix: bool = True,
) -> str | None:
    key = _delivery_zone_key(operation, area)
    if not key:
        return None
    label = DELIVERY_ZONE_LABELS[key]
    return f"{label} Delivery" if include_delivery_suffix else label


def _pickup_display_label(operation: OrderOperation, route: FulfillmentRoute | None, group_code: str) -> str:
    raw_label = _pickup_location_label(operation, route)
    raw_code = _pickup_location_code(operation, route)
    haystack = " ".join(
        str(value or "").strip().lower()
        for value in (
            raw_code,
            raw_label,
            operation.route_code,
            route.route_name if route is not None else None,
        )
    )
    if group_code == "locker":
        if "fez" in haystack or "abuja" in haystack:
            return f"FEZ Locker - {raw_label}" if raw_label and "fez locker" not in raw_label.lower() else raw_label or "FEZ Locker"
        if "lekki" in haystack:
            return "Lekki Smart Locker"
        return raw_label or "Locker Pickup"
    if "surulere" in haystack:
        return "Surulere Store Pickup"
    if "lekki" in haystack:
        return "Lekki Store Pickup"
    return raw_label or "Store Pickup"


def _normalize_fulfillment_filter(value: str | None) -> tuple[str, ...]:
    allowed = {key for key, _ in FULFILLMENT_FILTER_DEFINITIONS}
    selected = tuple(
        dict.fromkeys(
            part.strip().lower()
            for part in str(value or "").split(",")
            if part.strip().lower() in allowed and part.strip().lower() != "all"
        )
    )
    return selected or ("all",)


def _matches_fulfillment_filter(group_code: str, requested: tuple[str, ...]) -> bool:
    return "all" in requested or group_code in requested


def _normalize_service_level_filter(value: str | None) -> tuple[str, ...]:
    allowed = {key for key, _ in SERVICE_LEVEL_FILTER_DEFINITIONS}
    selected = tuple(
        dict.fromkeys(
            part.strip().lower()
            for part in str(value or "").split(",")
            if part.strip().lower() in allowed and part.strip().lower() != "all"
        )
    )
    return selected or ("all",)


def _service_level_filter_key(service_level_code: str | None) -> str | None:
    normalized = canonical_service_level_code(service_level_code)
    return normalized if normalized in {key for key, _ in SERVICE_LEVEL_FILTER_DEFINITIONS if key != "all"} else None


def _matches_service_level_filter(service_level_code: str | None, requested: tuple[str, ...]) -> bool:
    return "all" in requested or _service_level_filter_key(service_level_code) in requested


def _normalize_route_filter(value: str | None) -> tuple[str, ...]:
    allowed = {key for key, _ in ROUTE_FILTER_DEFINITIONS}
    selected = tuple(
        dict.fromkeys(
            part.strip().lower()
            for part in str(value or "").split(",")
            if part.strip().lower() in allowed and part.strip().lower() != "all"
        )
    )
    return selected or ("all",)


def _matches_route_filter(route_keys: set[str], requested: tuple[str, ...]) -> bool:
    return "all" in requested or any(key in route_keys for key in requested)


def _route_filter_keys_by_id(db: Session, clauses: list) -> dict[UUID, set[str]]:
    keys = [key for key, _ in ROUTE_FILTER_DEFINITIONS if key != "all"]
    stmt = (
        select(OrderOperation.id, *(_route_filter_clause_for_key(key).label(key) for key in keys))
        .outerjoin(FulfillmentRoute, OrderOperation.route_code == FulfillmentRoute.route_code)
        .where(*clauses)
    )
    return {row["id"]: {key for key in keys if row[key]} for row in db.execute(stmt).mappings()}


def _filter_operations_by_placed_date(
    operations: list[OrderOperation],
    *,
    date_from: date | None,
    date_to: date | None,
) -> list[OrderOperation]:
    if date_from is None and date_to is None:
        return operations
    return [
        operation
        for operation in operations
        if _matches_placed_date_range(operation.placed_at, date_from=date_from, date_to=date_to)
    ]


def _matches_placed_date_range(
    placed_at: datetime | None,
    *,
    date_from: date | None,
    date_to: date | None,
) -> bool:
    if placed_at is None:
        return False
    placed_date = _as_utc(placed_at).astimezone(ZoneInfo("Africa/Lagos")).date()
    if date_from is not None and placed_date < date_from:
        return False
    if date_to is not None and placed_date > date_to:
        return False
    return True


def _fulfillment_group_code(method_code: str | None) -> str:
    normalized = str(method_code or "").strip().lower()
    if normalized == "locker_pickup":
        return "locker"
    if normalized in {"store_pickup", "provider_pickup"}:
        return "pickup"
    return "delivery"


def _fulfillment_group_label(group_code: str) -> str:
    return FULFILLMENT_GROUP_LABELS.get(group_code, _title_case(group_code))


def _service_level_label(value: str | None) -> str:
    if not value:
        return "Delivery"
    normalized = str(value).strip().lower()
    labels = {
        "same_day": "Same-day",
        "standard": "Standard",
        "extended": "Extended",
        "pickup": "Pickup",
        "locker": "Locker",
    }
    return labels.get(normalized, _title_case(normalized))


def _get_route_cached(db: Session, route_code: str | None, route_cache: dict[str, FulfillmentRoute | None]) -> FulfillmentRoute | None:
    normalized = str(route_code or "").strip()
    if not normalized:
        return None
    if normalized not in route_cache:
        route_cache[normalized] = db.get(FulfillmentRoute, normalized)
    return route_cache[normalized]


def _get_delivery_area_cached(
    db: Session,
    storefront_code: str,
    delivery_area_code: str | None,
    area_cache: dict[tuple[str, str], DeliveryArea | None],
) -> DeliveryArea | None:
    normalized = str(delivery_area_code or "").strip()
    if not normalized:
        return None
    key = (storefront_code, normalized)
    if key not in area_cache:
        store_code = delivery_store_code_for_source(storefront_code)
        area = (
            db.query(DeliveryArea)
            .filter(DeliveryArea.store_code == store_code)
            .filter(DeliveryArea.delivery_area_code == normalized)
            .first()
        )
        if area is None and store_code != BUYBETTER_SHOPIFY_STORE_CODE:
            area = db.query(DeliveryArea).filter(DeliveryArea.delivery_area_code == normalized).first()
        area_cache[key] = area
    return area_cache[key]


def _title_case(value: str) -> str:
    return value.replace("_", " ").replace("-", " ").title()


def _visible_order_buckets(auth: AuthContext) -> list[str]:
    terminal_buckets = ["completed", "cancelled", "returned"]
    if "order.status.override" in auth.permissions or "override.reopen" in auth.permissions:
        buckets = ["needs_reconciliation", "needs_printing", "ready_to_pack", "picked", "ready", "needs_resolution", *terminal_buckets]
    elif "qc.perform" in auth.permissions and "order.pack.mark" not in auth.permissions:
        buckets = ["needs_reconciliation", "picked", "needs_resolution", *terminal_buckets]
    else:
        buckets = ["needs_reconciliation", "needs_printing", "ready_to_pack", "needs_resolution", *terminal_buckets]
        if "qc.perform" in auth.permissions:
            buckets.insert(3, "picked")
    if _can_view_finance_lane(auth):
        buckets.append("finance_review")
    return buckets


def _overdue_workspace_scope(auth: AuthContext) -> str:
    if "order.status.override" in auth.permissions or "override.reopen" in auth.permissions:
        return "system"
    if "provider.assign" in auth.permissions or "handover.record" in auth.permissions or "provider_status.update" in auth.permissions:
        return "logistics"
    return "order_processing"


def can_access_orders_workspace(auth: AuthContext) -> bool:
    return any(role_code in ORDER_WORKSPACE_ROLE_CODES for role_code in auth.role_codes)


def can_access_logistics_workspace(auth: AuthContext) -> bool:
    return any(role_code in LOGISTICS_WORKSPACE_ROLE_CODES for role_code in auth.role_codes)


def can_access_exports_workspace(auth: AuthContext) -> bool:
    return "queue.read" in auth.permissions


def _can_view_finance_lane(auth: AuthContext) -> bool:
    return any(
        permission in auth.permissions
        for permission in {
            "payment_verification.review",
            "payment_status.read",
            "settlement_status.read",
            "payment_reference.read",
            "refund.initiate",
            "refund.approve",
        }
    )


def _delivery_dispatch_notification_note(
    *, route_name: str | None, handover_party_ref: str | None, fallback_note: str | None
) -> str:
    route_label = route_name or "delivery route"
    provider_ref = handover_party_ref.strip() if handover_party_ref else ""
    if provider_ref:
        return f"Dispatch update requested for {route_label} via {provider_ref}."
    if fallback_note:
        return fallback_note
    return f"Dispatch update requested for {route_label}."


def _require_finance_lane_access(auth: AuthContext) -> None:
    if not _can_view_finance_lane(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


def _include_in_finance_bucket(context: OrderOperationContext, classified: ClassifiedOperation, bucket: str) -> bool:
    if bucket == "finance_all":
        return True
    if bucket == "finance_review":
        financial_case=any(case.resolution_type=='stock_exception' and case.requires_approval
            and case.current_status in {'awaiting_finance','approved','pending','awaiting_payment','awaiting_refund','needs_review'}
            for case in context.resolutions)
        return classified.bucket == "finance_review" or financial_case or additional_payment_summary(context)["status"]=="pending"
    return _matches_finance_bucket(context, classified, bucket)


def _matches_finance_bucket(context: OrderOperationContext, classified: ClassifiedOperation, bucket: str) -> bool:
    latest_payment_snapshot = context.payment_snapshots[0] if context.payment_snapshots else None
    verification_status = latest_payment_snapshot.verification_status if latest_payment_snapshot else None
    settlement_status = _derive_settlement_status(latest_payment_snapshot)

    if bucket == "payment_mismatch":
        return verification_status == "mismatch"
    if bucket == "missing_reference":
        return verification_status == "missing_reference"
    if bucket == "pending_settlement":
        return settlement_status == "pending_settlement"
    if bucket == "settlement_exception":
        return settlement_status == "settlement_exception"
    if bucket == "refund_ready":
        return _is_refund_ready(context, verification_status=verification_status)
    if bucket == "finance_refunds":
        return refund_summary(context)["status"] != "none"
    return False


def _derive_settlement_status(payment_snapshot: PaymentTransactionSnapshot | None) -> str | None:
    if payment_snapshot is None:
        return None
    raw = payment_snapshot.raw_reference_snapshot_json or {}
    raw_status = raw.get("settlement_status")
    if isinstance(raw_status, str) and raw_status.strip():
        return raw_status.strip()
    if payment_snapshot.payment_status in {"pending_settlement", "settled", "settlement_exception", "manually_reconciled"}:
        return payment_snapshot.payment_status
    return None


def _compute_overdue_state(
    db: Session,
    context: OrderOperationContext,
    *,
    same_day_policy_cache: dict[str, SameDayEligibilityPolicy | None] | None = None,
) -> OverdueState | None:
    operation = context.operation
    now = datetime.now(UTC)
    pre_ready_statuses = {"needs_printing", "ready_to_pack", "picked"}

    if _is_store_pickup_route(operation.route_code):
        if operation.current_status in pre_ready_statuses and operation.placed_at:
            target = _as_utc(operation.placed_at) + _hours(48)
            if now > target:
                return OverdueState("pickup_ready_overdue", "Pickup not made ready within 48 hours", target)
        if operation.current_status == "ready":
            ready_at = _as_utc(operation.latest_operational_event_at)
            target = _add_working_days(ready_at, 4)
            if now > target:
                return OverdueState("customer_collection_overdue", "Customer pickup window expired", target)
        return None

    if operation.service_level_code == "same_day":
        policy = _resolve_same_day_policy_cached(db, operation, same_day_policy_cache)
        if operation.placed_at and policy is not None:
            packing_target = _same_day_cutoff_target(_as_utc(operation.placed_at), policy.cutoff_time_local)
            if operation.current_status in pre_ready_statuses and now > packing_target:
                return OverdueState("packing_overdue", "Same-day order missed pack cutoff", packing_target)
            dispatch_target = packing_target + _hours(1)
            if operation.current_status == "ready" and now > dispatch_target:
                return OverdueState("dispatch_overdue", "Same-day order missed dispatch cutoff", dispatch_target)
            completion_target = packing_target + _hours(10)
            if operation.current_status == "in_progress" and now > completion_target:
                return OverdueState("delivery_completion_overdue", "Same-day order missed completion window", completion_target)
        return None

    if operation.placed_at and operation.current_status in pre_ready_statuses:
        target = _as_utc(operation.placed_at) + _hours(24)
        if now > target:
            return OverdueState("packing_overdue", "Order not packed within 24 hours", target)

    if operation.current_status == "ready":
        target = _as_utc(operation.latest_operational_event_at) + _hours(24)
        if now > target:
            return OverdueState("dispatch_overdue", "Dispatch handover is overdue", target)

    if operation.current_status == "in_progress" and operation.placed_at:
        business_days = 5 if operation.service_level_code == "extended" else 3
        target = _add_working_days(_as_utc(operation.placed_at), business_days)
        if now > target:
            return OverdueState("delivery_completion_overdue", "Delivery completion is overdue", target)
    return None


def _delivery_mapping_blocked_reason(operation: OrderOperation) -> str | None:
    if operation.current_status != "needs_printing":
        return None
    if operation.service_level_code in {"pickup", "locker"}:
        return None
    if not operation.delivery_area_code or not operation.state_code or not operation.coverage_code:
        return "Delivery area mapping required before printing."
    return None


def _has_printing_commercial_clearance(operation: OrderOperation) -> bool:
    return bool(_has_approved_zero_value_exception(operation) or (operation.is_actionable and operation.payment_state == "cleared"))


def _infer_coverage_code_from_area(area: DeliveryArea | None) -> str | None:
    if area is None:
        return None
    return delivery_coverage_code(delivery_area_code=area.delivery_area_code,
                                  state_code=area.state_code, zone_group_code=area.zone_group_code)


def _coverage_label(value: str | None) -> str:
    if not value:
        return "Not mapped"
    labels = {
        "lagos_mainland": "Lagos Mainland",
        "lagos_island": "Lagos Island",
        "interstate": "Interstate",
        "international": "International",
    }
    return labels.get(value, _title_case(value))


def _build_overdue_timeline_entries(
    db: Session,
    context: OrderOperationContext,
    workflow_events: list[TimelineEntry],
) -> list[TimelineEntry]:
    operation = context.operation
    if operation.placed_at is None:
        return []

    entries: list[TimelineEntry] = []
    pre_ready_statuses = {"needs_printing", "ready_to_pack", "picked"}
    placed_at = _as_utc(operation.placed_at)
    ready_at = _status_time(workflow_events, "ready") or _fallback_status_time(operation, {"ready", "in_progress", "delivered", "closed"})
    in_progress_at = _status_time(workflow_events, "in_progress") or _fallback_status_time(operation, {"in_progress", "delivered", "closed"})
    delivered_at = _status_time(workflow_events, "delivered") or _fallback_status_time(operation, {"delivered", "closed"})

    if _is_store_pickup_route(operation.route_code):
        pickup_ready_target = placed_at + _hours(48)
        if ready_at and ready_at > pickup_ready_target:
            entries.append(
                _overdue_timeline_entry(
                    "pickup_ready_overdue",
                    pickup_ready_target,
                    _resolved_sla_note("Order reached ready", pickup_ready_target, ready_at),
                )
            )
        elif operation.current_status in pre_ready_statuses and datetime.now(UTC) > pickup_ready_target:
            entries.append(
                _overdue_timeline_entry(
                    "pickup_ready_overdue",
                    pickup_ready_target,
                    _active_sla_note(pickup_ready_target),
                )
            )

        if ready_at:
            collection_target = _add_working_days(ready_at, 4)
            if delivered_at and delivered_at > collection_target:
                entries.append(
                    _overdue_timeline_entry(
                        "customer_collection_overdue",
                        collection_target,
                        _resolved_sla_note("Order was closed", collection_target, delivered_at),
                    )
                )
            elif operation.current_status == "ready" and datetime.now(UTC) > collection_target:
                entries.append(
                    _overdue_timeline_entry(
                        "customer_collection_overdue",
                        collection_target,
                        _active_sla_note(collection_target),
                    )
                )
        return entries

    if operation.service_level_code == "same_day":
        policy = _resolve_same_day_policy(db, operation)
        if policy is None:
            return entries
        packing_target = _same_day_cutoff_target(placed_at, policy.cutoff_time_local)
        if ready_at and ready_at > packing_target:
            entries.append(
                _overdue_timeline_entry(
                    "packing_overdue",
                    packing_target,
                    _resolved_sla_note("Order reached ready", packing_target, ready_at),
                )
            )
        elif operation.current_status in pre_ready_statuses and datetime.now(UTC) > packing_target:
            entries.append(
                _overdue_timeline_entry(
                    "packing_overdue",
                    packing_target,
                    _active_sla_note(packing_target),
                )
            )

        dispatch_target = packing_target + _hours(1)
        if in_progress_at and in_progress_at > dispatch_target:
            entries.append(
                _overdue_timeline_entry(
                    "dispatch_overdue",
                    dispatch_target,
                    _resolved_sla_note("Delivery handover started", dispatch_target, in_progress_at),
                )
            )
        elif operation.current_status == "ready" and datetime.now(UTC) > dispatch_target:
            entries.append(
                _overdue_timeline_entry(
                    "dispatch_overdue",
                    dispatch_target,
                    _active_sla_note(dispatch_target),
                )
            )

        completion_target = packing_target + _hours(10)
        if delivered_at and delivered_at > completion_target:
            entries.append(
                _overdue_timeline_entry(
                    "delivery_completion_overdue",
                    completion_target,
                    _resolved_sla_note("Order was delivered", completion_target, delivered_at),
                )
            )
        elif operation.current_status == "in_progress" and datetime.now(UTC) > completion_target:
            entries.append(
                _overdue_timeline_entry(
                    "delivery_completion_overdue",
                    completion_target,
                    _active_sla_note(completion_target),
                )
            )
        return entries

    packing_target = placed_at + _hours(24)
    if ready_at and ready_at > packing_target:
        entries.append(
            _overdue_timeline_entry(
                "packing_overdue",
                packing_target,
                _resolved_sla_note("Order reached ready", packing_target, ready_at),
            )
        )
    elif operation.current_status in pre_ready_statuses and datetime.now(UTC) > packing_target:
        entries.append(
            _overdue_timeline_entry(
                "packing_overdue",
                packing_target,
                _active_sla_note(packing_target),
            )
        )

    if ready_at:
        dispatch_target = ready_at + _hours(24)
        if in_progress_at and in_progress_at > dispatch_target:
            entries.append(
                _overdue_timeline_entry(
                    "dispatch_overdue",
                    dispatch_target,
                    _resolved_sla_note("Delivery handover started", dispatch_target, in_progress_at),
                )
            )
        elif operation.current_status == "ready" and datetime.now(UTC) > dispatch_target:
            entries.append(
                _overdue_timeline_entry(
                    "dispatch_overdue",
                    dispatch_target,
                    _active_sla_note(dispatch_target),
                )
            )

    business_days = 5 if operation.service_level_code == "extended" else 3
    completion_target = _add_working_days(placed_at, business_days)
    if delivered_at and delivered_at > completion_target:
        entries.append(
            _overdue_timeline_entry(
                "delivery_completion_overdue",
                completion_target,
                _resolved_sla_note("Order was delivered", completion_target, delivered_at),
            )
        )
    elif operation.current_status == "in_progress" and datetime.now(UTC) > completion_target:
        entries.append(
            _overdue_timeline_entry(
                "delivery_completion_overdue",
                completion_target,
                _active_sla_note(completion_target),
            )
        )

    return entries


def _status_time(workflow_events: list[TimelineEntry], to_status: str) -> datetime | None:
    matches = [event.occurred_at for event in workflow_events if event.to_status == to_status]
    if not matches:
        return None
    return min(_as_utc(value) for value in matches)


def _fallback_status_time(operation: OrderOperation, statuses: set[str]) -> datetime | None:
    if operation.current_status not in statuses or operation.latest_operational_event_at is None:
        return None
    return _as_utc(operation.latest_operational_event_at)


def _overdue_timeline_entry(reason_code: str, target_at: datetime, note: str) -> TimelineEntry:
    return TimelineEntry(
        source="sla",
        event_type=reason_code,
        occurred_at=target_at,
        actor="System",
        from_status=None,
        to_status=None,
        note=note,
    )


def _active_sla_note(target_at: datetime) -> str:
    return f"Target was {_format_audit_timestamp(target_at)}. This breach is still active."


def _resolved_sla_note(label: str, target_at: datetime, resolved_at: datetime) -> str:
    return f"Target was {_format_audit_timestamp(target_at)}. {label} at {_format_audit_timestamp(resolved_at)} after the target."


def _format_audit_timestamp(value: datetime) -> str:
    return _as_utc(value).strftime("%d %b %Y, %H:%M UTC")


def _resolve_same_day_policy(db: Session, operation: OrderOperation) -> SameDayEligibilityPolicy | None:
    if operation.same_day_policy_version_used:
        return db.get(SameDayEligibilityPolicy, operation.same_day_policy_version_used)
    return (
        db.query(SameDayEligibilityPolicy)
        .filter(SameDayEligibilityPolicy.store_code == "uby")
        .filter(SameDayEligibilityPolicy.service_level_code == "same_day")
        .filter(SameDayEligibilityPolicy.is_active.is_(True))
        .order_by(SameDayEligibilityPolicy.updated_at.desc())
        .first()
    )


def _resolve_same_day_policy_cached(
    db: Session,
    operation: OrderOperation,
    cache: dict[str, SameDayEligibilityPolicy | None] | None,
) -> SameDayEligibilityPolicy | None:
    if cache is None:
        return _resolve_same_day_policy(db, operation)
    if operation.same_day_policy_version_used:
        key = f"policy:{operation.same_day_policy_version_used}"
    else:
        key = "active:uby:same_day"
    if key not in cache:
        cache[key] = _resolve_same_day_policy(db, operation)
    return cache[key]


def _same_day_cutoff_target(placed_at: datetime, cutoff_time_local: str) -> datetime:
    timezone = ZoneInfo("Africa/Lagos")
    local_placed = placed_at.astimezone(timezone)
    hour_text, minute_text = cutoff_time_local.split(":", 1)
    local_target = local_placed.replace(
        hour=int(hour_text),
        minute=int(minute_text),
        second=0,
        microsecond=0,
    )
    return local_target.astimezone(UTC)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _add_working_days(value: datetime, days: int) -> datetime:
    current = value
    added = 0
    while added < days:
        current += _hours(24)
        if current.weekday() < 5:
            added += 1
    return current


def _hours(value: int) -> timedelta:
    return timedelta(hours=value)


def _is_store_pickup_route(route_code: str | None) -> bool:
    normalized = (route_code or "").lower()
    return "pickup" in normalized and "delivery" not in normalized


def _is_refund_ready(context: OrderOperationContext, *, verification_status: str | None) -> bool:
    latest_payment_snapshot = context.payment_snapshots[0] if context.payment_snapshots else None
    if latest_payment_snapshot is None or verification_status != "verified" or not latest_payment_snapshot.provider_transaction_ref:
        return False
    return any(
        case.approved_at is not None
        and case.current_status not in {"closed", "rejected"}
        and case.financial_effect_mode in {"refund_required", "full_refund", "partial_refund"}
        for case in context.resolutions
    )


def _normalize_customer_email(customer_ref: str | None) -> str | None:
    if not customer_ref or "@" not in customer_ref:
        return None
    return customer_ref.strip().lower()


def _derive_ymir_order_source_ref(operation: OrderOperation) -> str | None:
    external_ref = str(operation.external_order_ref or "").strip()
    if not external_ref:
        return None
    if external_ref.startswith(("woo_order:", "shopify_order:")):
        return external_ref

    storefront_code = str(operation.storefront_code or "").strip().lower()
    if storefront_code in {"woocommerce", "woo", "woo_ecom"}:
        return f"woo_order:{external_ref}"
    if storefront_code in {"shopify", "shopify_wholesale"}:
        return f"shopify_order:{external_ref}"
    return None


def _emit_fulfillment_notification_to_ymir(
    *,
    db: Session,
    context: OrderOperationContext,
    route: FulfillmentRoute | None,
    event_type: str,
    handover: HandoverRecord | None,
    provider: Provider | None,
) -> bool:
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        return False

    customer_email = _normalize_customer_email(context.operation.customer_ref)
    source_ref = _derive_ymir_order_source_ref(context.operation)
    if customer_email is None or source_ref is None:
        return False

    from app.services.notification_handoff import enqueue_notification
    enqueue_notification(db, order_id=context.operation.id, payload={
        "event_type": event_type,
        "source_ref": source_ref,
        "recipient": {
            "email": customer_email,
            "name": context.operation.customer_name_snapshot,
        },
        "payload": _build_ymir_fulfillment_payload(
            context=context,
            route=route,
            event_type=event_type,
            handover=handover,
            provider=provider,
        ),
        "occurrence_key": f"{event_type}:{source_ref}",
    })
    return True


def _post_fulfillment_notification_to_ymir(payload: dict) -> bool:
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        return False
    try:
        response = httpx.post(
            f"{settings.ymir_admin_base_url.rstrip('/')}/internal/notifications/cart-titan/fulfillment",
            json=payload,
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        logger.exception("Failed to hand off %s fulfillment notification", payload.get("event_type"))
        return False
    return True


def _build_ymir_fulfillment_payload(
    *,
    context: OrderOperationContext,
    route: FulfillmentRoute | None,
    event_type: str,
    handover: HandoverRecord | None,
    provider: Provider | None,
) -> dict[str, object]:
    operation = context.operation
    route_name = route.route_name if route is not None else "BuyBetter Fulfillment"
    support_phone = (provider.contact_phone if provider is not None else None) or "+234 800 BUYBETTER"
    store = {
        "name": route_name,
        "short_name": route_name,
        "address_line_1": "12 Admiralty Way",
        "address_line_2": "Lekki Phase 1, Lagos",
        "hours": "Please contact support for opening hours.",
        "support_phone": support_phone,
        "support_phone_e164": support_phone,
    }
    payload: dict[str, object] = {
        "brand": {
            "company_name": "BuyBetter",
            "ops_label": "Operations",
            "primary_color": "#0f766e",
            "text_color": "#111827",
        },
        "order": {
            "number": operation.external_order_ref,
            "placed_at": _format_notification_datetime(operation.placed_at),
            "purchased_at": _format_notification_datetime(operation.placed_at),
            "subtotal_amount": _format_money(operation.currency_code, operation.order_total_amount),
            "tax_amount": _format_money(operation.currency_code, Decimal("0")),
            "tax_rate": None,
            "total_amount": _format_money(operation.currency_code, operation.order_total_amount),
            "payment_method": None,
            "receipt_url": None,
        },
        "store": store,
        "booking_url": None,
        "returns_window_days": 30,
        "reply_to_is_monitored": False,
        "items": [
            {
                "name": _line_display_name(line.product_name_snapshot, line.variant_name_snapshot),
                "quantity": line.quantity_ordered,
                "price": _format_money(operation.currency_code, line.unit_price_amount),
                "total": _format_money(operation.currency_code, line.line_total_amount),
                "unit_price": _format_money(operation.currency_code, line.unit_price_amount),
                "size": None,
            }
            for line in context.lines
        ],
    }
    if event_type == "pickup_ready":
        payload["order"] = {
            **payload["order"],
            "pickup_code": operation.external_order_ref,
            "pickup_window": "Please collect during the confirmed pickup window.",
            "ready_at": _format_notification_datetime(datetime.now(UTC)),
        }
        payload["store"] = {
            **store,
            "name": "Lekki Store" if route_name == "BuyBetter Fulfillment" else route_name,
            "short_name": "Lekki Store" if route_name == "BuyBetter Fulfillment" else route_name,
            "hours": "Please contact support for pickup hours.",
        }
        payload["fulfillment"] = {
            "pickup_store": route_name,
            "hours": "Please contact support for pickup hours.",
            "hold_until": None,
            "pickup_code": operation.external_order_ref,
            "map_url": None,
        }
        return payload

    provider_name = provider.provider_name if provider is not None else ((context.assignments[0].provider_code.upper()) if context.assignments else "BuyBetter Logistics")
    payload["order"] = {
        **payload["order"],
        "route_type": route_name,
        "delivery_window": "Your delivery is now in progress.",
    }
    payload["delivery"] = {
        "provider_name": provider_name,
        "destination_label": "your saved delivery address",
        "support_phone": support_phone,
        "issue_note": "We will keep you updated if anything changes.",
    }
    payload["fulfillment"] = {
        "carrier": provider_name,
        "service": "standard",
        "destination": "your saved delivery address",
        "eta": "Your delivery is now in progress.",
        "dispatched_at": _format_notification_datetime(handover.handed_over_at if handover is not None else None),
        "tracking_url": None,
    }
    return payload


def _line_display_name(product_name: str, variant_name: str | None) -> str:
    if variant_name:
        return f"{product_name} - {variant_name}"
    return product_name


def _format_notification_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    return _as_utc(value).strftime("%Y-%m-%d %I:%M %p UTC")


def _format_money(currency_code: str, amount: Decimal | None) -> str | None:
    if amount is None:
        return None
    normalized = amount.quantize(Decimal("0.01"))
    prefix = "₦" if currency_code.upper() == "NGN" else f"{currency_code.upper()} "
    return f"{prefix}{normalized:,.2f}"


def _can_retry_customer_comm(context: OrderOperationContext, event: FulfillmentEvent) -> bool:
    if event.event_type == "pickup_ready_email_requested":
        return context.operation.current_status == "ready" and _is_store_pickup_route(context.operation.route_code)
    if event.event_type == "delivery_dispatch_notification_requested":
        return context.operation.current_status in {
            "ready",
            "in_progress",
            "delivery_exception",
        }
    return False


def _require_customer_comm_retry_permission(auth: AuthContext, event: FulfillmentEvent) -> None:
    if event.event_type == "pickup_ready_email_requested" and "pickup.notification.send" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if event.event_type == "delivery_dispatch_notification_requested" and not any(
        permission in auth.permissions for permission in {"handover.record", "provider_status.update", "order.status.override"}
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


def _require_operations(db: Session, order_operation_ids: list[UUID]) -> list[OrderOperationContext]:
    contexts = [_require_operation_context(db, order_operation_id) for order_operation_id in order_operation_ids]
    if not contexts:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="no order operations were provided")
    return contexts


def _require_operation_context(db: Session, order_operation_id: UUID, *, lock: bool = False) -> OrderOperationContext:
    if lock:
        # PostgreSQL holds this lock through validation and the final commit.
        db.scalar(select(OrderOperation).where(OrderOperation.id == order_operation_id)
                  .with_for_update().execution_options(populate_existing=True))
    context = get_order_operation_context(db, order_operation_id)
    if context is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    return context


def _require_resolution_case(db: Session, resolution_case_id: UUID) -> ResolutionCase:
    case = get_resolution_case(db, resolution_case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="resolution case not found")
    return case


def _resolve_required_fulfillment_method_code(route: FulfillmentRoute | None) -> str | None:
    if route is None:
        return "provider_delivery"
    if route.provider_fulfillment_method_code:
        return route.provider_fulfillment_method_code
    if route.handover_mode == "pickup":
        return "store_pickup"
    if route.handover_mode == "provider_pickup":
        return "provider_pickup"
    return "provider_delivery"


def _is_pickup_fulfillment_method(method_code: str | None) -> bool:
    return method_code in {"store_pickup", "locker_pickup"}


def _pickup_location_code(operation: OrderOperation, route: FulfillmentRoute | None) -> str:
    return operation.pickup_location_code or (route.route_code if route is not None else operation.route_code)


def _pickup_location_label(operation: OrderOperation, route: FulfillmentRoute | None) -> str:
    return operation.pickup_location_label or (route.route_name if route is not None else operation.route_code)


def _pickup_readiness_policy(operation: OrderOperation, route: FulfillmentRoute | None) -> str:
    if (getattr(operation, "fulfillment_override", None) or {}).get("kind") == "return_pickup":
        return "arrival_required"
    route_policy = getattr(route, "pickup_readiness_policy", None) if route is not None else None
    if route_policy in PICKUP_READINESS_POLICIES:
        return str(route_policy)
    haystack = " ".join(
        value or ""
        for value in (
            operation.pickup_location_code,
            operation.pickup_location_label,
            route.route_code if route is not None else None,
            route.route_name if route is not None else None,
        )
    ).lower()
    if "locker" in haystack:
        return "deposit_required"
    if "surulere" in haystack:
        return "arrival_required"
    return "immediate"


def _pickup_availability_state(operation: OrderOperation, route: FulfillmentRoute | None, events: list[FulfillmentEvent]) -> str | None:
    method_code = _resolve_required_fulfillment_method_code(route)
    if not _is_pickup_fulfillment_method(method_code):
        return None
    if operation.current_status != "ready":
        return "not_ready"
    policy = _pickup_readiness_policy(operation, route)
    if policy == "immediate":
        return "available"
    event_types = {event.event_type for event in current_events(operation, events)}
    if policy == "arrival_required":
        return "available" if "pickup_arrived_at_location" in event_types else "arrival_pending"
    if policy == "deposit_required":
        return "available" if "locker_deposited" in event_types else "deposit_pending"
    return "available"


def _pickup_pending_note(operation: OrderOperation, route: FulfillmentRoute | None) -> str:
    policy = _pickup_readiness_policy(operation, route)
    location_label = _pickup_location_label(operation, route)
    if policy == "deposit_required":
        return f"Order must be deposited at {location_label} before customer pickup notification or collection."
    return f"Order must arrive at {location_label} before customer pickup notification or collection."


def _record_pickup_availability_event(
    db: Session,
    operation: OrderOperation,
    *,
    event_type: str,
    actor_ref: str,
    note: str | None,
) -> None:
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type=event_type,
            from_status=operation.current_status,
            to_status=operation.current_status,
            actor_type="user",
            actor_ref=actor_ref,
            note=note,
        ),
    )
    operation.latest_operational_event_at = datetime.now(UTC)


def _require_pickup_order(operation: OrderOperation, route: FulfillmentRoute | None) -> None:
    if not _is_pickup_fulfillment_method(_resolve_required_fulfillment_method_code(route)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="this order is not a pickup order")


def _require_pickup_pending_availability(
    operation: OrderOperation,
    route: FulfillmentRoute | None,
    *,
    expected_policy: str,
) -> None:
    _require_pickup_order(operation, route)
    if operation.current_status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only ready pickup orders can use this action")
    policy = _pickup_readiness_policy(operation, route)
    if policy != expected_policy:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="this pickup route does not require that readiness step")


def _require_pickup_available(operation: OrderOperation, route: FulfillmentRoute | None, db: Session) -> None:
    _require_pickup_order(operation, route)
    if operation.current_status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only ready pickup orders can use this action")
    events = list_fulfillment_events(db, operation.id)
    availability_state = _pickup_availability_state(operation, route, events)
    if availability_state == "available":
        return
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_pickup_pending_note(operation, route))


def _require_resolution_approval_permission(auth: AuthContext, case: ResolutionCase) -> None:
    if case.resolution_type == "stock_exception":
        raise HTTPException(409, "Use the product-resolution approval action")
    if case.resolution_type not in {"cancellation", "refund", "exchange", "replacement", "redelivery"}:
        raise HTTPException(422, "Unsupported resolution type")
    if case.resolution_type in {"exchange", "replacement", "redelivery"} and "exchange.approve" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if case.resolution_type == "refund" and "refund.approve" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if case.resolution_type == "cancellation" and case.financial_effect_mode in {"full_refund", "partial_refund", "refund_required"}:
        if "refund.approve" not in auth.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
        return
    if case.resolution_type == "cancellation" and "cancellation.approve" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


def _require_actionable(operation: OrderOperation) -> None:
    if operation.current_status in LEGACY_OUTCOMES:
        raise HTTPException(409, "Historical order outcome requires review before any fulfilment action")
    db = object_session(operation)
    if db is not None and db.scalar(select(ResolutionCase.id).where(
        ResolutionCase.order_operation_id == operation.id,
        ResolutionCase.current_status.notin_(("closed", "rejected")),
    ).limit(1)):
        raise HTTPException(409, "Resolve the open order case before continuing")
    if operation.current_status == "needs_resolution":
        raise HTTPException(409, "Operational hold: confirm the reason and next action with the Logistics lead")
    if operation.current_status == "needs_reconciliation":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_reconciliation_blocked_reason(operation))
    if _has_approved_zero_value_exception(operation) and operation.is_actionable:
        return
    if operation.payment_state != "cleared":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="payment is still on hold")
    if not operation.is_actionable:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Operational hold: confirm the reason and next action with the Logistics lead")


def _require_printable_commercial_snapshot(context: OrderOperationContext) -> None:
    if context.operation.current_status == "needs_reconciliation":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_reconciliation_blocked_reason(context.operation))
    if not context.lines:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="commercial snapshot required before printing")
    if not any(line.quantity_ordered > 0 for line in context.lines):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="positive item quantity required before printing")
    _require_current_free_goods_approval(context)
    if not _has_approved_zero_value_exception(context.operation):
        if not any(line.line_total_amount > 0 for line in context.lines):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="positive line total required before printing")
        if context.operation.order_total_amount <= 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="positive order total required before printing")


def _require_current_free_goods_approval(context: OrderOperationContext) -> None:
    if context.operation.approved_zero_value_exception and context.operation.zero_value_exception_snapshot is not None:
        if approval_snapshot(context.operation, context.lines) != context.operation.zero_value_exception_snapshot:
            raise HTTPException(status_code=409, detail="free-goods approval no longer matches this order; review it again")


def _has_approved_zero_value_exception(operation: OrderOperation) -> bool:
    return has_approved_exception(operation)


def _reconciliation_blocked_reason(operation: OrderOperation) -> str:
    labels = {
        "missing_delivery_mapping": "delivery area mapping required before printing",
    }
    reasons = [labels.get(str(reason), str(reason).replace("_", " ")) for reason in (operation.reconciliation_block_reasons or [])]
    if not reasons:
        return "This order needs source reconciliation before fulfillment."
    return "This order needs source reconciliation before fulfillment: " + ", ".join(reasons)


def _transition_operation(
    db: Session,
    operation: OrderOperation,
    to_status: str,
    event_type: str,
    actor_ref: str,
    note: str | None,
    *,
    actor_type: str = "user",
) -> None:
    previous_status = operation.current_status
    operation.current_status = to_status
    operation.latest_operational_event_at = datetime.now(UTC)
    event = create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type=event_type,
            from_status=previous_status,
            to_status=to_status,
            actor_type=actor_type,
            actor_ref=actor_ref,
            note=note,
        ),
    )

    from app.services.woo_fulfillment_sync import enqueue_milestone
    enqueue_milestone(db, operation, event)
    from app.services.shopify_fulfillment_sync import enqueue_milestone as enqueue_shopify_milestone
    enqueue_shopify_milestone(db, operation, event)
