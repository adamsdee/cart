from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import ReferenceLga, ReferenceState
from app.repositories.delivery_rules import (
    create_reference_lga,
    create_reference_state,
    list_reference_lgas,
    list_reference_states,
)

NIGERIA_REFERENCE_STATES: tuple[dict[str, str], ...] = (
    {"state_code": "AB", "state_name": "Abia", "geopolitical_zone_code": "south_east"},
    {"state_code": "AD", "state_name": "Adamawa", "geopolitical_zone_code": "north_east"},
    {"state_code": "AK", "state_name": "Akwa Ibom", "geopolitical_zone_code": "south_south"},
    {"state_code": "AN", "state_name": "Anambra", "geopolitical_zone_code": "south_east"},
    {"state_code": "BA", "state_name": "Bauchi", "geopolitical_zone_code": "north_east"},
    {"state_code": "BY", "state_name": "Bayelsa", "geopolitical_zone_code": "south_south"},
    {"state_code": "BE", "state_name": "Benue", "geopolitical_zone_code": "north_central"},
    {"state_code": "BO", "state_name": "Borno", "geopolitical_zone_code": "north_east"},
    {"state_code": "CR", "state_name": "Cross River", "geopolitical_zone_code": "south_south"},
    {"state_code": "DE", "state_name": "Delta", "geopolitical_zone_code": "south_south"},
    {"state_code": "EB", "state_name": "Ebonyi", "geopolitical_zone_code": "south_east"},
    {"state_code": "ED", "state_name": "Edo", "geopolitical_zone_code": "south_south"},
    {"state_code": "EK", "state_name": "Ekiti", "geopolitical_zone_code": "south_west"},
    {"state_code": "EN", "state_name": "Enugu", "geopolitical_zone_code": "south_east"},
    {"state_code": "FC", "state_name": "FCT", "geopolitical_zone_code": "north_central"},
    {"state_code": "GO", "state_name": "Gombe", "geopolitical_zone_code": "north_east"},
    {"state_code": "IM", "state_name": "Imo", "geopolitical_zone_code": "south_east"},
    {"state_code": "JI", "state_name": "Jigawa", "geopolitical_zone_code": "north_west"},
    {"state_code": "KD", "state_name": "Kaduna", "geopolitical_zone_code": "north_west"},
    {"state_code": "KN", "state_name": "Kano", "geopolitical_zone_code": "north_west"},
    {"state_code": "KT", "state_name": "Katsina", "geopolitical_zone_code": "north_west"},
    {"state_code": "KE", "state_name": "Kebbi", "geopolitical_zone_code": "north_west"},
    {"state_code": "KO", "state_name": "Kogi", "geopolitical_zone_code": "north_central"},
    {"state_code": "KW", "state_name": "Kwara", "geopolitical_zone_code": "north_central"},
    {"state_code": "LA", "state_name": "Lagos", "geopolitical_zone_code": "south_west"},
    {"state_code": "NA", "state_name": "Nasarawa", "geopolitical_zone_code": "north_central"},
    {"state_code": "NI", "state_name": "Niger", "geopolitical_zone_code": "north_central"},
    {"state_code": "OG", "state_name": "Ogun", "geopolitical_zone_code": "south_west"},
    {"state_code": "ON", "state_name": "Ondo", "geopolitical_zone_code": "south_west"},
    {"state_code": "OS", "state_name": "Osun", "geopolitical_zone_code": "south_west"},
    {"state_code": "OY", "state_name": "Oyo", "geopolitical_zone_code": "south_west"},
    {"state_code": "PL", "state_name": "Plateau", "geopolitical_zone_code": "north_central"},
    {"state_code": "RI", "state_name": "Rivers", "geopolitical_zone_code": "south_south"},
    {"state_code": "SO", "state_name": "Sokoto", "geopolitical_zone_code": "north_west"},
    {"state_code": "TA", "state_name": "Taraba", "geopolitical_zone_code": "north_east"},
    {"state_code": "YO", "state_name": "Yobe", "geopolitical_zone_code": "north_east"},
    {"state_code": "ZA", "state_name": "Zamfara", "geopolitical_zone_code": "north_west"},
)


def ensure_seeded_reference_states(db: Session) -> int:
    existing_codes = {row.state_code for row in list_reference_states(db, include_inactive=True)}
    created = 0
    for spec in NIGERIA_REFERENCE_STATES:
        if spec["state_code"] in existing_codes:
            continue
        create_reference_state(
            db,
            ReferenceState(
                country_code="NG",
                state_code=spec["state_code"],
                state_name=spec["state_name"],
                geopolitical_zone_code=spec["geopolitical_zone_code"],
                is_active=True,
            ),
        )
        created += 1
    if created:
        db.commit()
    return created


def import_reference_geography(
    db: Session,
    *,
    states: Iterable[dict] | None = None,
    lgas: Iterable[dict] | None = None,
) -> dict:
    existing_states = {row.state_code: row for row in list_reference_states(db, include_inactive=True)}
    existing_lgas = {(row.state_code, row.lga_code): row for row in list_reference_lgas(db, include_inactive=True)}
    created_states = 0
    updated_states = 0
    created_lgas = 0
    updated_lgas = 0

    for raw in states or []:
        state_code = str(raw.get("state_code", "")).strip().upper()
        state_name = str(raw.get("state_name", "")).strip()
        zone_code = str(raw.get("geopolitical_zone_code", "")).strip() or None
        if not state_code or not state_name:
            continue
        current = existing_states.get(state_code)
        if current is None:
            create_reference_state(
                db,
                ReferenceState(
                    country_code="NG",
                    state_code=state_code,
                    state_name=state_name,
                    geopolitical_zone_code=zone_code,
                    is_active=True,
                ),
            )
            created_states += 1
            continue
        if current.state_name != state_name or current.geopolitical_zone_code != zone_code or not current.is_active:
            current.state_name = state_name
            current.geopolitical_zone_code = zone_code
            current.is_active = True
            updated_states += 1

    for raw in lgas or []:
        state_code = str(raw.get("state_code", "")).strip().upper()
        lga_code = str(raw.get("lga_code", "")).strip()
        lga_name = str(raw.get("lga_name", "")).strip()
        if not state_code or not lga_code or not lga_name:
            continue
        current = existing_lgas.get((state_code, lga_code))
        if current is None:
            create_reference_lga(
                db,
                ReferenceLga(
                    country_code="NG",
                    state_code=state_code,
                    lga_code=lga_code,
                    lga_name=lga_name,
                    is_active=True,
                ),
            )
            created_lgas += 1
            continue
        if current.lga_name != lga_name or not current.is_active:
            current.lga_name = lga_name
            current.is_active = True
            updated_lgas += 1

    db.commit()
    return {
        "created_states": created_states,
        "updated_states": updated_states,
        "created_lgas": created_lgas,
        "updated_lgas": updated_lgas,
        "state_count": len(list_reference_states(db)),
        "lga_count": len(list_reference_lgas(db)),
    }


def resolve_zone_for_state(db: Session, state_code: str | None) -> str | None:
    normalized = str(state_code or "").strip().upper()
    if not normalized:
        return None
    row = db.scalar(select(ReferenceState).where(ReferenceState.state_code == normalized).limit(1))
    return row.geopolitical_zone_code if row and row.is_active else None
