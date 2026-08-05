from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from sqlalchemy.orm import Session

from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.models.operations import DeliveryFallbackRule, SameDayEligibilityPolicy
from app.repositories.delivery_rules import create_delivery_fallback_rule, create_same_day_eligibility_policy
from app.services.delivery_quote_parity import (
    QuoteOutcome,
    QuoteParityFixture,
    QuoteRequest,
    build_workbook_active_price_fixtures,
    run_quote_parity_check,
)
from app.services.delivery_rule_seed import import_delivery_rules_workbook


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
                text = str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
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


def _seed_supporting_policies(session: Session) -> None:
    create_delivery_fallback_rule(
        session,
        DeliveryFallbackRule(
            store_code="trr",
            state_code="LA",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("3500.00"),
            currency_code="NGN",
            requires_unresolved_area=True,
            source_note="lagos fallback same-day",
            is_active=True,
        ),
    )
    create_same_day_eligibility_policy(
        session,
        SameDayEligibilityPolicy(
            store_code="trr",
            service_level_code="same_day",
            timezone_name="Africa/Lagos",
            weekday_numbers=[1, 2, 3, 4, 5, 6],
            cutoff_time_local="11:00",
            source_note="same-day default policy",
            is_active=True,
        ),
    )
    session.commit()


def test_quote_parity_matches_workbook_active_prices_and_operational_fixtures(tmp_path: Path) -> None:
    workbook_path = tmp_path / "delivery_rules.xlsx"
    _write_workbook(
        workbook_path,
        rows=[
            ["trr", "agungi", "Agungi", "dual_option", "delivery", "same_day", 3000, "NGN", 100, None, None, "seed", 1000, 4000],
            ["trr", "agungi", "Agungi", "dual_option", "delivery", "standard", 2500, "NGN", 100, None, None, "seed", 500, 3000],
        ],
    )

    with _build_session() as session:
        import_delivery_rules_workbook(session, workbook_path=workbook_path, imported_by="system_seed")
        _seed_supporting_policies(session)

        fixtures = build_workbook_active_price_fixtures(workbook_path)
        fixtures.extend(
            [
                QuoteParityFixture(
                    label="fallback_same_day_before_cutoff",
                    request=QuoteRequest(
                        store_code="trr",
                        delivery_area_code=None,
                        state_code="LA",
                        fulfillment_method_code="delivery",
                        service_level_code="same_day",
                        requested_at=datetime.fromisoformat("2026-07-13T10:30:00+01:00"),
                    ),
                    expected=QuoteOutcome(
                        status="priced",
                        customer_charge_amount=Decimal("3500.00"),
                        matched_source="state_fallback",
                        reason_code=None,
                    ),
                ),
                QuoteParityFixture(
                    label="same_day_after_cutoff",
                    request=QuoteRequest(
                        store_code="trr",
                        delivery_area_code="agungi",
                        state_code="LA",
                        fulfillment_method_code="delivery",
                        service_level_code="same_day",
                        requested_at=datetime.fromisoformat("2026-07-13T11:30:00+01:00"),
                    ),
                    expected=QuoteOutcome(
                        status="unavailable",
                        customer_charge_amount=None,
                        matched_source=None,
                        reason_code="same_day_cutoff_passed",
                    ),
                ),
            ]
        )

        report = run_quote_parity_check(session, fixtures=fixtures)

        assert report["total"] == 4
        assert report["matched"] == 4
        assert report["mismatches"] == []


def test_quote_parity_reports_mismatch_with_expected_and_actual_outcomes(tmp_path: Path) -> None:
    workbook_path = tmp_path / "delivery_rules.xlsx"
    _write_workbook(
        workbook_path,
        rows=[
            ["trr", "agungi", "Agungi", "dual_option", "delivery", "same_day", 3000, "NGN", 100, None, None, "seed", 1000, 4000],
        ],
    )

    with _build_session() as session:
        import_delivery_rules_workbook(session, workbook_path=workbook_path, imported_by="system_seed")
        _seed_supporting_policies(session)

        fixtures = [
            QuoteParityFixture(
                label="mismatch_fixture",
                request=QuoteRequest(
                    store_code="trr",
                    delivery_area_code="agungi",
                    state_code="LA",
                    fulfillment_method_code="delivery",
                    service_level_code="same_day",
                    requested_at=datetime.fromisoformat("2026-07-13T10:00:00+01:00"),
                ),
                expected=QuoteOutcome(
                    status="priced",
                    customer_charge_amount=Decimal("9999.00"),
                    matched_source="explicit_area",
                    reason_code=None,
                ),
            )
        ]

        report = run_quote_parity_check(session, fixtures=fixtures)

        assert report["total"] == 1
        assert report["matched"] == 0
        assert len(report["mismatches"]) == 1
        mismatch = report["mismatches"][0]
        assert mismatch["label"] == "mismatch_fixture"
        assert mismatch["expected"]["customer_charge_amount"] == "9999.00"
        assert mismatch["actual"]["customer_charge_amount"] == "4000.00"
