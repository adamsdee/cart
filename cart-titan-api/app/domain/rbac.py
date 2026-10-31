from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RoleDefinition:
    code: str
    label: str
    description: str
    permission_keys: tuple[str, ...]


PERMISSION_DEFINITIONS: dict[str, str] = {
    "stock_resolution.recover": "Order Processing confirms physically found original products before a customer decision",
    "stock_resolution.decide": "Record customer-approved stock resolution decisions",
    "queue.read": "Read operational queues",
    "order.read": "Read order details",
    "print_batch.create": "Create print batches",
    "order.pack.mark": "Mark order packed and ready for QC",
    "qc.perform": "Pass or fail QC",
    "order.status.override": "Move an order backward in the controlled pre-dispatch workflow",
    "order.reconciliation.retry": "Retry source reconciliation for held Woo orders",
    "zero_value_exception.approve": "Approve legitimate zero-value orders for fulfillment",
    "provider.assign": "Assign provider or pickup lane",
    "handover.record": "Record internal handover",
    "provider_status.update": "Record post-handover provider status",
    "pickup.notification.send": "Send pickup-ready customer notification",
    "pickup.collection.record": "Record customer pickup collection",
    "proof.capture": "Capture proof for handover or fulfillment",
    "delivery_cost.record": "Record actual provider delivery cost",
    "exception.manage": "Manage operational exceptions",
    "resolution.case.create": "Open cancellation, refund, exchange, or replacement cases",
    "cancellation.approve": "Approve pre-handover cancellation decisions",
    "exchange.approve": "Approve exchange or replacement decisions",
    "payment_status.read": "Read payment status context",
    "settlement_status.read": "Read settlement status context",
    "payment_reference.read": "Read payment and provider references",
    "payment_verification.review": "Review verified payment evidence and mismatches",
    "refund.initiate": "Initiate refund flow",
    "refund.approve": "Approve refund flow",
    "override.reopen": "Reopen or override restricted records",
    "provider.settings.approve": "Approve or reject provider master data changes",
    "admin.settings": "Manage Cart Titan settings",
    "view_cart_titan_diagnostics": "View Cart Titan diagnostics and audit history",
    "productivity.read": "View team productivity and KPI performance",
    "productivity.manage": "Set productivity KPI targets",
}


ROLE_DEFINITIONS: tuple[RoleDefinition, ...] = (
    RoleDefinition(
        code="provider_user",
        label="Provider User",
        description="External provider user limited to assigned delivery updates.",
        permission_keys=(),
    ),
    RoleDefinition(
        code="customer_service",
        label="Customer Service",
        description="Supports customers with order lookup, held-order source reconciliation, and first-line resolution cases.",
        permission_keys=("queue.read", "order.read", "order.reconciliation.retry", "resolution.case.create", "productivity.read", "stock_resolution.decide"),
    ),
    RoleDefinition(
        code="order_processor",
        label="Order Processor",
        description="Picks next actionable orders, prints packets, and marks orders packed.",
        permission_keys=("queue.read", "order.read", "print_batch.create", "order.pack.mark", "qc.perform", "resolution.case.create", "productivity.read", "stock_resolution.recover"),
    ),
    RoleDefinition(
        code="order_processing_lead",
        label="Order Processing Lead",
        description="Supervises the pre-handover lane and approves simple cancellation decisions.",
        permission_keys=(
            "stock_resolution.recover",
            "queue.read",
            "order.read",
            "print_batch.create",
            "order.pack.mark",
            "qc.perform",
            "resolution.case.create",
            "cancellation.approve",
            "exchange.approve",
            "order.status.override",
            "order.reconciliation.retry",
            "productivity.read",
            "productivity.manage",
        ),
    ),
    RoleDefinition(
        code="qc_operator",
        label="QC Operator",
        description="Checks packed orders and records QC outcome.",
        permission_keys=("queue.read", "order.read", "qc.perform", "productivity.read"),
    ),
    RoleDefinition(
        code="logistics_coordinator",
        label="Logistics Coordinator",
        description="Assigns provider or pickup lane and records handover.",
        permission_keys=(
            "queue.read",
            "order.read",
            "provider.assign",
            "handover.record",
            "pickup.notification.send",
            "pickup.collection.record",
            "proof.capture",
            "productivity.read",
        ),
    ),
    RoleDefinition(
        code="logistics_tracker",
        label="Logistics Tracker",
        description="Tracks in-flight orders and records provider-side updates and actual cost.",
        permission_keys=("queue.read", "order.read", "provider_status.update", "delivery_cost.record", "proof.capture", "productivity.read"),
    ),
    RoleDefinition(
        code="logistics_lead",
        label="Logistics Lead",
        description="Oversees logistics work and resolves exceptions or controlled rework.",
        permission_keys=(
            "queue.read",
            "order.read",
            "provider.assign",
            "handover.record",
            "provider_status.update",
            "pickup.notification.send",
            "pickup.collection.record",
            "proof.capture",
            "delivery_cost.record",
            "exception.manage",
            "resolution.case.create",
            "refund.initiate",
            "override.reopen",
            "order.status.override",
            "provider.settings.approve",
            "productivity.read",
            "productivity.manage",
        ),
    ),
    RoleDefinition(
        code="finance_officer",
        label="Finance Officer",
        description="Reviews payment evidence, settlement posture, and refund review context.",
        permission_keys=(
            "queue.read",
            "order.read",
            "payment_status.read",
            "settlement_status.read",
            "payment_reference.read",
            "payment_verification.review",
        ),
    ),
    RoleDefinition(
        code="finance_lead",
        label="Finance Lead",
        description="Owns refund authority and finance-side payment mismatch resolution.",
        permission_keys=(
            "queue.read",
            "order.read",
            "payment_status.read",
            "settlement_status.read",
            "payment_reference.read",
            "payment_verification.review",
            "refund.initiate",
            "refund.approve",
            "exception.manage",
            "zero_value_exception.approve",
        ),
    ),
    RoleDefinition(
        code="head_ops",
        label="Head Ops",
        description="Full operational control and final escalation lane.",
        # Admins retain every operational action for testing and oversight.
        permission_keys=tuple(PERMISSION_DEFINITIONS),
    ),
)
