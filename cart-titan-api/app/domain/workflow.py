from __future__ import annotations

ORDER_QUEUE_BUCKETS: tuple[str, ...] = (
    "needs_reconciliation",
    "needs_printing",
    "ready_to_pack",
    "picked",
    "ready",
    "needs_resolution",
    "completed",
    "cancelled",
    "refunded",
    "returned",
    "closed",
    "finance_review",
)

DELIVERY_QUEUE_BUCKETS: tuple[str, ...] = (
    "ready",
    "in_progress",
    "needs_attention",
    "completed",
    "cancelled",
    "returned",
    "closed",
)

TERMINAL_ORDER_STATUSES: set[str] = {
    "delivered",
    "pickup_completed",
    "cancelled_complete",
    "refunded_complete",
    "returned_complete",
    "closed",
}

DELIVERY_ATTENTION_STATUSES: set[str] = {
    "delivery_exception",
    "returned",
}
