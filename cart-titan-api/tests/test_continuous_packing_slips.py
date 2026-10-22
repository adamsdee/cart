"""Continuous paper keeps each order together without scaling down its contents."""
from decimal import Decimal
from io import BytesIO

import pytest
from fastapi import HTTPException
from pypdf import PdfReader
from reportlab.pdfbase.pdfmetrics import stringWidth

from app.main import app
from app.models import OrderOperation, OrderOperationLine, PrintBatch
from app.services.packing_slips import generate_packing_slips_pdf
from test_api_workflow import _build_session, _client_with_seed, _login
from test_thermal_packing_slip_design import reference_order


def render(db, ids):
    return PdfReader(BytesIO(generate_packing_slips_pdf(db, ids, packing_slip_format="thermal_roll")))


def add_items(db, operation, count):
    for index in range(count):
        db.add(OrderOperationLine(
            order_operation_id=operation.id, sku=f"ROLL-{index:03}",
            product_name_snapshot=f"Roll product {index:03} " + "Long product description " * 4,
            barcode=f"400590037{index:04}", alternate_barcodes=[f"400590094{index:04}"],
            quantity_ordered=2, unit_price_amount=Decimal("15000"), line_total_amount=Decimal("30000"),
        ))
    db.commit()


def assert_printable(page):
    height = float(page.mediabox.height)
    assert float(page.mediabox.width) == 288

    def visible(value, cm, tm, font, size):
        value = value.rstrip("\n")
        if not value.strip():
            return
        name = str(font["/BaseFont"]).split("+")[-1].replace("JostRoman-", "Jost-")
        assert 13 <= tm[4] <= 275, value
        assert 14 <= height - tm[5] <= height - 14, value
        assert tm[4] + stringWidth(value, name, size) <= 275, value

    page.extract_text(visitor_text=visible)


@pytest.mark.parametrize("count", [0, 2, 30])
def test_order_is_one_readable_receipt_with_every_item_and_barcode(count):
    with _build_session() as db:
        operation = reference_order(db)
        add_items(db, operation, count)
        reader = render(db, [operation.id])
        assert len(reader.pages) == 1
        page = reader.pages[0]
        assert float(page.mediabox.height) >= 432
        if count:
            assert float(page.mediabox.height) > 432
        printed = page.extract_text()
        for index in range(count):
            for value in (f"SKU ROLL-{index:03}", f"400590037{index:04}", f"400590094{index:04}"):
                assert printed.count(value) == 1
        assert printed.count("Subtotal") == 1
        assert printed.count("Thank you for shopping") == 1
        assert "NGN 12,300.00" in printed
        assert "Continued" not in printed
        assert_printable(page)
        links = [a.get_object()["/A"]["/URI"] for a in page["/Annots"]]
        assert all(url.endswith(f"/orders/{operation.id}") for url in links)


def test_long_customer_address_product_and_aliases_are_not_clipped():
    with _build_session() as db:
        operation = reference_order(db)
        operation.customer_name_snapshot = "Long customer name " * 12 + "NAME-END"
        operation.delivery_address_line_1 = "Building and street " * 12 + "ADDRESS-END"
        operation.delivery_address_line_2 = "Further directions " * 12 + "DIRECTIONS-END"
        line = db.query(OrderOperationLine).one()
        line.product_name_snapshot = "W" * 247 + "PRODUCT-END"
        line.variant_name_snapshot = "W" * 248 + "VARIANT-END"
        line.sku = "W" * 248 + "SKU-END"
        line.barcode = "4005900376978"
        line.alternate_barcodes = [f"400590094{i:04}" for i in range(30)]
        db.commit()
        reader = render(db, [operation.id])
        assert len(reader.pages) == 1
        page = reader.pages[0]
        printed = "".join(page.extract_text().split())
        for ending in ("NAME-END", "ADDRESS-END", "DIRECTIONS-END", "PRODUCT-END", "VARIANT-END", "SKU-END", "4005900940029"):
            assert ending in printed
        assert_printable(page)


def test_batch_has_one_independently_sized_receipt_per_order():
    with _build_session() as db:
        first = reference_order(db)
        add_items(db, first, 8)
        second = OrderOperation(
            storefront_code="buybetter", channel_code="woo", external_order_ref="ROLL-SECOND",
            customer_name_snapshot="Second Customer", route_code=first.route_code,
            service_level_code="same_day",
            current_status="needs_printing", payment_state="cleared", currency_code="NGN",
            order_total_amount=Decimal("0"),
        )
        db.add(second)
        db.flush()
        db.add(OrderOperationLine(
            order_operation_id=second.id, sku="SECOND-ONLY", product_name_snapshot="Second item",
            quantity_ordered=1, unit_price_amount=Decimal("0"), line_total_amount=Decimal("0"),
        ))
        db.commit()
        reader = render(db, [first.id, second.id, first.id])
        assert len(reader.pages) == 2
        assert reader.pages[0].mediabox.height > reader.pages[1].mediabox.height
        for page, operation, other in ((reader.pages[0], first, second), (reader.pages[1], second, first)):
            assert operation.external_order_ref in page.extract_text()
            assert other.external_order_ref not in page.extract_text()
            assert_printable(page)
            assert all(a.get_object()["/A"]["/URI"].endswith(f"/orders/{operation.id}") for a in page["/Annots"])
        assert "NGN 0.00" in reader.pages[1].extract_text()


def test_preview_does_not_record_a_print_or_move_an_order():
    with _build_session() as db:
        operation = reference_order(db)
        add_items(db, operation, 2)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        before = db.query(PrintBatch).count()
        try:
            response = client.post("/orders/packing-slips/pdf", json={
                "order_operation_ids": [str(operation.id)],
                "packing_slip_format": "thermal_roll", "record_print_batch": False,
            })
            assert response.status_code == 200
            assert response.headers["x-cart-titan-packing-slip-format"] == "thermal_roll"
            assert len(PdfReader(BytesIO(response.content)).pages) == 1
            db.refresh(operation)
            assert operation.current_status == "needs_printing"
            assert db.query(PrintBatch).count() == before
        finally:
            app.dependency_overrides.clear()


def test_order_exceeding_printer_length_is_rejected_without_recording_a_print():
    with _build_session() as db:
        operation = reference_order(db)
        add_items(db, operation, 140)
        before = db.query(PrintBatch).count()
        with pytest.raises(HTTPException) as error:
            render(db, [operation.id])
        assert error.value.status_code == 422
        assert "3 metre" in error.value.detail
        assert db.query(PrintBatch).count() == before
        assert operation.current_status == "needs_printing"
