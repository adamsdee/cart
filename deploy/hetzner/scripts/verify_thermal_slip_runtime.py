"""Render an unsaved synthetic label inside the deployed API image.

No database session, real order, print event, HTTP request or filesystem write.
This catches missing font assets that source-tree tests cannot catch.
"""
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
import re
from uuid import UUID

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.models import OrderOperation, OrderOperationLine
from app.services.packing_slips import THERMAL_4X6_PAGE_SIZE, _draw_order_thermal_4x6


operation = OrderOperation(
    id=UUID("00000000-0000-0000-0000-000000000000"),
    external_order_ref="RELEASE-RENDER-CHECK",
    customer_name_snapshot="Synthetic deployment check",
    customer_email="packing-slip@example.invalid",
    service_level_code="standard", route_code="standard_delivery",
    coverage_code="lagos_mainland", delivery_area_code="yaba",
    delivery_city="Lagos", delivery_country="NG",
    placed_at=datetime(2026, 10, 21, 10, tzinfo=UTC),
    currency_code="NGN", order_total_amount=Decimal("12300"),
    checkout_delivery_charge_amount=Decimal("2500"),
)
line = OrderOperationLine(
    product_name_snapshot="Synthetic product", sku="RELEASE-CHECK",
    quantity_ordered=1, unit_price_amount=Decimal("9800"), line_total_amount=Decimal("9800"),
)
buffer = BytesIO()
pdf = canvas.Canvas(buffer, pagesize=THERMAL_4X6_PAGE_SIZE)
_draw_order_thermal_4x6(pdf, operation, [line])
pdf.save()
content = buffer.getvalue()
assert content.startswith(b"%PDF-")
assert re.search(rb"/MediaBox\s*\[\s*0\s+0\s+288\s+432\s*\]", content)
assert b"/FontFile2" in content
for weight in (b"Regular", b"Medium", b"SemiBold", b"Bold"):
    assert b"JostRoman-" + weight in content
assert b"/orders/00000000-0000-0000-0000-000000000000" in content
print("ok: deployed 4x6 thermal PDF, four embedded Jost weights and protected order link; no business data changed")

# Qualify the new ordinary format with the installed renderer and assets too.
# The first check above retains the existing fixed-label contract unchanged.
operation.service_level_code = "same_day"
for use_a4 in (False, True):
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4 if use_a4 else THERMAL_4X6_PAGE_SIZE, pageCompression=0)
    lines = [OrderOperationLine(product_name_snapshot=f"Release product {index:02}",
        sku=f"RELEASE-A4-{index:02}", quantity_ordered=1,
        unit_price_amount=Decimal("100"), line_total_amount=Decimal("100"))
        for index in range(30)] if use_a4 else [line]
    _draw_order_thermal_4x6(pdf, operation, lines, a4=use_a4)
    pdf.save()
    content = buffer.getvalue()
    assert b"Same-Day" in content and b"Mainland" in content
    assert b"/orders/00000000-0000-0000-0000-000000000000" in content
    if use_a4:
        boxes = re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", content)
        assert len(boxes) > 1
        assert all(abs(float(width) - A4[0]) < .01 and abs(float(height) - A4[1]) < .01 for width, height in boxes)
        assert all(content.count(f"SKU RELEASE-A4-{index:02}".encode()) == 1 for index in range(30))
        rectangles = re.findall(rb"/Rect\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", content)
        assert any(float(rectangle[2]) > 400 for rectangle in rectangles)
print("ok: deployed A4 and 4x6 same-day labels, 30 products on A4 pages and scaled protected QR links; no business data changed")
