from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect

revision: str = "20260902_0024"
down_revision: str | Sequence[str] | None = "20260828_0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _index_exists(table_name: str, index_name: str) -> bool:
    bind = op.get_bind()
    inspector = inspect(bind)
    if table_name not in set(inspector.get_table_names()):
        return True
    return index_name in {row["name"] for row in inspector.get_indexes(table_name)}


def _table_exists(table_name: str) -> bool:
    bind = op.get_bind()
    inspector = inspect(bind)
    return table_name in set(inspector.get_table_names())


def _create_index(index_name: str, table_name: str, columns: list[str]) -> None:
    if not _index_exists(table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _drop_index(index_name: str, table_name: str) -> None:
    if _table_exists(table_name) and _index_exists(table_name, index_name):
        op.drop_index(index_name, table_name=table_name)


def upgrade() -> None:
    _create_index(
        "ix_order_operation_status_latest",
        "order_operation",
        ["current_status", "latest_operational_event_at", "created_at"],
    )
    _create_index("ix_order_operation_placed_at", "order_operation", ["placed_at"])
    _create_index("ix_order_operation_route_code", "order_operation", ["route_code"])
    _create_index("ix_order_operation_service_level_code", "order_operation", ["service_level_code"])
    _create_index("ix_resolution_case_order_status", "resolution_case", ["order_operation_id", "current_status"])
    _create_index("ix_order_operation_line_order_operation_id", "order_operation_line", ["order_operation_id"])
    _create_index("ix_fulfillment_event_order_operation_id", "fulfillment_event", ["order_operation_id"])
    _create_index("ix_provider_assignment_order_operation_id", "provider_assignment", ["order_operation_id"])
    _create_index("ix_provider_status_update_order_operation_id", "provider_status_update", ["order_operation_id"])
    _create_index("ix_quality_check_order_operation_id", "quality_check", ["order_operation_id"])
    _create_index("ix_handover_record_order_operation_id", "handover_record", ["order_operation_id"])
    _create_index("ix_payment_transaction_snapshot_order_operation_id", "payment_transaction_snapshot", ["order_operation_id"])
    _create_index("ix_print_batch_item_order_operation_id", "print_batch_item", ["order_operation_id"])


def downgrade() -> None:
    _drop_index("ix_print_batch_item_order_operation_id", "print_batch_item")
    _drop_index("ix_payment_transaction_snapshot_order_operation_id", "payment_transaction_snapshot")
    _drop_index("ix_handover_record_order_operation_id", "handover_record")
    _drop_index("ix_quality_check_order_operation_id", "quality_check")
    _drop_index("ix_provider_status_update_order_operation_id", "provider_status_update")
    _drop_index("ix_provider_assignment_order_operation_id", "provider_assignment")
    _drop_index("ix_fulfillment_event_order_operation_id", "fulfillment_event")
    _drop_index("ix_order_operation_line_order_operation_id", "order_operation_line")
    _drop_index("ix_resolution_case_order_status", "resolution_case")
    _drop_index("ix_order_operation_service_level_code", "order_operation")
    _drop_index("ix_order_operation_route_code", "order_operation")
    _drop_index("ix_order_operation_placed_at", "order_operation")
    _drop_index("ix_order_operation_status_latest", "order_operation")
