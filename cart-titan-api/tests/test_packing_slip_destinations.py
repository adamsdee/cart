"""Thermal labels identify the destination without changing fulfillment facts."""
from io import BytesIO

import pytest
from pypdf import PdfReader

from app.services.packing_slips import generate_packing_slips_pdf
from test_api_workflow import _build_session
from test_thermal_packing_slip_design import reference_order


@pytest.mark.parametrize("paper", ["thermal_4x6", "thermal_roll"])
@pytest.mark.parametrize("state,code,coverage,expected", [
    ("RI", "RI", "interstate", "Rivers (Interstate)"),
    (None, "AK", "interstate", "Akwa Ibom (Interstate)"),
    ("Lagos", "LA", "lagos_island", "Lagos (Island)"),
    ("Lagos", "LA", "lagos_mainland", "Lagos (Mainland)"),
])
def test_state_heading_and_full_address_are_printed(paper, state, code, coverage, expected):
    with _build_session() as db:
        operation = reference_order(db)
        operation.delivery_state = state
        operation.state_code = code
        operation.coverage_code = coverage
        operation.delivery_address_line_1 = "25 Destination Road"
        operation.delivery_address_line_2 = "Flat 7, Second Floor"
        operation.delivery_city = "Destination City"
        db.commit()
        original = (operation.current_status, operation.state_code, operation.coverage_code, operation.delivery_state)
        reader = PdfReader(BytesIO(generate_packing_slips_pdf(db, [operation.id], packing_slip_format=paper)))
        printed = " ".join(" ".join(page.extract_text() for page in reader.pages).split())
        for value in [expected, "25 Destination Road", "Flat 7, Second Floor", "Destination City", "101212", "NG"]:
            assert value in printed
        assert "Interstate Delivery" not in printed
        assert float(reader.pages[0].mediabox.width) == 288
        if paper == "thermal_4x6":
            assert float(reader.pages[0].mediabox.height) == 432
        db.refresh(operation)
        assert (operation.current_status, operation.state_code, operation.coverage_code, operation.delivery_state) == original


def test_foreign_state_is_not_interpreted_as_a_nigerian_state_code():
    with _build_session() as db:
        operation = reference_order(db)
        operation.delivery_country = "US"
        operation.delivery_state = "LA"
        operation.state_code = "LA"
        operation.coverage_code = "international"
        db.commit()
        reader = PdfReader(BytesIO(generate_packing_slips_pdf(db, [operation.id], packing_slip_format="thermal_4x6")))
        printed = " ".join(reader.pages[0].extract_text().split())
        assert "LA (Interstate)" in printed
        assert "Lagos" not in printed.split("From")[0]
