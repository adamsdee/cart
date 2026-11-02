from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import DeliveryAreaCoverage
from app.repositories.delivery_rules import (
    create_delivery_area_coverage,
    list_delivery_area_aliases,
    list_delivery_area_coverage_rows,
    list_delivery_areas,
    list_reference_lgas,
    list_reference_states,
)
from app.services.delivery_quote_parity import QuoteRequest, resolve_normalized_delivery_quote
from app.services.storefront_config_cache import invalidate_storefront_config_cache
from app.services.token_auth import AuthContext

FCT_STOREFRONT_DISTRICTS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("fc_apo", "Apo", ()),
    ("fc_asokoro", "Asokoro", ()),
    ("fc_dawaki", "Dawaki", ()),
    ("fc_dei_dei", "Dei-Dei", ()),
    ("fc_durumi", "Durumi", ()),
    ("fc_galadimawa", "Galadimawa", ()),
    ("fc_garki", "Garki", ()),
    ("fc_gudu", "Gudu", ()),
    ("fc_guzape", "Guzape", ()),
    ("fc_gwarinpa", "Gwarinpa", ("Gwarimpa",)),
    ("fc_jabi", "Jabi", ()),
    ("fc_jahi", "Jahi", ()),
    ("fc_jikwoyi", "Jikwoyi", ()),
    ("fc_kado", "Kado", ()),
    ("fc_karu", "Karu", ()),
    ("fc_karsana", "Karsana", ()),
    ("fc_katampe", "Katampe", ()),
    ("fc_kubwa", "Kubwa", ()),
    ("fc_life_camp", "Life Camp", ()),
    ("fc_lokogoma", "Lokogoma", ()),
    ("fc_lugbe", "Lugbe", ()),
    ("fc_maitama", "Maitama", ()),
    ("fc_mpape", "Mpape", ()),
    ("fc_nyanya", "Nyanya", ()),
    ("fc_utako", "Utako", ()),
    ("fc_wuse", "Wuse", ()),
    ("fc_wuye", "Wuye", ()),
)


@dataclass(frozen=True)
class StorefrontAreaRow:
    option_code: str
    area_code: str
    city_name: str
    state_code: str
    state_name: str | None
    alias_texts: tuple[str, ...]
    visible: bool
    serviceable: bool
    resolution_posture: str
    source: str
    reference_lga_code: str | None


def list_storefront_area_rows(
    db: Session,
    *,
    store_code: str,
    state_code: str | None = None,
) -> list[StorefrontAreaRow]:
    areas = [area for area in list_delivery_areas(db) if area.store_code == store_code and area.is_active]
    aliases = [alias for alias in list_delivery_area_aliases(db) if alias.store_code == store_code and alias.is_active]
    coverage_rows = [row for row in list_delivery_area_coverage_rows(db) if row.store_code == store_code]
    reference_states = {row.state_code: row for row in list_reference_states(db)}
    reference_lgas = {row.lga_code: row for row in list_reference_lgas(db)}

    aliases_by_area: dict[str, list[str]] = {}
    for alias in aliases:
        aliases_by_area.setdefault(alias.delivery_area_code, []).append(alias.alias_text)

    coverage_by_area: dict[str, list[DeliveryAreaCoverage]] = {}
    for row in coverage_rows:
        coverage_by_area.setdefault(row.delivery_area_code, []).append(row)

    results: list[StorefrontAreaRow] = []
    for area in areas:
        if state_code and area.state_code != state_code:
            continue
        rows = coverage_by_area.get(area.delivery_area_code, [])
        alias_texts = tuple(sorted({text for text in aliases_by_area.get(area.delivery_area_code, []) if text}))
        detailed_rows = [row for row in rows if row.reference_lga_code]
        if detailed_rows:
            for row in detailed_rows:
                lga = reference_lgas.get(row.reference_lga_code or "")
                if lga is None:
                    continue
                state = reference_states.get(lga.state_code)
                results.append(
                    StorefrontAreaRow(
                        option_code=lga.lga_code,
                        area_code=area.delivery_area_code,
                        city_name=lga.lga_name,
                        state_code=lga.state_code,
                        state_name=state.state_name if state else None,
                        alias_texts=alias_texts,
                        visible=row.visible,
                        serviceable=row.serviceable,
                        resolution_posture=_coverage_resolution_posture(
                            db,
                            store_code=row.store_code,
                            delivery_area_code=area.delivery_area_code if row.serviceable else None,
                            state_code=lga.state_code,
                            serviceable=row.serviceable,
                        ),
                        source="coverage_mapping",
                        reference_lga_code=lga.lga_code,
                    )
                )
            if area.state_code == "FC" and area.delivery_area_code == "fc_standard_delivery":
                state = reference_states.get("FC")
                for option_code, city_name, district_aliases in FCT_STOREFRONT_DISTRICTS:
                    results.append(
                        StorefrontAreaRow(
                            option_code=option_code,
                            area_code=area.delivery_area_code,
                            city_name=city_name,
                            state_code="FC",
                            state_name=state.state_name if state else None,
                            alias_texts=tuple(sorted({*alias_texts, *district_aliases})),
                            visible=True,
                            serviceable=True,
                            resolution_posture=_coverage_resolution_posture(
                                db,
                                store_code=area.store_code,
                                delivery_area_code=area.delivery_area_code,
                                state_code="FC",
                                serviceable=True,
                            ),
                            source="fct_district_alias",
                            reference_lga_code=None,
                        )
                    )
            continue

        default_row = next((row for row in rows if row.reference_lga_code is None), None)
        visible = default_row.visible if default_row else True
        serviceable = default_row.serviceable if default_row else True
        results.append(
            StorefrontAreaRow(
                option_code=area.delivery_area_code,
                area_code=area.delivery_area_code,
                city_name=area.city_label,
                state_code=area.state_code,
                state_name=reference_states.get(area.state_code).state_name if area.state_code in reference_states else None,
                alias_texts=alias_texts,
                visible=visible,
                serviceable=serviceable,
                resolution_posture=_coverage_resolution_posture(
                    db,
                    store_code=area.store_code,
                    delivery_area_code=area.delivery_area_code if serviceable else None,
                    state_code=area.state_code,
                    serviceable=serviceable,
                ),
                source="delivery_area_default",
                reference_lga_code=None,
            )
        )

    results.sort(key=lambda row: (row.state_code, row.city_name.lower(), row.area_code))
    return results


def list_coverage_directory(db: Session, *, include_resolution_posture: bool = True) -> dict:
    areas = list_delivery_areas(db)
    coverage_rows = list_delivery_area_coverage_rows(db)
    reference_lgas = {row.lga_code: row for row in list_reference_lgas(db)}
    reference_states = {row.state_code: row for row in list_reference_states(db)}

    area_index = {(area.store_code, area.delivery_area_code): area for area in areas if area.is_active}
    items: list[dict] = []
    covered_area_keys: set[tuple[str, str]] = set()
    mapped_lga_keys: set[tuple[str, str]] = set()
    store_codes = sorted({area.store_code for area in areas if area.is_active})

    for row in coverage_rows:
        area = area_index.get((row.store_code, row.delivery_area_code))
        if area is None:
            continue
        covered_area_keys.add((row.store_code, row.delivery_area_code))
        lga = reference_lgas.get(row.reference_lga_code or "")
        state_code = lga.state_code if lga else area.state_code
        state = reference_states.get(state_code)
        if row.reference_lga_code:
            mapped_lga_keys.add((row.store_code, row.reference_lga_code))
        posture = _coverage_resolution_posture(
            db,
            store_code=row.store_code,
            delivery_area_code=area.delivery_area_code if row.serviceable else None,
            state_code=state_code,
            serviceable=row.serviceable,
        ) if include_resolution_posture else None
        items.append(
            {
                "id": str(row.id),
                "store_code": row.store_code,
                "delivery_area_code": row.delivery_area_code,
                "delivery_area_label": area.city_label,
                "state_code": state_code,
                "state_name": state.state_name if state else None,
                "geopolitical_zone_code": state.geopolitical_zone_code if state else None,
                "reference_lga_code": row.reference_lga_code,
                "reference_lga_name": lga.lga_name if lga else None,
                "visible": row.visible,
                "serviceable": row.serviceable,
                "source_note": row.source_note,
                "mapping_scope": "reference_lga" if row.reference_lga_code else "delivery_area_default",
                "resolution_posture": posture,
            }
        )

    for area in areas:
        if not area.is_active or (area.store_code, area.delivery_area_code) in covered_area_keys:
            continue
        state = reference_states.get(area.state_code)
        posture = _coverage_resolution_posture(
            db,
            store_code=area.store_code,
            delivery_area_code=area.delivery_area_code,
            state_code=area.state_code,
            serviceable=True,
        ) if include_resolution_posture else None
        items.append(
            {
                "id": f"default:{area.store_code}:{area.delivery_area_code}",
                "store_code": area.store_code,
                "delivery_area_code": area.delivery_area_code,
                "delivery_area_label": area.city_label,
                "state_code": area.state_code,
                "state_name": state.state_name if state else None,
                "geopolitical_zone_code": state.geopolitical_zone_code if state else None,
                "reference_lga_code": None,
                "reference_lga_name": None,
                "visible": True,
                "serviceable": True,
                "source_note": None,
                "mapping_scope": "delivery_area_default",
                "resolution_posture": posture,
            }
        )

    for store_code in store_codes:
        for lga in reference_lgas.values():
            if (store_code, lga.lga_code) in mapped_lga_keys:
                continue
            state = reference_states.get(lga.state_code)
            posture = _coverage_resolution_posture(
                db,
                store_code=store_code,
                delivery_area_code=None,
                state_code=lga.state_code,
                serviceable=False,
            ) if include_resolution_posture else None
            items.append(
                {
                    "id": f"unmapped:{store_code}:{lga.lga_code}",
                    "store_code": store_code,
                    "delivery_area_code": None,
                    "delivery_area_label": None,
                    "state_code": lga.state_code,
                    "state_name": state.state_name if state else None,
                    "geopolitical_zone_code": state.geopolitical_zone_code if state else None,
                    "reference_lga_code": lga.lga_code,
                    "reference_lga_name": lga.lga_name,
                    "visible": False,
                    "serviceable": False,
                    "source_note": None,
                    "mapping_scope": "reference_lga_unmapped",
                    "resolution_posture": posture,
                }
            )

    items.sort(
        key=lambda item: (
            item["store_code"] or "",
            item["state_code"] or "",
            item["delivery_area_label"] or "",
            item["reference_lga_name"] or "",
        )
    )
    return {
        "items": items,
        "summary": {
            "delivery_area_count": len([area for area in areas if area.is_active]),
            "coverage_row_count": len(coverage_rows),
            "reference_lga_count": len(reference_lgas),
            "reference_state_count": len(reference_states),
        },
    }


def get_coverage_meta(db: Session) -> dict:
    return {
        "store_options": sorted({area.store_code for area in list_delivery_areas(db)}),
        "delivery_area_options": [
            {
                "store_code": area.store_code,
                "delivery_area_code": area.delivery_area_code,
                "delivery_area_label": area.city_label,
                "state_code": area.state_code,
            }
            for area in list_delivery_areas(db)
            if area.is_active
        ],
        "state_options": [
            {
                "state_code": state.state_code,
                "state_name": state.state_name,
                "geopolitical_zone_code": state.geopolitical_zone_code,
            }
            for state in list_reference_states(db)
        ],
        "has_reference_geography": bool(list_reference_lgas(db)),
    }


def update_coverage_row(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    store_code = str(payload.get("store_code", "")).strip()
    delivery_area_code = str(payload.get("delivery_area_code", "")).strip() or None
    reference_lga_code = str(payload.get("reference_lga_code", "")).strip() or None
    if not store_code:
        raise ValueError("store_code is required")
    if reference_lga_code and not delivery_area_code:
        raise ValueError("delivery_area_code is required when mapping a reference_lga_code")
    if not reference_lga_code and not delivery_area_code:
        raise ValueError("delivery_area_code is required")

    existing = None
    if reference_lga_code is not None:
        existing = db.scalar(
            select(DeliveryAreaCoverage)
            .where(DeliveryAreaCoverage.store_code == store_code)
            .where(DeliveryAreaCoverage.reference_lga_code == reference_lga_code)
            .limit(1)
        )
    if existing is None:
        existing = db.scalar(
            select(DeliveryAreaCoverage)
            .where(DeliveryAreaCoverage.store_code == store_code)
            .where(DeliveryAreaCoverage.delivery_area_code == delivery_area_code)
            .where(
                DeliveryAreaCoverage.reference_lga_code == reference_lga_code
                if reference_lga_code is not None
                else DeliveryAreaCoverage.reference_lga_code.is_(None)
            )
            .limit(1)
        )
    row = existing or create_delivery_area_coverage(
        db,
        DeliveryAreaCoverage(
            store_code=store_code,
            delivery_area_code=delivery_area_code or "",
            reference_lga_code=reference_lga_code,
            source_note=f"updated by {auth.email}",
        ),
    )
    row.delivery_area_code = delivery_area_code or row.delivery_area_code
    row.visible = bool(payload.get("visible", row.visible))
    row.serviceable = bool(payload.get("serviceable", row.serviceable))
    row.source_note = str(payload.get("source_note", row.source_note or "")).strip() or row.source_note
    db.commit()
    invalidate_storefront_config_cache(store_code=store_code, channel_code=None)
    directory = list_coverage_directory(db)
    return next(item for item in directory["items"] if item["id"] == str(row.id))


def _coverage_resolution_posture(
    db: Session,
    *,
    store_code: str,
    delivery_area_code: str | None,
    state_code: str | None,
    serviceable: bool,
) -> str:
    if not serviceable:
        return "unserviceable"
    for service_level_code in ("standard", "same_day", "extended"):
        outcome = resolve_normalized_delivery_quote(
            db,
            QuoteRequest(
                store_code=store_code,
                delivery_area_code=delivery_area_code,
                state_code=state_code,
                fulfillment_method_code="delivery",
                service_level_code=service_level_code,
                requested_at=datetime.fromisoformat("2026-07-27T10:00:00+01:00"),
            ),
        )
        if outcome.status != "priced":
            continue
        return outcome.matched_source or "unknown"
    return "unavailable"
