from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import DeliveryArea, OrderOperation

_PRINTABLE_COVERAGE_CODES = {"lagos_mainland", "lagos_island", "interstate", "international"}


@dataclass(frozen=True)
class DeliveryMappingBackfillResult:
    scanned: int
    updated: int
    missing_area: int
    ambiguous_area: int
    dry_run: bool


@dataclass(frozen=True)
class _ResolvedMapping:
    state_code: str
    coverage_code: str


def backfill_order_delivery_mappings(db: Session, *, apply: bool = False) -> DeliveryMappingBackfillResult:
    operations = list(
        db.scalars(
            select(OrderOperation)
            .where(OrderOperation.current_status == "needs_printing")
            .where(OrderOperation.delivery_area_code.is_not(None))
            .where((OrderOperation.state_code.is_(None)) | (OrderOperation.coverage_code.is_(None)))
        )
    )
    updated = 0
    missing_area = 0
    ambiguous_area = 0

    for operation in operations:
        mapping = _resolve_mapping(db, operation)
        if mapping is None:
            missing_area += 1
            continue
        if mapping == "ambiguous":
            ambiguous_area += 1
            continue

        changed = False
        if operation.state_code is None:
            operation.state_code = mapping.state_code
            changed = True
        if operation.coverage_code is None:
            operation.coverage_code = mapping.coverage_code
            changed = True
        if changed:
            updated += 1

    if apply:
        db.commit()
    else:
        db.rollback()

    return DeliveryMappingBackfillResult(
        scanned=len(operations),
        updated=updated,
        missing_area=missing_area,
        ambiguous_area=ambiguous_area,
        dry_run=not apply,
    )


def _resolve_mapping(db: Session, operation: OrderOperation) -> _ResolvedMapping | str | None:
    area_code = str(operation.delivery_area_code or "").strip()
    if not area_code:
        return None

    areas = list(
        db.scalars(
            select(DeliveryArea)
            .where(DeliveryArea.delivery_area_code == area_code)
            .where(DeliveryArea.is_active.is_(True))
        )
    )
    if not areas:
        return None

    exact_storefront = [area for area in areas if area.store_code == operation.storefront_code]
    candidates = exact_storefront or areas
    mappings = {_mapping_from_area(area) for area in candidates}
    if len(mappings) != 1:
        return "ambiguous"
    return next(iter(mappings))


def _mapping_from_area(area: DeliveryArea) -> _ResolvedMapping:
    return _ResolvedMapping(state_code=area.state_code, coverage_code=_coverage_code_from_area(area))


def _coverage_code_from_area(area: DeliveryArea) -> str:
    if area.zone_group_code in _PRINTABLE_COVERAGE_CODES:
        return area.zone_group_code
    return "interstate"
