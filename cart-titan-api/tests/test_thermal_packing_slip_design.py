"""The approved 21 October label, populated from saved order facts."""
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO

import pytest
from pypdf import PdfReader
from reportlab.pdfbase.pdfmetrics import stringWidth

from app.main import app
from app.models import OrderOperation, OrderOperationLine
from app.services.packing_slips import generate_packing_slips_pdf
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


def reference_order(db):
    operation = _seed_foundation(db)
    operation.external_order_ref = "STG-NEEDS-PRINT-DEL-04"
    operation.customer_name_snapshot = "Staging Delivery Customer 4"
    operation.customer_phone = "08090000004"
    operation.customer_email = "staging.del.4@example.com"
    operation.customer_ref = "source-customer-004"
    operation.delivery_address_line_1 = "12 Staging Delivery Street"
    operation.delivery_city = "Yaba"
    operation.delivery_state = "Lagos"
    operation.delivery_postcode = "101212"
    operation.delivery_country = "NG"
    operation.placed_at = datetime(2026, 9, 9, 10, tzinfo=UTC)
    operation.order_total_amount = Decimal("12300.00")
    line = db.query(OrderOperationLine).one()
    line.product_name_snapshot = "Cosrx Fulfillment Test Essence"
    line.variant_name_snapshot = None
    line.sku = "STG-SRCH-004"
    line.quantity_ordered = 1
    line.unit_price_amount = Decimal("9800.00")
    line.line_total_amount = Decimal("9800.00")
    db.commit()
    return operation


def render(db, operation):
    return PdfReader(BytesIO(generate_packing_slips_pdf(
        db, [operation.id], packing_slip_format="thermal_4x6",
    )))


def text(reader):
    return "\n".join(page.extract_text() for page in reader.pages)


def test_reference_design_has_live_contact_area_money_and_protected_clickable_qr(monkeypatch):
    from app.services import packing_slips
    payloads = []
    draw_qr = packing_slips._draw_qr

    def capture(pdf, payload, *args):
        payloads.append(payload)
        return draw_qr(pdf, payload, *args)

    monkeypatch.setattr(packing_slips, "_draw_qr", capture)
    with _build_session() as db:
        operation = reference_order(db)
        reader = render(db, operation)
        assert len(reader.pages) == 1
        assert tuple(reader.pages[0].mediabox) == (0, 0, 288, 432)
        printed = text(reader)
        for value in (
            "PACKING SLIP", "#STG-NEEDS-PRINT-DEL-04", "Delivery mode",
            "Lagos (Mainland)", "Area", "Yaba", "Ship to", "Staging Delivery Customer 4",
            "08090000004", "staging.del.4@example.com", "12 Staging Delivery Street",
            "Yaba, Lagos 101212, NG", "09/09/2026", "Items", "Cosrx Fulfillment Test Essence",
            "SKU STG-SRCH-004", "NGN 9,800.00 each", "Subtotal", "Delivery",
            "NGN 2,500.00", "NGN 12,300.00", "100% authentic", "Skincare experts",
        ):
            assert value in printed
        assert "source-customer-004" not in printed
        assert "claude.ai" not in printed
        assert len(payloads) == 1
        assert payloads[0].endswith(f"/orders/{operation.id}")
        assert "?" not in payloads[0]
        links = [a.get_object()["/A"]["/URI"] for a in reader.pages[0]["/Annots"]]
        assert payloads[0] in links
        fonts = [f.get_object()["/BaseFont"] for f in reader.pages[0]["/Resources"]["/Font"].values()]
        for weight in ("Regular", "Medium", "SemiBold", "Bold"):
            assert any(f"JostRoman-{weight}" in f for f in fonts)


def test_other_orders_never_inherit_the_reference_sample_values():
    with _build_session() as db:
        operation = reference_order(db)
        operation.external_order_ref = "LIVE-OTHER-987"
        operation.customer_name_snapshot = "Different Customer"
        operation.customer_email = "different@example.test"
        operation.customer_phone = "08123456789"
        operation.delivery_area_code = "gwarinpa"
        operation.coverage_code = "interstate"
        operation.state_code = "FC"
        operation.delivery_city = "Abuja"
        operation.delivery_state = "FCT"
        operation.placed_at = datetime(2026, 10, 20, 23, 30, tzinfo=UTC)
        operation.order_total_amount = Decimal("37000")
        operation.checkout_delivery_charge_amount = Decimal("4000")
        line = db.query(OrderOperationLine).one()
        line.product_name_snapshot = "Different Serum"
        line.sku = "OTHER-SKU"
        line.variant_name_snapshot = "50 ml"
        line.quantity_ordered = 3
        line.unit_price_amount = Decimal("11000")
        line.line_total_amount = Decimal("33000")
        db.commit()
        printed = text(render(db, operation))
        for value in ("LIVE-OTHER-987", "Different Customer", "different@example.test", "08123456789",
                      "FCT (Interstate)", "Gwarinpa", "21/10/2026", "Different Serum", "50 ml",
                      "OTHER-SKU", "NGN 11,000.00 each", "NGN 33,000.00", "NGN 37,000.00"):
            assert value in printed
        for sample in ("STG-NEEDS-PRINT-DEL-04", "Staging Delivery Customer 4", "Cosrx", "NGN 12,300.00"):
            assert sample not in printed


def test_reference_layout_anchors_match_the_supplied_four_by_six_artwork():
    # Measured from the supplied PDF after removing its A4 browser-print frame.
    # Coordinates are PDF points from the label's left and top edges.
    expected = {
        "BuyBetter": (42.328, 30, "Medium"),
        "Ship to": (14.168, 108, "SemiBold"),
        "Staging Delivery Customer 4": (14.168, 122.25, "Bold"),
        "08090000004": (14.168, 135, "SemiBold"),
        "Date": (214.312, 181.5, "Regular"),
        "Cosrx Fulfillment Test Essence": (31.16, 236.25, "SemiBold"),
        "Subtotal": (126.434, 340.5, "Regular"),
        "Thank you for shopping with BuyBetter!": (14.168, 408, "SemiBold"),
    }
    with _build_session() as db:
        reader = render(db, reference_order(db))
        found = {}

        def visit(value, cm, tm, font, size):
            value = value.strip()
            if value in expected:
                found[value] = (tm[4], 432 - tm[5], str(font["/BaseFont"]))

        reader.pages[0].extract_text(visitor_text=visit)
        for value, (x, top, weight) in expected.items():
            actual_x, actual_top, actual_font = found[value]
            assert actual_x == pytest.approx(x, abs=.75)
            assert actual_top == pytest.approx(top, abs=.75)
            assert f"JostRoman-{weight}" in actual_font


def test_multiple_orders_have_independent_labels_and_qr_destinations():
    with _build_session() as db:
        first = reference_order(db)
        second = OrderOperation(
            external_order_ref="SECOND-ORDER", storefront_code="woocommerce", channel_code="ECOM",
            route_code=first.route_code, service_level_code="standard", coverage_code="lagos_island",
            delivery_area_code="ikoyi", current_status="needs_printing", payment_state="cleared",
            is_actionable=True, customer_name_snapshot="Second Buyer", currency_code="NGN",
            order_total_amount=Decimal("2500"), checkout_delivery_charge_amount=Decimal("2500"),
        )
        db.add(second)
        db.commit()
        reader = PdfReader(BytesIO(generate_packing_slips_pdf(
            db, [first.id, second.id], packing_slip_format="thermal_4x6",
        )))
        assert len(reader.pages) == 2
        for page, order in zip(reader.pages, (first, second)):
            assert order.external_order_ref in page.extract_text()
            assert order.customer_name_snapshot in page.extract_text()
            links = [a.get_object()["/A"]["/URI"] for a in page["/Annots"]]
            assert all(link.endswith(f"/orders/{order.id}") for link in links)
        assert "Staging Delivery Customer 4" not in reader.pages[1].extract_text()


@pytest.mark.parametrize("total", [Decimal("0"), Decimal("9999999999.99")])
def test_saved_total_is_preserved_including_zero_and_large_values(total):
    with _build_session() as db:
        operation = reference_order(db)
        operation.order_total_amount = total
        db.commit()
        assert f"NGN {total:,.2f}" in text(render(db, operation))


def test_long_wholesale_orders_keep_every_item_and_totals_on_final_label():
    with _build_session() as db:
        operation = reference_order(db)
        for index in range(30):
            db.add(OrderOperationLine(
                order_operation_id=operation.id, sku=f"WHOLESALE-{index:03}",
                product_name_snapshot=f"Wholesale item {index:03} " + "Long product description " * 6,
                variant_name_snapshot="Large bottle", quantity_ordered=12,
                unit_price_amount=Decimal("15000"), line_total_amount=Decimal("180000"),
            ))
        db.commit()
        reader = render(db, operation)
        assert len(reader.pages) > 1
        printed = text(reader)
        for index in range(30):
            assert printed.count(f"SKU WHOLESALE-{index:03}") == 1
        for page in reader.pages:
            assert tuple(page.mediabox) == (0, 0, 288, 432)
            assert "STG-NEEDS-PRINT-DEL-04" in page.extract_text()
        assert all("Subtotal" not in p.extract_text() for p in reader.pages[:-1])
        assert "NGN 12,300.00" in reader.pages[-1].extract_text()


def test_long_names_addresses_and_unbroken_skus_are_not_discarded():
    with _build_session() as db:
        operation = reference_order(db)
        operation.customer_name_snapshot = ("Long customer name " * 12) + "NAME-END"
        operation.customer_email = "x" * 220 + "@example.test"
        operation.delivery_address_line_1 = ("Building and street " * 12) + "ADDRESS-END"
        operation.delivery_address_line_2 = ("More address details " * 11) + "ADDRESS-TWO-END"
        line = db.query(OrderOperationLine).one()
        line.product_name_snapshot = ("Long product name " * 12) + "PRODUCT-END"
        line.sku = "X" * 240 + "SKU-END"
        db.commit()
        printed = "".join(text(render(db, operation)).split())
        for ending in ("NAME-END", "ADDRESS-END", "ADDRESS-TWO-END", "PRODUCT-END", "SKU-END"):
            assert ending in printed


def test_pickup_uses_existing_pickup_address_contract():
    with _build_session() as db:
        operation = reference_order(db)
        operation.service_level_code = "pickup"
        operation.pickup_location_code = "lekki"
        operation.pickup_location_label = "Lekki Store Pickup"
        db.commit()
        printed = text(render(db, operation))
        assert "Lekki Store Pickup" in printed
        assert "16B Aliu Animashaun Avenue" in printed
        assert "12 Staging Delivery Street" not in printed
        assert "Yaba" not in printed


@pytest.mark.parametrize("case", ["oversized_item", "oversized_destination", "oversized_delivery_area"])
def test_maximum_length_facts_stay_inside_printable_label_bounds(case):
    with _build_session() as db:
        operation = reference_order(db)
        if case == "oversized_item":
            line = db.query(OrderOperationLine).one()
            line.product_name_snapshot = "W" * 247 + "NAME-END"
            line.variant_name_snapshot = "W" * 248 + "VAR-END"
            line.sku = "W" * 248 + "SKU-END"
            endings = ("NAME-END", "VAR-END", "SKU-END")
        elif case == "oversized_destination":
            operation.service_level_code = "locker"
            operation.pickup_location_code = "fez_abuja"
            operation.pickup_location_label = "W" * 247 + "SITE-END"
            endings = ("SITE-END",)
        else:
            operation.delivery_area_code = "w" * 112 + "AREA-END"
            # Area codes are displayed with separators normalized to spaces.
            endings = ("AREAEND",)
        db.commit()
        reader = render(db, operation)
        assert len(reader.pages) > 1
        printed = "".join(text(reader).split()).upper()
        for ending in endings:
            assert ending in printed

        def visible(value, cm, tm, font, size):
            value = value.rstrip("\n")
            if not value.strip():
                return
            font_name = str(font["/BaseFont"]).split("+")[-1].replace("JostRoman-", "Jost-")
            assert 13 <= tm[4] <= 275, value
            assert 14 <= 432 - tm[5] <= 418, value
            # Also catches unbroken text extending horizontally off-label.
            assert tm[4] + stringWidth(value, font_name, size) <= 275, value

        for page in reader.pages:
            page.extract_text(visitor_text=visible)


def test_preview_and_bulk_thermal_labels_preserve_existing_workflow():
    with _build_session() as db:
        operation = reference_order(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        try:
            response = client.post("/orders/packing-slips/pdf", json={
                "order_operation_ids": [str(operation.id), str(operation.id)],
                "packing_slip_format": "thermal_4x6", "record_print": False,
            })
            assert response.status_code == 200
            assert response.headers["x-cart-titan-packing-slip-format"] == "thermal_4x6"
            assert len(PdfReader(BytesIO(response.content)).pages) == 1
            db.refresh(operation)
            assert operation.current_status == "needs_printing"
        finally:
            app.dependency_overrides.clear()
