"""Scope new fulfilment work without reinterpreting historical assignments as trips."""
from datetime import UTC


def utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def current_rows(order, rows, timestamp):
    start = getattr(order, 'attempt_started_at', None)
    if start is None:
        return list(rows)
    return [row for row in rows if utc(getattr(row, timestamp)) >= utc(start)]


def current_events(order, events):
    return current_rows(order, events, 'occurred_at')


def require_current_attempt(db, order_id, expected_attempt):
    from fastapi import HTTPException
    from app.services.operations import _require_operation_context
    order = _require_operation_context(db, order_id, lock=True).operation
    if ((expected_attempt is not None and expected_attempt != order.attempt_number)
            or (order.attempt_started_at is not None and expected_attempt is None)):
        raise HTTPException(409, 'The delivery attempt changed. Refresh before continuing.')
