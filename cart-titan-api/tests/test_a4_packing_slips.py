"""Ordinary staff printing uses true A4 and the approved label's existing data/layout."""
from io import BytesIO

import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4, letter

from app.main import app
from app.models import FulfillmentEvent, OrderOperationLine, PrintBatch
from app.schemas.operations import PackingSlipPdfRequest
from app.services.packing_slips import generate_packing_slips_pdf
from test_api_workflow import _build_session, _client_with_seed, _login
from test_thermal_packing_slip_design import reference_order


def test_a4_is_an_explicit_supported_format_without_changing_the_legacy_default():
    request = PackingSlipPdfRequest(order_operation_ids=[], packing_slip_format="a4")
    assert request.packing_slip_format == "a4"
    assert PackingSlipPdfRequest(order_operation_ids=[]).packing_slip_format == "letter"


def test_a4_reuses_the_approved_design_with_actual_a4_pages_and_protected_qr_links():
    with _build_session() as db:
        order = reference_order(db)
        before = (order.current_status, order.order_total_amount)
        reader = PdfReader(BytesIO(generate_packing_slips_pdf(db, [order.id], packing_slip_format="a4")))
        assert len(reader.pages) == 1
        page = reader.pages[0]
        assert float(page.mediabox.width) == pytest.approx(A4[0], abs=.01)
        assert float(page.mediabox.height) == pytest.approx(A4[1], abs=.01)
        printed = page.extract_text()
        for value in ["PACKING SLIP", "Delivery mode", "Lagos (Mainland)", "Area", "Ship to",
                      "Staging Delivery Customer 4", "Cosrx Fulfillment Test Essence", "Subtotal", "NGN 12,300.00"]:
            assert value in printed
        links = [a.get_object() for a in page["/Annots"]]
        assert any(str(a["/A"]["/URI"]).endswith(f"/orders/{order.id}") for a in links)
        # Clickable areas must follow the enlarged design, rather than staying at 4x6 coordinates.
        assert any(float(a["/Rect"][2]) > 400 for a in links)
        assert (order.current_status, order.order_total_amount) == before


@pytest.mark.parametrize("paper", ["letter", "a4", "thermal_4x6", "thermal_roll"])
@pytest.mark.parametrize("coverage", ["lagos_island", "lagos_mainland"])
def test_same_day_is_visible_alongside_the_destination_zone_in_every_format(paper, coverage):
    with _build_session() as db:
        order = reference_order(db)
        order.service_level_code = "same_day"
        order.coverage_code = coverage
        db.commit()
        reader = PdfReader(BytesIO(generate_packing_slips_pdf(db, [order.id], packing_slip_format=paper)))
        printed = " ".join(page.extract_text() for page in reader.pages)
        assert "Same-Day" in printed
        assert coverage.split("_")[1].title() in printed
        assert order.service_level_code == "same_day"


@pytest.mark.parametrize("service", ["standard", "extended", "pickup", "locker"])
def test_a4_does_not_invent_same_day_for_other_saved_services(service):
    with _build_session() as db:
        order = reference_order(db)
        order.service_level_code = service
        db.commit()
        reader = PdfReader(BytesIO(generate_packing_slips_pdf(db, [order.id], packing_slip_format="a4")))
        assert "Same-Day" not in " ".join(page.extract_text() for page in reader.pages)


def test_long_a4_order_keeps_every_product_and_page_within_the_a4_contract():
    with _build_session() as db:
        order = reference_order(db)
        for index in range(30):
            db.add(OrderOperationLine(order_operation_id=order.id, external_line_ref=f"extra-{index}",
                sku=f"A4-SKU-{index:02d}", product_name_snapshot=f"Long A4 product {index:02d}",
                quantity_ordered=1, unit_price_amount=100, line_total_amount=100))
        db.commit()
        reader = PdfReader(BytesIO(generate_packing_slips_pdf(db, [order.id], packing_slip_format="a4")))
        assert len(reader.pages) > 1
        printed = " ".join(page.extract_text() for page in reader.pages)
        for index in range(30):
            assert printed.count(f"Long A4 product {index:02d}") == 1
        for page in reader.pages:
            assert float(page.mediabox.width) == pytest.approx(A4[0], abs=.01)
            assert float(page.mediabox.height) == pytest.approx(A4[1], abs=.01)
            assert any(str(a.get_object()["/A"]["/URI"]).endswith(f"/orders/{order.id}") for a in page["/Annots"])


def test_existing_letter_and_fixed_thermal_page_sizes_are_preserved():
    with _build_session() as db:
        order = reference_order(db)
        for paper, dimensions in [("letter", letter), ("thermal_4x6", (288, 432))]:
            page = PdfReader(BytesIO(generate_packing_slips_pdf(db, [order.id], packing_slip_format=paper))).pages[0]
            assert (float(page.mediabox.width), float(page.mediabox.height)) == dimensions


def test_a4_print_and_reprint_keep_the_existing_actor_history_and_workflow():
    with _build_session() as db:
        order = reference_order(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        original_total = order.order_total_amount
        try:
            for count in [1, 2]:
                response = client.post("/orders/packing-slips/pdf", json={
                    "order_operation_ids": [str(order.id)], "packing_slip_format": "a4",
                    "record_print_batch": True, "note": "A4 workflow acceptance",
                })
                assert response.status_code == 200
                assert response.headers["x-cart-titan-packing-slip-format"] == "a4"
                page = PdfReader(BytesIO(response.content)).pages[0]
                assert float(page.mediabox.width) == pytest.approx(A4[0], abs=.01)
                db.refresh(order)
                assert order.current_status == "ready_to_pack"
                assert order.order_total_amount == original_total
                assert db.query(PrintBatch).count() == count
            assert {batch.printed_by for batch in db.query(PrintBatch)} == {"processor@buybetter.ng"}
            assert {batch.batch_type for batch in db.query(PrintBatch)} == {"single_order_slip", "reprint_run"}
            events = db.query(FulfillmentEvent).filter(FulfillmentEvent.order_operation_id == order.id,
                FulfillmentEvent.event_type.in_(["slip_printed", "slip_reprinted"])).all()
            assert {event.event_type for event in events} == {"slip_printed", "slip_reprinted"}
            assert all(event.actor_ref == "processor@buybetter.ng" for event in events)
        finally:
            app.dependency_overrides.clear()
