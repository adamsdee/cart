from __future__ import annotations

import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from sqlalchemy.orm import Session

from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.repositories.delivery_rules import (
    list_delivery_area_aliases,
    list_delivery_area_coverage_rows,
    list_delivery_areas,
    list_delivery_price_rules,
    list_delivery_route_eligibility_rules,
)
from app.services.coverage_workspace import list_storefront_area_rows
from app.services.delivery_rule_seed import import_delivery_rules_workbook
from app.services.reference_geography import import_reference_geography
from app.services.standard_delivery_seed import ensure_standard_delivery_seed


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _write_workbook(path: Path, *, rows: list[list[object]]) -> None:
    header = [
        "store_code",
        "delivery_area_code",
        "delivery_area_label",
        "area_group",
        "fulfillment_method_code",
        "service_level_code",
        "customer_charge_amount",
        "currency_code",
        "priority",
        "effective_from",
        "effective_to",
        "source_note",
        "Price Adjustment",
        "New price update",
    ]
    all_rows = [header, *rows]

    def cell_ref(row_number: int, column_number: int) -> str:
        column = ""
        current = column_number
        while current:
            current, remainder = divmod(current - 1, 26)
            column = chr(65 + remainder) + column
        return f"{column}{row_number}"

    sheet_rows: list[str] = []
    for row_number, row in enumerate(all_rows, start=1):
        cells: list[str] = []
        for column_number, value in enumerate(row, start=1):
            ref = cell_ref(row_number, column_number)
            if value is None:
                cells.append(f'<c r="{ref}"/>')
            elif isinstance(value, (int, float)):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                text = (
                    str(value)
                    .replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                )
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
        sheet_rows.append(f'<row r="{row_number}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows)}</sheetData>'
        "</worksheet>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="delivery_rules" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )

    with ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types_xml)
        archive.writestr("_rels/.rels", rels_xml)
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        archive.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def test_import_delivery_rules_workbook_preserves_retired_baseline_and_active_successor(tmp_path: Path) -> None:
    workbook_path = tmp_path / "delivery_rules.xlsx"
    _write_workbook(
        workbook_path,
        rows=[
            [
                "trr",
                "agungi",
                "agungi",
                "dual_option",
                "delivery",
                "same_day",
                3000,
                "NGN",
                100,
                None,
                None,
                "TRR shipping options 2 snippet 2026-06-12",
                1000,
                4000,
            ]
        ],
    )

    with _build_session() as session:
        summary = import_delivery_rules_workbook(
            session,
            workbook_path=workbook_path,
            imported_by="system_seed",
        )
        session.commit()

        areas = list_delivery_areas(session)
        eligibility_rules = list_delivery_route_eligibility_rules(session)
        active_price_rules = list_delivery_price_rules(session)
        all_price_rules = list_delivery_price_rules(session, include_inactive=True)

        assert summary == {
            "areas_created": 1,
            "eligibility_rules_created": 1,
            "price_rule_versions_created": 2,
            "price_rules_retired": 1,
        }
        assert len(areas) == 1
        assert areas[0].delivery_area_code == "agungi"
        assert areas[0].state_code == "LA"
        assert areas[0].zone_group_code == "dual_option"
        assert len(eligibility_rules) == 1
        assert eligibility_rules[0].service_level_code == "same_day"
        assert len(active_price_rules) == 1
        assert active_price_rules[0].customer_charge_amount == Decimal("4000.00")
        assert len(all_price_rules) == 2
        retired_rule = next(rule for rule in all_price_rules if rule.is_active is False)
        successor_rule = next(rule for rule in all_price_rules if rule.is_active is True)
        assert retired_rule.customer_charge_amount == Decimal("3000.00")
        assert retired_rule.retired_by == "system_seed"
        assert successor_rule.customer_charge_amount == Decimal("4000.00")
        assert successor_rule.supersedes_rule_id == retired_rule.id


def test_import_delivery_rules_workbook_is_idempotent_for_existing_active_successor(tmp_path: Path) -> None:
    workbook_path = tmp_path / "delivery_rules.xlsx"
    _write_workbook(
        workbook_path,
        rows=[
            [
                "trr",
                "agungi",
                "agungi",
                "dual_option",
                "delivery",
                "same_day",
                3000,
                "NGN",
                100,
                None,
                None,
                "TRR shipping options 2 snippet 2026-06-12",
                1000,
                4000,
            ]
        ],
    )

    with _build_session() as session:
        first_summary = import_delivery_rules_workbook(
            session,
            workbook_path=workbook_path,
            imported_by="system_seed",
        )
        second_summary = import_delivery_rules_workbook(
            session,
            workbook_path=workbook_path,
            imported_by="system_seed",
        )
        session.commit()

        assert first_summary["price_rule_versions_created"] == 2
        assert second_summary == {
            "areas_created": 0,
            "eligibility_rules_created": 0,
            "price_rule_versions_created": 0,
            "price_rules_retired": 0,
        }
        assert len(list_delivery_areas(session)) == 1
        assert len(list_delivery_route_eligibility_rules(session)) == 1
        assert len(list_delivery_price_rules(session)) == 1
        assert len(list_delivery_price_rules(session, include_inactive=True)) == 2


def test_import_delivery_rules_workbook_keeps_single_active_row_when_price_does_not_change(tmp_path: Path) -> None:
    workbook_path = tmp_path / "delivery_rules.xlsx"
    _write_workbook(
        workbook_path,
        rows=[
            [
                "trr",
                "lekki_phase_1",
                "Lekki Phase 1",
                "dual_option",
                "delivery",
                "standard",
                3000,
                "NGN",
                100,
                None,
                None,
                "TRR shipping options 2 snippet 2026-06-12",
                0,
                3000,
            ]
        ],
    )

    with _build_session() as session:
        summary = import_delivery_rules_workbook(
            session,
            workbook_path=workbook_path,
            imported_by="system_seed",
        )
        session.commit()

        assert summary == {
            "areas_created": 1,
            "eligibility_rules_created": 1,
            "price_rule_versions_created": 1,
            "price_rules_retired": 0,
        }
        active_rules = list_delivery_price_rules(session)
        all_rules = list_delivery_price_rules(session, include_inactive=True)
        assert len(active_rules) == 1
        assert len(all_rules) == 1
        assert active_rules[0].customer_charge_amount == Decimal("3000.00")


def test_import_delivery_rules_workbook_can_override_store_code_for_woo_backfill(tmp_path: Path) -> None:
    workbook_path = tmp_path / "delivery_rules.xlsx"
    _write_workbook(
        workbook_path,
        rows=[
            [
                "trr",
                "agungi",
                "Agungi",
                "dual_option",
                "delivery",
                "same_day",
                3000,
                "NGN",
                100,
                None,
                None,
                "Legacy workbook row",
                1000,
                4000,
            ]
        ],
    )

    with _build_session() as session:
        summary = import_delivery_rules_workbook(
            session,
            workbook_path=workbook_path,
            imported_by="system_seed",
            store_code_override="uby",
        )
        session.commit()

        assert summary == {
            "areas_created": 1,
            "eligibility_rules_created": 1,
            "price_rule_versions_created": 2,
            "price_rules_retired": 1,
        }

        areas = list_delivery_areas(session)
        eligibility_rules = list_delivery_route_eligibility_rules(session)
        all_price_rules = list_delivery_price_rules(session, include_inactive=True)

        assert {area.store_code for area in areas} == {"uby"}
        assert {rule.store_code for rule in eligibility_rules} == {"uby"}
        assert {rule.store_code for rule in all_price_rules} == {"uby"}
        assert not any(area.store_code == "trr" for area in areas)


def test_trr_generated_rules_cover_requested_mainland_areas_as_same_day_and_standard() -> None:
    csv_path = (
        Path(__file__).resolve().parents[2]
        / "docs"
        / "cart-titan"
        / "generated"
        / "trr_delivery_price_rules_2026-07-14.csv"
    )
    with csv_path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))

    expected = {
        "agege": ("5000.00", "4500.00"),
        "amuwo_odofin": ("4500.00", "4000.00"),
        "ejigbo": ("4500.00", "4000.00"),
        "festac_town": ("4500.00", "4000.00"),
        "magodo": ("4500.00", "4000.00"),
        "mile_2": ("4500.00", "4000.00"),
        "ogba": ("4500.00", "4000.00"),
        "okota": ("4500.00", "4000.00"),
    }

    for area_code, (same_day_amount, standard_amount) in expected.items():
        area_rows = [row for row in rows if row["delivery_area_code"] == area_code]
        assert not [row for row in area_rows if row["service_level_code"] == "extreme"]
        assert any(
            row["area_group"] == "dual_option"
            and row["service_level_code"] == "same_day"
            and row["customer_charge_amount"] == same_day_amount
            for row in area_rows
        )
        assert any(
            row["area_group"] == "dual_option"
            and row["service_level_code"] == "standard"
            and row["customer_charge_amount"] == standard_amount
            for row in area_rows
        )

    omole_rows = [row for row in rows if row["delivery_area_code"] == "omole"]
    assert [
        (row["area_group"], row["service_level_code"], row["customer_charge_amount"])
        for row in omole_rows
    ] == [
        ("extreme_only", "extreme", "4500.00")
    ]


def test_import_delivery_rules_workbook_seeds_customer_area_aliases(tmp_path: Path) -> None:
    workbook_path = tmp_path / "delivery_rules.xlsx"
    rows = [
        [
            "trr",
            "agungi",
            "Agungi",
            "dual_option",
            "delivery",
            "same_day",
            3000,
            "NGN",
            100,
            None,
            None,
            "seed",
            None,
            None,
        ],
        [
            "trr",
            "anthony_village",
            "Anthony Village",
            "dual_option",
            "delivery",
            "same_day",
            3500,
            "NGN",
            100,
            None,
            None,
            "seed",
            None,
            None,
        ],
        [
            "trr",
            "festac_town",
            "Festac Town",
            "dual_option",
            "delivery",
            "same_day",
            4500,
            "NGN",
            100,
            None,
            None,
            "seed",
            None,
            None,
        ],
        [
            "trr",
            "ikeja",
            "Ikeja",
            "dual_option",
            "delivery",
            "same_day",
            4000,
            "NGN",
            100,
            None,
            None,
            "seed",
            None,
            None,
        ],
        [
            "trr",
            "lagos_island",
            "Lagos Island",
            "dual_option",
            "delivery",
            "same_day",
            3000,
            "NGN",
            100,
            None,
            None,
            "seed",
            None,
            None,
        ],
        [
            "trr",
            "okota",
            "Okota",
            "dual_option",
            "delivery",
            "same_day",
            4500,
            "NGN",
            100,
            None,
            None,
            "seed",
            None,
            None,
        ],
        [
            "trr",
            "osapa_london",
            "Osapa London",
            "dual_option",
            "delivery",
            "same_day",
            3000,
            "NGN",
            100,
            None,
            None,
            "seed",
            None,
            None,
        ],
        [
            "trr",
            "surulere",
            "Surulere",
            "dual_option",
            "delivery",
            "same_day",
            3500,
            "NGN",
            100,
            None,
            None,
            "seed",
            None,
            None,
        ],
    ]
    _write_workbook(workbook_path, rows=rows)

    with _build_session() as session:
        import_delivery_rules_workbook(
            session,
            workbook_path=workbook_path,
            imported_by="system_seed",
        )
        session.commit()

        aliases = {
            (alias.delivery_area_code, alias.alias_text)
            for alias in list_delivery_area_aliases(session)
        }

        assert ("agungi", "Ologolo") in aliases
        assert ("anthony_village", "Anthony") in aliases
        assert ("festac_town", "Festac") in aliases
        assert ("ikeja", "Ikeja GRA") in aliases
        assert ("ikeja", "Opebi") in aliases
        assert ("ikeja", "Allen") in aliases
        assert ("ikeja", "Alausa") in aliases
        assert ("lagos_island", "Marina") in aliases
        assert ("lagos_island", "Idumota") in aliases
        assert ("okota", "Ago Palace") in aliases
        assert ("osapa_london", "Jakande") in aliases
        assert ("surulere", "Ojuelegba") in aliases


def test_standard_delivery_reference_payload_covers_nigeria_without_duplicate_lga_codes() -> None:
    payload_path = Path(__file__).resolve().parents[1] / "data" / "standard_delivery_lgas.json"
    payload = json.loads(payload_path.read_text())
    lga_codes = [row["lga_code"] for row in payload["lgas"]]

    assert len(payload["states"]) == 37
    assert len(payload["lgas"]) == 774
    assert not [code for code, count in Counter(lga_codes).items() if count > 1]
    assert any(row["state_code"] == "LA" and row["lga_code"] == "la_agege" for row in payload["lgas"])
    assert any(row["state_code"] == "FC" and row["lga_code"] == "abaji" for row in payload["lgas"])


def test_ensure_standard_delivery_seed_covers_non_lagos_reference_lgas() -> None:
    payload_path = Path(__file__).resolve().parents[1] / "data" / "standard_delivery_lgas.json"
    payload = json.loads(payload_path.read_text())

    with _build_session() as session:
        import_reference_geography(session, states=payload["states"], lgas=payload["lgas"])
        summary = ensure_standard_delivery_seed(session)
        second_summary = ensure_standard_delivery_seed(session)

        areas = list_delivery_areas(session)
        coverage_rows = list_delivery_area_coverage_rows(session)
        price_rules = list_delivery_price_rules(session)
        eligibility_rules = list_delivery_route_eligibility_rules(session)

        assert summary == {
            "areas_created": 36,
            "coverage_created": 754,
            "eligibility_created": 36,
            "prices_created": 36,
        }
        assert second_summary == {
            "areas_created": 0,
            "coverage_created": 0,
            "eligibility_created": 0,
            "prices_created": 0,
        }
        assert len(areas) == 36
        assert len(coverage_rows) == 754
        assert len(price_rules) == 36
        assert len(eligibility_rules) == 36
        assert not any(area.state_code == "LA" for area in areas)

        ekiti_price = next(rule for rule in price_rules if rule.delivery_area_code == "ek_standard_delivery")
        ekiti_area = next(area for area in areas if area.delivery_area_code == "ek_standard_delivery")
        assert ekiti_area.city_label == "Ekiti standard delivery"
        assert ekiti_price.customer_charge_amount == Decimal("6500.00")


def test_storefront_areas_include_customer_facing_fct_districts() -> None:
    payload_path = Path(__file__).resolve().parents[1] / "data" / "standard_delivery_lgas.json"
    payload = json.loads(payload_path.read_text())

    with _build_session() as session:
        import_reference_geography(session, states=payload["states"], lgas=payload["lgas"])
        ensure_standard_delivery_seed(session)

        rows = list_storefront_area_rows(session, store_code="uby", state_code="FC")
        by_city = {row.city_name: row for row in rows}

        assert "Abuja Municipal Area Council" in by_city
        assert "Gwarinpa" in by_city
        assert by_city["Gwarinpa"].area_code == "fc_standard_delivery"
        assert by_city["Gwarinpa"].option_code == "fc_gwarinpa"
        assert by_city["Gwarinpa"].source == "fct_district_alias"
        assert "Gwarimpa" in by_city["Gwarinpa"].alias_texts
