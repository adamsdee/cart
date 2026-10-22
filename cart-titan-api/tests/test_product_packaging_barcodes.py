from io import BytesIO

from pypdf import PdfReader

from app.models import OrderOperationLine
from app.services.ymir_ingest import _replace_operation_lines
from app.services.packing_slips import generate_packing_slips_pdf
from test_api_workflow import _build_session
from test_thermal_packing_slip_design import reference_order


def printed(db, order):
    pdf = PdfReader(BytesIO(generate_packing_slips_pdf(db, [order.id], packing_slip_format="thermal_4x6")))
    assert all(tuple(p.mediabox) == (0, 0, 288, 432) for p in pdf.pages)
    return pdf, "\n".join(p.extract_text() for p in pdf.pages)


def test_relay_values_persist_replay_and_print_without_sku_substitution():
    with _build_session() as db:
        order = reference_order(db)
        row = {"id": "10", "product_ref": "woo:product:402778", "sku": "SKU002138", "name": "Nivea Pearl And Beauty 50ml", "quantity": 1, "unit_price": 9800, "barcode": "4005900376978", "alternate_barcodes": ["4005900940049", "0001234567890", "4005900940049"]}
        _replace_operation_lines(db, operation=order, line_items=[row])
        db.commit()
        old_payload = {k: v for k, v in row.items() if k not in {"barcode", "alternate_barcodes"}}
        _replace_operation_lines(db, operation=order, line_items=[old_payload])
        db.commit()
        line = db.query(OrderOperationLine).one()
        assert line.barcode == "4005900376978"
        assert line.alternate_barcodes == ["0001234567890", "4005900940049"]
        _, text = printed(db, order)
        for value in ["Barcode: 4005900376978", "Alternate barcodes:", "4005900940049", "0001234567890", "SKU SKU002138"]:
            assert value in text
        _replace_operation_lines(db, operation=order, line_items=[{**row, "barcode": "", "alternate_barcodes": []}])
        db.commit()
        _, text = printed(db, order)
        assert "Barcode: Unavailable" in text and "Barcode: SKU002138" not in text
        assert "4005900940049" not in text


def test_a_different_variant_does_not_inherit_saved_barcodes():
    with _build_session() as db:
        order = reference_order(db)
        first = {"id": "1", "product_ref": "woo:product:1", "sku": "A", "quantity": 1, "unit_price": 100, "barcode": "000123", "alternate_barcodes": ["000999"]}
        _replace_operation_lines(db, operation=order, line_items=[first])
        db.commit()
        second = {k: v for k, v in first.items() if k not in {"barcode", "alternate_barcodes"}}
        second["product_ref"] = "woo:product:2"
        _replace_operation_lines(db, operation=order, line_items=[second])
        db.commit()
        line = db.query(OrderOperationLine).one()
        assert line.barcode is None and line.alternate_barcodes is None


def test_long_multi_page_orders_keep_every_barcode_on_4x6_pages():
    with _build_session() as db:
        order = reference_order(db)
        lines = [
            {"id": str(n), "product_ref": f"woo:product:{n}", "sku": f"SKU-{n}", "name": f"Product {n} " + "long label " * 12,
             "quantity": 1, "unit_price": 100, "barcode": f"0000000{n:06}", "alternate_barcodes": [f"0000001{n:06}", f"0000002{n:06}"]}
            for n in range(20)
        ]
        _replace_operation_lines(db, operation=order, line_items=lines)
        db.commit()
        pdf, text = printed(db, order)
        assert len(pdf.pages) > 1
        for row in lines:
            for value in [row["barcode"], *row["alternate_barcodes"]]:
                assert value in text
