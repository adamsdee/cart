"""update TRR Lagos same-day delivery area coverage

Revision ID: 20260928_0026
Revises: 20260905_0025
Create Date: 2026-09-28 16:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "20260928_0026"
down_revision: str | Sequence[str] | None = "20260905_0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STORE_CODE = "trr"
FULFILLMENT_METHOD_CODE = "delivery"
SOURCE_NOTE = "TRR Lagos same-day coverage update 2026-09-28"

DUAL_OPTION_AREAS: tuple[tuple[str, str, Decimal, Decimal], ...] = (
    ("agege", "agege", Decimal("5000.00"), Decimal("4500.00")),
    ("amuwo_odofin", "amuwo odofin", Decimal("4500.00"), Decimal("4000.00")),
    ("ejigbo", "ejigbo", Decimal("4500.00"), Decimal("4000.00")),
    ("festac_town", "festac town", Decimal("4500.00"), Decimal("4000.00")),
    ("magodo", "magodo", Decimal("4500.00"), Decimal("4000.00")),
    ("mile_2", "mile 2", Decimal("4500.00"), Decimal("4000.00")),
    ("ogba", "ogba", Decimal("4500.00"), Decimal("4000.00")),
    ("okota", "okota", Decimal("4500.00"), Decimal("4000.00")),
)
EXTREME_ONLY_AREAS: tuple[tuple[str, str, Decimal], ...] = (
    ("omole", "omole", Decimal("4500.00")),
)
ALIASES: dict[str, tuple[str, ...]] = {
    "agungi": ("Ologolo", "Ologolo Lekki"),
    "anthony_village": ("Anthony",),
    "festac_town": ("Festac",),
    "ikeja": ("Ikeja GRA", "Opebi", "Allen", "Alausa"),
    "lagos_island": ("Marina", "Idumota"),
    "okota": ("Ago Palace", "Ago Palace Way"),
    "osapa_london": ("Jakande", "Jakande Lekki"),
    "surulere": ("Ojuelegba",),
}


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_required_tables(bind):
        return

    tables = _reflect_tables(bind)
    now = datetime.now(UTC)

    for area_code, label, same_day_amount, standard_amount in DUAL_OPTION_AREAS:
        _ensure_area(bind, tables["delivery_area"], area_code, label, "dual_option", now)
        _retire_other_price_rules(bind, tables["delivery_price_rule"], area_code, {"same_day", "standard"}, now)
        _retire_other_eligibility_rules(
            bind,
            tables["delivery_route_eligibility"],
            area_code,
            {"same_day", "standard"},
            now,
        )
        _ensure_price_rule(bind, tables["delivery_price_rule"], area_code, "same_day", same_day_amount, now)
        _ensure_price_rule(bind, tables["delivery_price_rule"], area_code, "standard", standard_amount, now)
        _ensure_eligibility(bind, tables["delivery_route_eligibility"], area_code, "same_day", now)
        _ensure_eligibility(bind, tables["delivery_route_eligibility"], area_code, "standard", now)

    for area_code, label, amount in EXTREME_ONLY_AREAS:
        _ensure_area(bind, tables["delivery_area"], area_code, label, "extreme_only", now)
        _retire_other_price_rules(bind, tables["delivery_price_rule"], area_code, {"extreme"}, now)
        _retire_other_eligibility_rules(bind, tables["delivery_route_eligibility"], area_code, {"extreme"}, now)
        _ensure_price_rule(bind, tables["delivery_price_rule"], area_code, "extreme", amount, now)
        _ensure_eligibility(bind, tables["delivery_route_eligibility"], area_code, "extreme", now)

    for area_code, alias_texts in ALIASES.items():
        for alias_text in alias_texts:
            _ensure_alias(bind, tables["delivery_area_alias"], area_code, alias_text, now)


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_required_tables(bind):
        return

    tables = _reflect_tables(bind)
    now = datetime.now(UTC)

    for area_code, label, same_day_amount, _standard_amount in DUAL_OPTION_AREAS:
        original_amount = Decimal("5000.00") if area_code == "agege" else Decimal("4500.00")
        _ensure_area(bind, tables["delivery_area"], area_code, label, "extreme_only", now)
        _retire_other_price_rules(bind, tables["delivery_price_rule"], area_code, {"extreme"}, now)
        _retire_other_eligibility_rules(bind, tables["delivery_route_eligibility"], area_code, {"extreme"}, now)
        _ensure_price_rule(bind, tables["delivery_price_rule"], area_code, "extreme", original_amount, now)
        _ensure_eligibility(bind, tables["delivery_route_eligibility"], area_code, "extreme", now)

    for area_code, _label, _amount in EXTREME_ONLY_AREAS:
        bind.execute(
            tables["delivery_area"]
            .update()
            .where(tables["delivery_area"].c.store_code == STORE_CODE)
            .where(tables["delivery_area"].c.delivery_area_code == area_code)
            .values(is_active=False, updated_at=now)
        )
        _retire_other_price_rules(bind, tables["delivery_price_rule"], area_code, set(), now)
        _retire_other_eligibility_rules(bind, tables["delivery_route_eligibility"], area_code, set(), now)

    for area_code, alias_texts in ALIASES.items():
        for alias_text in alias_texts:
            bind.execute(
                tables["delivery_area_alias"]
                .update()
                .where(tables["delivery_area_alias"].c.store_code == STORE_CODE)
                .where(tables["delivery_area_alias"].c.delivery_area_code == area_code)
                .where(tables["delivery_area_alias"].c.alias_text == alias_text)
                .values(is_active=False, updated_at=now)
            )


def _has_required_tables(bind) -> bool:
    table_names = set(inspect(bind).get_table_names())
    return {
        "delivery_area",
        "delivery_area_alias",
        "delivery_price_rule",
        "delivery_route_eligibility",
    }.issubset(table_names)


def _reflect_tables(bind) -> dict[str, sa.Table]:
    metadata = sa.MetaData()
    return {
        table_name: sa.Table(table_name, metadata, autoload_with=bind)
        for table_name in (
            "delivery_area",
            "delivery_area_alias",
            "delivery_price_rule",
            "delivery_route_eligibility",
        )
    }


def _ensure_area(bind, table: sa.Table, area_code: str, label: str, zone_group_code: str, now: datetime) -> None:
    existing_id = bind.execute(
        sa.select(table.c.id)
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.delivery_area_code == area_code)
        .limit(1)
    ).scalar_one_or_none()
    values = {
        "state_code": "LA",
        "city_label": label,
        "zone_group_code": zone_group_code,
        "is_active": True,
        "updated_at": now,
    }
    if existing_id is not None:
        bind.execute(table.update().where(table.c.id == existing_id).values(**values))
        return
    bind.execute(
        table.insert().values(
            id=str(uuid4()),
            store_code=STORE_CODE,
            delivery_area_code=area_code,
            created_at=now,
            **values,
        )
    )


def _retire_other_price_rules(bind, table: sa.Table, area_code: str, service_levels: set[str], now: datetime) -> None:
    statement = (
        table.update()
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.delivery_area_code == area_code)
        .where(table.c.fulfillment_method_code == FULFILLMENT_METHOD_CODE)
        .where(table.c.is_active.is_(True))
    )
    if service_levels:
        statement = statement.where(table.c.service_level_code.not_in(service_levels))
    bind.execute(statement.values(is_active=False, retired_at=now, retired_by="system_seed", updated_at=now))


def _retire_other_eligibility_rules(
    bind,
    table: sa.Table,
    area_code: str,
    service_levels: set[str],
    now: datetime,
) -> None:
    statement = (
        table.update()
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.delivery_area_code == area_code)
        .where(table.c.fulfillment_method_code == FULFILLMENT_METHOD_CODE)
        .where(table.c.is_active.is_(True))
    )
    if service_levels:
        statement = statement.where(table.c.service_level_code.not_in(service_levels))
    bind.execute(statement.values(is_active=False, retired_at=now, retired_by="system_seed", updated_at=now))


def _ensure_price_rule(
    bind,
    table: sa.Table,
    area_code: str,
    service_level_code: str,
    amount: Decimal,
    now: datetime,
) -> None:
    existing_id = bind.execute(
        sa.select(table.c.id)
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.delivery_area_code == area_code)
        .where(table.c.fulfillment_method_code == FULFILLMENT_METHOD_CODE)
        .where(table.c.service_level_code == service_level_code)
        .where(table.c.is_active.is_(True))
        .limit(1)
    ).scalar_one_or_none()
    values = {
        "customer_charge_amount": amount,
        "currency_code": "NGN",
        "priority": 100,
        "source_note": SOURCE_NOTE,
        "updated_at": now,
    }
    if existing_id is not None:
        bind.execute(table.update().where(table.c.id == existing_id).values(**values))
        return
    bind.execute(
        table.insert().values(
            id=str(uuid4()),
            store_code=STORE_CODE,
            delivery_area_code=area_code,
            fulfillment_method_code=FULFILLMENT_METHOD_CODE,
            service_level_code=service_level_code,
            is_active=True,
            created_at=now,
            **values,
        )
    )


def _ensure_eligibility(bind, table: sa.Table, area_code: str, service_level_code: str, now: datetime) -> None:
    existing_id = bind.execute(
        sa.select(table.c.id)
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.delivery_area_code == area_code)
        .where(table.c.fulfillment_method_code == FULFILLMENT_METHOD_CODE)
        .where(table.c.service_level_code == service_level_code)
        .where(table.c.is_active.is_(True))
        .limit(1)
    ).scalar_one_or_none()
    values = {
        "is_allowed": True,
        "source_note": SOURCE_NOTE,
        "updated_at": now,
    }
    if existing_id is not None:
        bind.execute(table.update().where(table.c.id == existing_id).values(**values))
        return
    bind.execute(
        table.insert().values(
            id=str(uuid4()),
            store_code=STORE_CODE,
            delivery_area_code=area_code,
            fulfillment_method_code=FULFILLMENT_METHOD_CODE,
            service_level_code=service_level_code,
            is_active=True,
            created_at=now,
            **values,
        )
    )


def _ensure_alias(bind, table: sa.Table, area_code: str, alias_text: str, now: datetime) -> None:
    existing_id = bind.execute(
        sa.select(table.c.id)
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.delivery_area_code == area_code)
        .where(table.c.alias_text == alias_text)
        .limit(1)
    ).scalar_one_or_none()
    values = {
        "alias_type": "customer_area_text",
        "is_active": True,
        "updated_at": now,
    }
    if existing_id is not None:
        bind.execute(table.update().where(table.c.id == existing_id).values(**values))
        return
    bind.execute(
        table.insert().values(
            id=str(uuid4()),
            store_code=STORE_CODE,
            delivery_area_code=area_code,
            alias_text=alias_text,
            created_at=now,
            **values,
        )
    )
