"""Render an unsaved synthetic label inside the deployed API image.

No database session, real order, print event, HTTP request or filesystem write.
This catches missing font assets that source-tree tests cannot catch.
"""
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
import re
from uuid import UUID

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
