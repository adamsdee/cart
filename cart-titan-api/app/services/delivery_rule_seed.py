from __future__ import annotations

from dataclasses import replace
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import (
    DeliveryArea,
    DeliveryAreaAlias,
    DeliveryPriceRule,
    DeliveryRouteEligibility,
)
from app.repositories.delivery_rules import (
    create_delivery_area,
    create_delivery_area_alias,
    create_delivery_price_rule,
    create_delivery_route_eligibility,
    retire_delivery_price_rule_with_successor,
)
from app.services.storefront_scope import STORE_VALUES

SPREADSHEET_NS = {"ss": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL_NS = {"rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
DOC_REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

TRR_DELIVERY_AREA_ALIASES: dict[str, tuple[str, ...]] = {
    "agungi": ("Ologolo", "Ologolo Lekki"),
    "anthony_village": ("Anthony",),
    "festac_town": ("Festac",),
    "ikeja": ("Ikeja GRA", "Opebi", "Allen", "Alausa"),
    "lagos_island": ("Marina", "Idumota"),
    "okota": ("Ago Palace", "Ago Palace Way"),
    "osapa_london": ("Jakande", "Jakande Lekki"),
    "surulere": ("Ojuelegba",),
}


@dataclass(frozen=True)
class DeliveryRuleWorkbookRow:
    store_code: str
    delivery_area_code: str
    delivery_area_label: str
    area_group: str | None
    fulfillment_method_code: str
    service_level_code: str | None
    customer_charge_amount: Decimal
    currency_code: str
    priority: int
    effective_from: datetime | None
    effective_to: datetime | None
    source_note: str | None
    price_adjustment: Decimal | None
    new_price_update: Decimal | None


def import_delivery_rules_workbook(
    db: Session,
    *,
    workbook_path: str | Path,
    imported_by: str,
    store_code_override: str | None = None,
) -> dict[str, int]:
    rows = _read_delivery_rule_workbook(Path(workbook_path))
    if store_code_override is not None:
        normalized_store_code = str(store_code_override).strip()
        if normalized_store_code not in STORE_VALUES:
            raise ValueError(f"Unsupported store_code override: {store_code_override}")
        rows = [replace(row, store_code=normalized_store_code) for row in rows]
    summary = {
        "areas_created": 0,
        "eligibility_rules_created": 0,
        "price_rule_versions_created": 0,
        "price_rules_retired": 0,
    }
    for row in rows:
        if _ensure_delivery_area(db, row):
            summary["areas_created"] += 1
        if _ensure_eligibility_rule(db, row):
            summary["eligibility_rules_created"] += 1
        created_versions, retired_count = _ensure_price_rule_versions(db, row, imported_by=imported_by)
        summary["price_rule_versions_created"] += created_versions
        summary["price_rules_retired"] += retired_count
    _ensure_delivery_area_aliases(db, rows)
    return summary


def _ensure_delivery_area(db: Session, row: DeliveryRuleWorkbookRow) -> bool:
    existing = db.scalar(
        select(DeliveryArea)
        .where(DeliveryArea.store_code == row.store_code)
        .where(DeliveryArea.delivery_area_code == row.delivery_area_code)
        .limit(1)
    )
    if existing is not None:
        return False
    create_delivery_area(
        db,
        DeliveryArea(
            store_code=row.store_code,
            delivery_area_code=row.delivery_area_code,
            state_code="LA",
            city_label=row.delivery_area_label,
            zone_group_code=row.area_group,
            is_active=True,
        ),
    )
    return True


def _ensure_delivery_area_aliases(db: Session, rows: list[DeliveryRuleWorkbookRow]) -> None:
    area_keys = {(row.store_code, row.delivery_area_code) for row in rows}
    existing_aliases = list(db.scalars(select(DeliveryAreaAlias)))
    existing = {
        (alias.store_code, alias.delivery_area_code, _normalize_alias(alias.alias_text)): alias
        for alias in existing_aliases
    }
    for store_code, delivery_area_code in area_keys:
        for alias_text in TRR_DELIVERY_AREA_ALIASES.get(delivery_area_code, ()):
            alias_key = (store_code, delivery_area_code, _normalize_alias(alias_text))
            existing_alias = existing.get(alias_key)
            if existing_alias is not None:
                existing_alias.is_active = True
                continue
            created_alias = create_delivery_area_alias(
                db,
                DeliveryAreaAlias(
                    store_code=store_code,
                    delivery_area_code=delivery_area_code,
                    alias_text=alias_text,
                    alias_type="customer_area_text",
                    is_active=True,
                ),
            )
            existing[alias_key] = created_alias


def _ensure_eligibility_rule(db: Session, row: DeliveryRuleWorkbookRow) -> bool:
    existing = db.scalar(
        select(DeliveryRouteEligibility)
        .where(DeliveryRouteEligibility.store_code == row.store_code)
        .where(DeliveryRouteEligibility.delivery_area_code == row.delivery_area_code)
        .where(DeliveryRouteEligibility.fulfillment_method_code == row.fulfillment_method_code)
        .where(DeliveryRouteEligibility.service_level_code == row.service_level_code)
        .where(DeliveryRouteEligibility.is_active.is_(True))
        .limit(1)
    )
    if existing is not None:
        return False
    create_delivery_route_eligibility(
        db,
        DeliveryRouteEligibility(
            store_code=row.store_code,
            delivery_area_code=row.delivery_area_code,
            fulfillment_method_code=row.fulfillment_method_code,
            service_level_code=row.service_level_code,
            is_allowed=True,
            is_active=True,
            source_note=row.source_note,
        ),
    )
    return True


def _ensure_price_rule_versions(db: Session, row: DeliveryRuleWorkbookRow, *, imported_by: str) -> tuple[int, int]:
    active_rule = db.scalar(
        select(DeliveryPriceRule)
        .where(DeliveryPriceRule.store_code == row.store_code)
        .where(DeliveryPriceRule.delivery_area_code == row.delivery_area_code)
        .where(DeliveryPriceRule.fulfillment_method_code == row.fulfillment_method_code)
        .where(DeliveryPriceRule.service_level_code == row.service_level_code)
        .where(DeliveryPriceRule.priority == row.priority)
        .where(DeliveryPriceRule.is_active.is_(True))
        .limit(1)
    )
    current_amount = row.new_price_update or row.customer_charge_amount
    if active_rule is not None and active_rule.customer_charge_amount == current_amount:
        return (0, 0)

    if row.new_price_update is not None and row.new_price_update != row.customer_charge_amount:
        baseline_rule = create_delivery_price_rule(
            db,
            DeliveryPriceRule(
                store_code=row.store_code,
                delivery_area_code=row.delivery_area_code,
                fulfillment_method_code=row.fulfillment_method_code,
                service_level_code=row.service_level_code,
                customer_charge_amount=row.customer_charge_amount,
                currency_code=row.currency_code,
                priority=row.priority,
                effective_from=row.effective_from,
                effective_to=row.effective_to,
                source_note=row.source_note,
                is_active=True,
            ),
        )
        retire_delivery_price_rule_with_successor(
            db,
            original_rule_id=baseline_rule.id,
            retired_by=imported_by,
            successor=DeliveryPriceRule(
                store_code=row.store_code,
                delivery_area_code=row.delivery_area_code,
                fulfillment_method_code=row.fulfillment_method_code,
                service_level_code=row.service_level_code,
                customer_charge_amount=row.new_price_update,
                currency_code=row.currency_code,
                priority=row.priority,
                effective_from=row.effective_from,
                effective_to=row.effective_to,
                source_note=row.source_note,
                is_active=True,
            ),
        )
        return (2, 1)

    create_delivery_price_rule(
        db,
        DeliveryPriceRule(
            store_code=row.store_code,
            delivery_area_code=row.delivery_area_code,
            fulfillment_method_code=row.fulfillment_method_code,
            service_level_code=row.service_level_code,
            customer_charge_amount=current_amount,
            currency_code=row.currency_code,
            priority=row.priority,
            effective_from=row.effective_from,
            effective_to=row.effective_to,
            source_note=row.source_note,
            is_active=True,
        ),
    )
    return (1, 0)


def _read_delivery_rule_workbook(workbook_path: Path) -> list[DeliveryRuleWorkbookRow]:
    with ZipFile(workbook_path) as archive:
        shared_strings = _read_shared_strings(archive)
        worksheet_path = _find_first_worksheet_path(archive)
        worksheet_xml = ET.fromstring(archive.read(worksheet_path))
    raw_rows = _read_sheet_rows(worksheet_xml, shared_strings)
    if not raw_rows:
        return []
    header = [str(value or "").strip() for value in raw_rows[0]]
    records: list[DeliveryRuleWorkbookRow] = []
    for raw_row in raw_rows[1:]:
        if not any(value not in (None, "") for value in raw_row):
            continue
        values = dict(zip(header, raw_row, strict=False))
        records.append(
            DeliveryRuleWorkbookRow(
                store_code=_required_text(values, "store_code"),
                delivery_area_code=_required_text(values, "delivery_area_code"),
                delivery_area_label=_required_text(values, "delivery_area_label"),
                area_group=_optional_text(values.get("area_group")),
                fulfillment_method_code=_required_text(values, "fulfillment_method_code"),
                service_level_code=_optional_text(values.get("service_level_code")),
                customer_charge_amount=_required_decimal(values, "customer_charge_amount"),
                currency_code=_required_text(values, "currency_code"),
                priority=_required_int(values, "priority"),
                effective_from=None,
                effective_to=None,
                source_note=_optional_text(values.get("source_note")),
                price_adjustment=_optional_decimal(values.get("Price Adjustment")),
                new_price_update=_optional_decimal(values.get("New price update")),
            )
        )
    return records


def _read_shared_strings(archive: ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    shared_strings_xml = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    values: list[str] = []
    for string_item in shared_strings_xml.findall("ss:si", SPREADSHEET_NS):
        text = "".join(node.text or "" for node in string_item.findall(".//ss:t", SPREADSHEET_NS))
        values.append(text)
    return values


def _find_first_worksheet_path(archive: ZipFile) -> str:
    workbook_xml = ET.fromstring(archive.read("xl/workbook.xml"))
    first_sheet = workbook_xml.find("ss:sheets/ss:sheet", SPREADSHEET_NS)
    if first_sheet is None:
        raise ValueError("Workbook has no worksheets")
    relation_id = first_sheet.attrib.get(f"{DOC_REL_NS}id")
    if not relation_id:
        raise ValueError("Workbook sheet relationship is missing")
    rels_xml = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    for relationship in rels_xml.findall("rel:Relationship", REL_NS):
        if relationship.attrib.get("Id") == relation_id:
            target = relationship.attrib["Target"]
            return f"xl/{target}"
    raise ValueError("Workbook sheet target not found")


def _read_sheet_rows(worksheet_xml: ET.Element, shared_strings: list[str]) -> list[list[object | None]]:
    rows: list[list[object | None]] = []
    for row_node in worksheet_xml.findall("ss:sheetData/ss:row", SPREADSHEET_NS):
        current_row: list[object | None] = []
        next_column_index = 1
        for cell in row_node.findall("ss:c", SPREADSHEET_NS):
            ref = cell.attrib.get("r", "")
            column_index = _column_index_from_ref(ref)
            while next_column_index < column_index:
                current_row.append(None)
                next_column_index += 1
            current_row.append(_read_cell_value(cell, shared_strings))
            next_column_index += 1
        rows.append(current_row)
    return rows


def _read_cell_value(cell: ET.Element, shared_strings: list[str]) -> object | None:
    cell_type = cell.attrib.get("t")
    if cell_type == "s":
        value = cell.findtext("ss:v", default="", namespaces=SPREADSHEET_NS)
        return shared_strings[int(value)]
    if cell_type == "inlineStr":
        return cell.findtext("ss:is/ss:t", default="", namespaces=SPREADSHEET_NS)
    raw_value = cell.findtext("ss:v", default=None, namespaces=SPREADSHEET_NS)
    if raw_value is None or raw_value == "":
        return None
    if "." in raw_value:
        return Decimal(raw_value)
    return int(raw_value)


def _column_index_from_ref(cell_ref: str) -> int:
    letters = "".join(char for char in cell_ref if char.isalpha())
    if not letters:
        return 1
    index = 0
    for letter in letters:
        index = (index * 26) + (ord(letter.upper()) - 64)
    return index


def _required_text(values: dict[str, object | None], key: str) -> str:
    value = _optional_text(values.get(key))
    if not value:
        raise ValueError(f"{key} is required")
    return value


def _optional_text(value: object | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_alias(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def _required_decimal(values: dict[str, object | None], key: str) -> Decimal:
    value = _optional_decimal(values.get(key))
    if value is None:
        raise ValueError(f"{key} is required")
    return value


def _optional_decimal(value: object | None) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _required_int(values: dict[str, object | None], key: str) -> int:
    value = values.get(key)
    if value is None or value == "":
        raise ValueError(f"{key} is required")
    return int(value)
