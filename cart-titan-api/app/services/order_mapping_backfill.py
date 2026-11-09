from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import DeliveryArea, FulfillmentRoute, OrderOperation
from app.services.delivery_geography import delivery_areas_for_source, delivery_coverage_code
from app.services.storefront_scope import delivery_store_code_for_source


@dataclass(frozen=True)
class DeliveryMappingBackfillResult:
    scanned: int
    updated: int
    missing_area: int
    ambiguous_area: int
    dry_run: bool
    repaired_lagos: int = 0


@dataclass(frozen=True)
class _ResolvedMapping:
    state_code: str
    coverage_code: str


def backfill_order_delivery_mappings(db: Session, *, apply: bool = False, repair_lagos: bool = False) -> DeliveryMappingBackfillResult:
    missing = ((OrderOperation.current_status == "needs_printing") &
               ((OrderOperation.state_code.is_(None)) | (OrderOperation.coverage_code.is_(None))))
    faulty_lagos = ((OrderOperation.state_code.in_(["LA", "Lagos", "NG-LA"])) &
                    (OrderOperation.coverage_code == "interstate") &
                    (OrderOperation.current_status.in_(["needs_reconciliation", "needs_printing", "ready_to_pack", "picked", "ready"])) &
                    (OrderOperation.route_code.in_(select(FulfillmentRoute.route_code).where(
                        FulfillmentRoute.provider_fulfillment_method_code == "provider_delivery"))))
    operations = list(
        db.scalars(
            select(OrderOperation)
            .where(OrderOperation.delivery_area_code.is_not(None))
            .where(faulty_lagos if repair_lagos else missing)
            .with_for_update()
        )
    )
    updated = 0
    missing_area = 0
    ambiguous_area = 0
    repaired_lagos = 0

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
        elif (repair_lagos and operation.coverage_code == "interstate" and
              str(operation.state_code).upper() in {"LA", "LAGOS", "NG-LA"} and
              str(operation.delivery_state or "LA").upper() in {"LA", "LAGOS", "NG-LA"} and
              mapping.state_code == "LA" and mapping.coverage_code in {"lagos_mainland", "lagos_island"}):
            operation.coverage_code = mapping.coverage_code
            repaired_lagos += 1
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
        repaired_lagos=repaired_lagos,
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

    exact_storefront = [area for area in areas if area.store_code == delivery_store_code_for_source(operation.storefront_code)]
    candidates = exact_storefront or areas
    mappings = {_mapping_from_area(area) for area in candidates}
    if len(mappings) != 1:
        return "ambiguous"
    if operation.storefront_code == "woocommerce" and not any(
        area.delivery_area_code == area_code for area in delivery_areas_for_source(db, operation.storefront_code)
    ):
        return None
    return next(iter(mappings))


def _mapping_from_area(area: DeliveryArea) -> _ResolvedMapping | None:
    coverage = delivery_coverage_code(delivery_area_code=area.delivery_area_code,
                                      state_code=area.state_code, zone_group_code=area.zone_group_code)
    return _ResolvedMapping(state_code=area.state_code, coverage_code=coverage) if coverage else None
