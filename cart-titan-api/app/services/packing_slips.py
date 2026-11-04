from __future__ import annotations

from io import BytesIO
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.units import inch, mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import OrderOperation, Provider
from app.repositories.operations import get_order_operation_context
from app.services.reference_geography import NIGERIA_REFERENCE_STATES
from app.services.service_levels import canonical_service_level_code


LETTER_PAGE_SIZE = letter
THERMAL_4X6_PAGE_SIZE = (4 * inch, 6 * inch)
PAGE_WIDTH, PAGE_HEIGHT = LETTER_PAGE_SIZE
PAGE_MARGIN_X = 13 * mm
PAGE_MARGIN_Y = 11 * mm
CONTENT_WIDTH = PAGE_WIDTH - (PAGE_MARGIN_X * 2)
CONTENT_HEIGHT = PAGE_HEIGHT - (PAGE_MARGIN_Y * 2)

TEXT_COLOR = HexColor("#111111")
MUTED_TEXT_COLOR = HexColor("#5a5a5a")
LIGHT_BORDER = HexColor("#d9d9d9")
LIGHT_FILL = HexColor("#f4f4f4")
HEADER_BLOCK_BORDER = HexColor("#111111")

LOGO_PATH = (
    Path(__file__).resolve().parent.parent
    / "assets"
    / "buybetter-logo.png"
)

OPS_ADDRESS_LINES = (
    "BuyBetter Operations",
    "16B Aliu Animashaun Avenue",
    "Lekki Phase 1, Lagos",
    "buybetter.ng",
)

PICKUP_ADDRESS_LINES = {
    "lekki": (
        "BuyBetter Lekki Store",
        "16B Aliu Animashaun Avenue",
        "Lekki Phase 1, Lagos",
        "Nigeria",
    ),
    "surulere": (
        "BuyBetter Surulere Store",
        "Surulere, Lagos",
        "Nigeria",
    ),
}

QR_INSTRUCTION_LINES = (
    "Scan to open",
    "this order in",
    "Cart Titan.",
)


def generate_packing_slips_pdf(
    db: Session,
    order_operation_ids: list[UUID],
    *,
    packing_slip_format: str = "letter",
) -> bytes:
    order_ids = [
        order_id
        for order_id in dict.fromkeys(order_operation_ids)
        if order_id
    ]

    if not order_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="at least one order is required",
        )

    contexts = []

    for order_id in order_ids:
        context = get_order_operation_context(db, order_id)

        if context is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="order operation not found",
            )

        contexts.append(context)

    buffer = BytesIO()
    page_size = _page_size_for_format(packing_slip_format)

    pdf = canvas.Canvas(
        buffer,
        pagesize=page_size,
    )

    pdf.setTitle("Cart Titan Packing Slips")
    pdf.setAuthor("BuyBetter Cart Titan")
    pdf.setSubject("Packing slips")

    for index, context in enumerate(contexts):
        checkout_choice = next((row for row in context.assignments if row.assigned_by == "woo_checkout"), None)
        provider = db.get(Provider, checkout_choice.provider_code) if checkout_choice else None
        delivery_label = f"Delivery · {provider.provider_name}" if provider else "Delivery"
        if packing_slip_format == "thermal_roll":
            # Measure with the same layout before creating the final page.
            measuring_pdf = canvas.Canvas(BytesIO(), pagesize=THERMAL_4X6_PAGE_SIZE)
            height = _draw_order_thermal_4x6(
                measuring_pdf, context.operation, context.lines, continuous=True, delivery_label=delivery_label,
            )
            if height > 3000 * mm:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="This order exceeds the printer's 3 metre continuous-roll limit. Use the paginated packing slip.",
                )
            pdf.setPageSize((THERMAL_4X6_PAGE_SIZE[0], height))
            _draw_order_thermal_4x6(
                pdf, context.operation, context.lines, continuous=True, page_height=height, delivery_label=delivery_label,
            )
        elif packing_slip_format in {"thermal_4x6", "a4"}:
            _draw_order_thermal_4x6(pdf, context.operation, context.lines, a4=packing_slip_format == "a4", delivery_label=delivery_label)
        else:
            _draw_order(pdf, context.operation, context.lines, delivery_label=delivery_label)

        if index < len(contexts) - 1:
            pdf.showPage()

    pdf.save()

    return buffer.getvalue()


def _page_size_for_format(
    packing_slip_format: str,
) -> tuple[float, float]:
    if packing_slip_format in {"thermal_4x6", "thermal_roll"}:
        return THERMAL_4X6_PAGE_SIZE
    if packing_slip_format == "a4":
        return A4
    return LETTER_PAGE_SIZE


def _draw_order(
    pdf: canvas.Canvas,
    operation: OrderOperation,
    lines,
    *,
    delivery_label: str = "Delivery",
) -> None:
    item_count = sum(
        int(line.quantity_ordered or 0)
        for line in lines
    )

    order_date = _format_date(
        _as_lagos_datetime(
            operation.placed_at
            or operation.created_at
        )
    )

    service_label = _service_label(
        operation.service_level_code,
        operation.route_code,
        coverage_code=operation.coverage_code,
        state_code=operation.state_code,
        pickup_location_code=operation.pickup_location_code,
        pickup_location_label=operation.pickup_location_label,
    )

    x = PAGE_MARGIN_X
    top = PAGE_HEIGHT - PAGE_MARGIN_Y

    # ---------------------------------------------------------
    # HEADER
    # ---------------------------------------------------------

    _draw_header(
        pdf,
        x=x,
        top=top,
        external_order_ref=operation.external_order_ref,
        order_date=order_date,
        service_label=service_label,
        item_count=item_count,
        qr_payload=_qr_payload_for_order(operation),
    )

    # ---------------------------------------------------------
    # ADDRESS + ORDER INFORMATION
    # ---------------------------------------------------------

    address_top = top - 38 * mm

    company_lines = _company_lines(operation)
    ship_to_lines = _ship_to_lines(operation)

    _draw_address_section(
        pdf,
        x=x,
        top=address_top,
        company_lines=company_lines,
        ship_to_lines=ship_to_lines,
        external_order_ref=operation.external_order_ref,
        order_date=order_date,
        service_label=service_label,
        item_count=item_count,
        qr_payload=_qr_payload_for_order(operation),
    )

    # ---------------------------------------------------------
    # ITEMS
    # ---------------------------------------------------------

    table_top = address_top - 59 * mm

    y = _draw_items_table_header(
        pdf,
        x=x,
        top=table_top,
    )

    row_height = 17 * mm
    bottom_limit = PAGE_MARGIN_Y + 56 * mm

    for row_index, line in enumerate(lines, start=1):
        if y - row_height < bottom_limit:
            pdf.showPage()

            y = _draw_items_table_header(
                pdf,
                x=x,
                top=PAGE_HEIGHT - PAGE_MARGIN_Y - 18 * mm,
            )

        _draw_item_row(
            pdf,
            x=x,
            top=y,
            line=line,
            currency_code=operation.currency_code,
            row_index=row_index,
        )

        y -= row_height

    # ---------------------------------------------------------
    # NOTES + TOTALS + FOOTER
    # ---------------------------------------------------------

    totals_top = max(
        min(
            y - 8 * mm,
            PAGE_MARGIN_Y + 93 * mm,
        ),
        PAGE_MARGIN_Y + 48 * mm,
    )

    _draw_bottom_section(
        pdf,
        x=x,
        top=totals_top,
        operation=operation,
        lines=lines,
        delivery_label=delivery_label,
    )


def _thermal_wrap(text: str, width: float, font: str, size: float) -> list[str]:
    """Wrap every character, including long email addresses and unbroken SKUs."""
    result: list[str] = []
    current = ""
    for word in str(text or "").split():
        candidate = f"{current} {word}" if current else word
        if stringWidth(candidate, font, size) <= width:
            current = candidate
            continue
        if current:
            result.append(current)
        current = ""
        for char in word:
            if current and stringWidth(current + char, font, size) > width:
                result.append(current)
                current = ""
            current += char
    if current:
        result.append(current)
    return result or [""]


def _draw_thermal_brand_mark(pdf: canvas.Canvas, *, page_height: float = 432) -> None:
    # Vector BB emblem from the approved reference, on a 54-unit artboard.
    pdf.saveState()
    pdf.translate(14.25, page_height - 14.25)
    pdf.scale(22.5 / 54, -22.5 / 54)
    pdf.setStrokeColor(HexColor("#000000"))
    pdf.setLineWidth(2)
    pdf.circle(27, 27, 25.5, stroke=1, fill=0)
    for x in (15, 33):
        path = pdf.beginPath()
        path.moveTo(x, 39)
        path.lineTo(x, 15)
        path.lineTo(x + 6, 15)
        path.curveTo(x + 12.67, 15, x + 12.67, 25, x + 6, 25)
        path.lineTo(x, 25)
        path.lineTo(x + 7, 25)
        path.curveTo(x + 16.33, 25, x + 16.33, 39, x + 7, 39)
        path.close()
        pdf.drawPath(path)
    pdf.restoreState()


def _draw_thermal_truck(pdf: canvas.Canvas, *, page_height: float = 432) -> None:
    pdf.saveState()
    pdf.translate(24, page_height - 60.75)
    pdf.scale(22.5 / 44, -22.5 / 44)
    pdf.setStrokeColor(HexColor("#ffffff"))
    pdf.setFillColor(HexColor("#000000"))
    pdf.setLineWidth(2.2)
    pdf.setLineJoin(1)
    pdf.rect(3, 11, 24, 20, stroke=1, fill=0)
    path = pdf.beginPath()
    path.moveTo(27, 17)
    path.lineTo(35, 17)
    path.lineTo(41, 24)
    path.lineTo(41, 31)
    path.lineTo(27, 31)
    path.close()
    pdf.drawPath(path)
    for x in (12, 34):
        pdf.circle(x, 33, 3.5, stroke=1, fill=1)
    pdf.restoreState()


def _draw_order_thermal_4x6(
    pdf: canvas.Canvas,
    operation: OrderOperation,
    lines,
    *,
    continuous: bool = False,
    page_height: float = 432,
    a4: bool = False,
    delivery_label: str = "Delivery",
) -> float:
    """The approved four-inch layout, on fixed labels or a continuous roll."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    fonts_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    for weight in ("Regular", "Medium", "SemiBold", "Bold"):
        name = f"Jost-{weight}"
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts_dir / f"{name}.ttf")))

    left, right = 14.168, 273.75
    black, muted, grey = HexColor("#000000"), HexColor("#555555"), HexColor("#999999")
    regular, semibold, bold = "Jost-Regular", "Jost-SemiBold", "Jost-Bold"
    qr_payload = _qr_payload_for_order(operation)
    order_date = _format_date(_as_lagos_datetime(operation.placed_at or operation.created_at))
    external_ref = _clean_text(operation.external_order_ref) or str(operation.id)
    service_label = _service_label(
        operation.service_level_code, operation.route_code,
        coverage_code=operation.coverage_code, state_code=operation.state_code,
        pickup_location_code=operation.pickup_location_code,
        pickup_location_label=operation.pickup_location_label,
    )
    pickup_address = _pickup_address_lines(operation)
    if pickup_address:
        # Pickup is sorted by its collection site, never a customer's older
        # delivery city/area retained on the commercial source order.
        area = _clean_text(operation.pickup_location_label) or service_label
    else:
        destination_state = _destination_state_name(operation)
        if destination_state:
            service_label = f"{destination_state} ({service_label.removesuffix(' Delivery')})"
        area = _title_case(operation.delivery_area_code or "") or _clean_text(operation.delivery_city) or "—"
    mode_size = 16 if stringWidth(service_label, bold, 16) <= 160 else 11
    full_mode_lines = _thermal_wrap(service_label, 160, bold, mode_size)
    full_area_lines = _thermal_wrap(area, 46, semibold, 9.495)
    mode_lines = full_mode_lines[:3]
    area_lines = full_area_lines[:3]
    if len(full_mode_lines) > 3:
        mode_lines[-1] = _ellipsize_text(mode_lines[-1], max_width=160, font_name=bold, font_size=mode_size, force=True)
    if len(full_area_lines) > 3:
        area_lines[-1] = _ellipsize_text(area_lines[-1], max_width=46, font_name=semibold, font_size=9.495, force=True)
    item_count = sum(int(line.quantity_ordered or 0) for line in lines)
    page_number = 1

    def text(value, x, baseline, size=7.5, font=regular, color=black, align="left", width=None, tracking=0):
        value = str(value)
        if width:
            measured = stringWidth(value, font, size)
            if measured > width:
                size *= width / measured
        pdf.setFillColor(color)
        obj = pdf.beginText()
        obj.setFont(font, size)
        obj.setCharSpace(tracking)
        measured = stringWidth(value, font, size) + max(0, len(value) - 1) * tracking
        if align == "right":
            x -= measured
        elif align == "center":
            x -= measured / 2
        obj.setTextOrigin(x, page_height - baseline)
        obj.textOut(value)
        pdf.drawText(obj)

    def rule(top, color=black):
        pdf.setFillColor(color)
        pdf.rect(14.25, page_height - top - .75, 259.5, .75, stroke=0, fill=1)

    def footer(top=396):
        rule(top)
        text("Thank you for shopping with BuyBetter!", left, top + 12, 6, semibold)
        text("Questions? Contact our customer support.", left, top + 20.25, 6, color=muted)
        text("100% authentic", right, top + 12, 6, color=muted, align="right")
        text("Skincare experts", right, top + 20.25, 6, color=muted, align="right")

    def header():
        if a4:
            # Reuse the approved 4x6 design at a readable scale on each A4 page.
            # showPage resets the canvas transform, so apply it for continuations too.
            margin = 11 * mm
            scale = min((A4[0] - 2 * margin) / 288, (A4[1] - 2 * margin) / 432)
            pdf.translate((A4[0] - 288 * scale) / 2, (A4[1] - 432 * scale) / 2)
            pdf.scale(scale, scale)
        _draw_thermal_brand_mark(pdf, page_height=page_height)
        text("BuyBetter", 42.328, 30, 15, "Jost-Medium", tracking=-.225)
        text("PACKING SLIP", right, 24, 9.495, bold, align="right", tracking=1.125)
        rule(43.5)
        if page_number > 1:
            # Continuations reserve space for every item rather than repeating
            # a potentially tall address/banner on each label.
            text(service_label, left, 60, 9, bold, width=190)
            text(area, left, 74, 7.5, width=190)
            text(f"Continued · {page_number}", left, 88, 6, color=muted)
            _draw_qr(pdf, qr_payload, 224, page_height - 99, 49)
            pdf.linkURL(qr_payload, (224, page_height - 99, 273, page_height - 50), relative=1)
            text(f"#{external_ref}", 273, 107, 6.5, semibold, align="right", width=49)
            pdf.linkURL(qr_payload, (224, page_height - 110, 273, page_height - 100), relative=1)
            footer()
            return 0
        # Bound the banner; unusually long labels are also printed in full
        # with the address below, where they can continue onto another page.
        banner_height = max(38.25, 20 + len(mode_lines) * 13, 19 + len(area_lines) * 10)
        pdf.setFillColor(black)
        pdf.roundRect(14.25, page_height - 53.25 - banner_height, 259.5, banner_height, 4.25, stroke=0, fill=1)
        _draw_thermal_truck(pdf, page_height=page_height)
        text("Delivery mode", 53.66, 66, 6, color=HexColor("#ffffff"))
        for i, value in enumerate(mode_lines):
            text(value, 53.66, 81 + i * 13, mode_size, bold, HexColor("#ffffff"))
        text("Area", 263.92, 68.25, 6, color=HexColor("#ffffff"), align="right")
        for i, value in enumerate(area_lines):
            text(value, 263.92, 78.75 + i * 10, 9.495, semibold, HexColor("#ffffff"), align="right")
        if not continuous:
            footer()
        return banner_height - 38.25

    def next_page():
        nonlocal page_number
        pdf.showPage()
        page_number += 1
        return header()

    extra = header()
    qr_top = 102 + extra
    # A real protected URL replaces the decorative example QR in the reference.
    _draw_qr(pdf, qr_payload, 214.312, page_height - qr_top - 59.438, 59.438)
    pdf.linkURL(qr_payload, (214.312, page_height - qr_top - 59.438, right, page_height - qr_top), relative=1)
    text(f"#{external_ref}", right, 168 + extra, 7.5, semibold, align="right", width=64)
    pdf.linkURL(qr_payload, (right - 64, page_height - 171 - extra, right, page_height - 162 - extra), relative=1)
    text("Date", 214.312, 181.5 + extra, 6, color=muted)
    text(order_date, 233.074, 181.5 + extra, 6, semibold, width=40.676)
    text("Items", 214.312, 190.5 + extra, 6, color=muted)
    text(item_count, 233.074, 190.5 + extra, 6, semibold)
    text("Ship to", left, 108 + extra, 6.495, semibold, muted)

    # The source customer identifier is not necessarily an email address.
    email = _clean_text(operation.customer_email)
    if not email and "@" in (operation.customer_ref or ""):
        email = _clean_text(operation.customer_ref)
    address = pickup_address or _delivery_address_lines(operation)
    if not pickup_address and len(address) > 1 and operation.delivery_country:
        address = [*address[:-2], f"{address[-2]}, {address[-1]}"]
    fields = [(operation.customer_name_snapshot or "Customer", bold, 10.995, 12.75)]
    if operation.customer_phone:
        fields.append((operation.customer_phone, semibold, 7.995, 10.5))
    if email:
        fields.append((email, regular, 7.995, 9.75))
    fields.extend((value, regular, 7.995, 10.5) for value in address)
    if len(full_mode_lines) > 3:
        fields.append((f"Delivery mode: {service_label}", regular, 7.995, 10.5))
    if len(full_area_lines) > 3 and not pickup_address:
        fields.append((f"Area: {area}", regular, 7.995, 10.5))
    y = 122.25 + extra
    for value, font, size, leading in fields:
        for wrapped in _thermal_wrap(value, 190.5, font, size):
            if not continuous and y > 375:
                extra = next_page()
                text("Ship to · continued", left, 108 + extra, 6.495, semibold, muted)
                y = 122.25 + extra
            text(wrapped, left, y, size, font)
            y += leading
    y += 4.5
    sender = ", ".join(_company_lines(operation)[:-1]) + " · " + _company_lines(operation)[-1]
    sender_lines = _thermal_wrap("From " + sender, 190.5, regular, 6.495)
    for index, value in enumerate(sender_lines):
        if not continuous and y > 375:
            extra = next_page()
            y = 116 + extra
        if index == 0:
            text("From", left, y, 6.495, semibold)
            text(value[4:], 28.957, y, 6.495, color=muted)
        else:
            text(value, left, y, 6.495, color=muted)
        y += 9
    y = max(y + 1.5, 200.25 + extra)

    def table_header(top):
        rule(top, grey)
        baseline = top + 18
        text("#", 16.992, baseline, 6, semibold, muted)
        text("Item", 31.16, baseline, 6, semibold, muted)
        text("Qty", 190.49, baseline, 6, semibold, muted, align="center")
        text("Total", 270.926, baseline, 6, semibold, muted, align="right")
        rule(top + 23.25)
        return top + 36

    if not continuous and y > 330:
        y = 110 + next_page()
    y = table_header(y)
    for index, line in enumerate(lines, 1):
        name = _clean_text(line.product_name_snapshot) or "Unnamed item"
        variant = _clean_text(line.variant_name_snapshot)
        if variant:
            name += f" · {variant}"
        name_lines = _thermal_wrap(name, 146, semibold, 7.5)
        qty = int(line.quantity_ordered or 0)
        line_total = line.line_total_amount or 0
        unit_price = line_total / qty if qty else (line.unit_price_amount or 0)
        detail = f"SKU {line.sku or '—'} · {_format_currency(unit_price, operation.currency_code)} each"
        detail_lines = _thermal_wrap(detail, 146, regular, 6)
        primary = _clean_text(getattr(line, "barcode", None))
        detail_lines += _thermal_wrap(f"Barcode: {primary or 'Unavailable'}", 146, regular, 6)
        alternates = getattr(line, "alternate_barcodes", None) or []
        if alternates:
            detail_lines += _thermal_wrap("Alternate barcodes: " + ", ".join(alternates), 146, regular, 6)
        height = len(name_lines) * 9.75 + len(detail_lines) * 8.25 + 10.5
        if not continuous and y + height > 388:
            y = table_header(110 + next_page())
        text(index, 16.992, y, 7.5, width=11)
        text(qty, 190.49, y, 7.5, align="center", width=18)
        text(_format_currency(line_total, operation.currency_code), 270.926, y, 7.5, align="right", width=68)
        for part, values in enumerate((name_lines, detail_lines)):
            if part:
                y -= 1.5
            for value in values:
                if not continuous and y > 375:
                    y = table_header(110 + next_page())
                    text(f"Item {index} · continued", 31.16, y, 7.5, semibold)
                    y += 12
                text(value, 31.16, y, 6 if part else 7.5, regular if part else semibold, muted if part else black)
                y += 8.25 if part else 9.75
        rule(y, grey)
        y += 12

    # Totals are the order's saved commercial values, not sample amounts.
    if not continuous and y > 326:
        next_page()
    subtotal = sum(line.line_total_amount or 0 for line in lines)
    delivery = operation.checkout_delivery_charge_amount or 0
    total = operation.order_total_amount
    if total is None:
        total = subtotal + delivery
    totals_top = max(340.5, y + 14.5) if continuous else 340.5
    text("Subtotal", 126.434, totals_top)
    text(_format_currency(subtotal, operation.currency_code), right, totals_top, align="right", width=105)
    delivery_amount = _format_currency(delivery, operation.currency_code)
    amount_width = min(105, stringWidth(delivery_amount, regular, 7.5))
    text(delivery_label, 126.434, totals_top + 12, width=right - amount_width - 8 - 126.434)
    text(delivery_amount, right, totals_top + 12, align="right", width=105)
    pdf.setStrokeColor(black)
    pdf.setLineWidth(.75)
    pdf.roundRect(127.125, page_height - totals_top - 46.125, 146.25, 25.5, 2.8, stroke=1, fill=0)
    text("Total", 134.262, totals_top + 36.75, 9.997, bold)
    text(_format_currency(total, operation.currency_code), 265.926, totals_top + 36.75, 11.497, bold, align="right", width=104)

    if continuous:
        footer(page_height - 36)
    return totals_top + 91.5


def _draw_header(
    pdf: canvas.Canvas,
    *,
    x: float,
    top: float,
    external_order_ref: str,
    order_date: str,
    service_label: str,
    item_count: int,
    qr_payload: str,
) -> None:
    logo_w = 70 * mm
    logo_h = 23 * mm

    _draw_logo(
        pdf,
        x,
        top - 23 * mm,
        logo_w,
        logo_h,
    )

    pdf.setFillColor(TEXT_COLOR)
    title_right = x + CONTENT_WIDTH

    pdf.setFont("Helvetica-Bold", 20)

    pdf.drawRightString(
        title_right,
        top - 10 * mm,
        "PACKING SLIP",
    )

    pdf.setFont("Helvetica-Bold", 12)

    pdf.drawRightString(
        title_right,
        top - 17.5 * mm,
        f"Order #{external_order_ref}",
    )

    pdf.setStrokeColor(HEADER_BLOCK_BORDER)
    pdf.setLineWidth(0.8)

    pdf.line(
        x,
        top - 26 * mm,
        x + CONTENT_WIDTH,
        top - 26 * mm,
    )


def _draw_address_section(
    pdf: canvas.Canvas,
    *,
    x: float,
    top: float,
    company_lines: list[str],
    ship_to_lines: list[str],
    external_order_ref: str,
    order_date: str,
    service_label: str,
    item_count: int,
    qr_payload: str,
) -> None:
    left_w = 54 * mm
    mid_w = 61 * mm
    gap = 8 * mm

    left_x = x
    mid_x = left_x + left_w + gap
    right_x = mid_x + mid_w + gap

    right_w = x + CONTENT_WIDTH - right_x

    # Vertical column separators
    divider_top = top + 1 * mm
    divider_bottom = top - 51 * mm

    pdf.setStrokeColor(LIGHT_BORDER)
    pdf.setLineWidth(0.6)

    pdf.line(
        mid_x - (gap / 2),
        divider_top,
        mid_x - (gap / 2),
        divider_bottom,
    )

    pdf.line(
        right_x - (gap / 2),
        divider_top,
        right_x - (gap / 2),
        divider_bottom,
    )

    # ---------------------------------------------------------
    # COLUMN TITLES
    # ---------------------------------------------------------

    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 11)

    pdf.drawString(
        left_x,
        top,
        "From",
    )

    pdf.drawString(
        mid_x,
        top,
        "Ship To",
    )

    # ---------------------------------------------------------
    # FROM
    # ---------------------------------------------------------

    _draw_text_lines(
        pdf,
        company_lines,
        x=left_x,
        top=top - 6.5 * mm,
        max_width=left_w,
        first_font_name="Helvetica-Bold",
        first_font_size=9.8,
        rest_font_name="Helvetica",
        rest_font_size=9.6,
        leading=10.2,
    )

    # ---------------------------------------------------------
    # SHIP TO
    # ---------------------------------------------------------

    _draw_text_lines(
        pdf,
        ship_to_lines,
        x=mid_x,
        top=top - 6.5 * mm,
        max_width=mid_w,
        first_font_name="Helvetica-Bold",
        first_font_size=9.8,
        rest_font_name="Helvetica",
        rest_font_size=9.6,
        leading=10.2,
    )

    # ---------------------------------------------------------
    # ORDER DETAILS
    # ---------------------------------------------------------

    details = [
        ("Order ID:", f"#{external_order_ref}"),
        ("Order Date:", order_date or "—"),
        ("Mode:", service_label),
        ("Items:", str(item_count)),
    ]

    label_x = right_x
    value_x = right_x + 23 * mm

    for index, (label, value) in enumerate(details):
        row_y = top - (index * 11)

        pdf.setFillColor(TEXT_COLOR)
        pdf.setFont("Helvetica-Bold", 9.7)

        pdf.drawString(
            label_x,
            row_y,
            label,
        )

        _draw_fit_text(
            pdf,
            value,
            x=value_x,
            y=row_y,
            max_width=max(
                right_w - 23 * mm,
                18 * mm,
            ),
            font_name=(
                "Helvetica-Bold"
                if index == 0
                else "Helvetica"
            ),
            font_size=9.7,
            min_font_size=7,
        )

    # ---------------------------------------------------------
    # QR
    # ---------------------------------------------------------

    qr_size = 27 * mm
    qr_x = right_x
    qr_y = top - 49 * mm

    _draw_qr(
        pdf,
        qr_payload,
        qr_x,
        qr_y,
        qr_size,
    )

    _draw_fit_text(pdf, f"#{external_order_ref}", x=qr_x, y=qr_y - 3 * mm,
        max_width=right_w, font_name="Helvetica-Bold", font_size=9.2, min_font_size=7)

    _draw_text_lines(
        pdf,
        list(QR_INSTRUCTION_LINES),
        x=qr_x + qr_size + 5 * mm,
        top=top - 33 * mm,
        max_width=max(
            right_w - qr_size - 5 * mm,
            18 * mm,
        ),
        first_font_name="Helvetica",
        first_font_size=9.2,
        rest_font_name="Helvetica",
        rest_font_size=9.2,
        leading=11,
    )

    # Bottom divider
    pdf.setStrokeColor(HEADER_BLOCK_BORDER)
    pdf.setLineWidth(0.8)

    pdf.line(
        x,
        top - 53 * mm,
        x + CONTENT_WIDTH,
        top - 53 * mm,
    )


def _draw_items_table_header(
    pdf: canvas.Canvas,
    *,
    x: float,
    top: float,
) -> float:
    left = x
    right = x + CONTENT_WIDTH

    header_h = 10.5 * mm

    pdf.setFillColor(LIGHT_FILL)

    pdf.rect(
        left,
        top - header_h,
        CONTENT_WIDTH,
        header_h,
        stroke=0,
        fill=1,
    )

    col_num = left + 4 * mm
    col_item = left + 14 * mm
    col_sku = left + 83 * mm
    col_qty = left + 121 * mm
    col_price = left + 147 * mm
    col_total = right - 2 * mm

    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 9.3)

    pdf.drawString(
        col_num,
        top - 7 * mm,
        "#",
    )

    pdf.drawString(
        col_item,
        top - 7 * mm,
        "Item",
    )

    pdf.drawString(
        col_sku,
        top - 7 * mm,
        "SKU",
    )

    pdf.drawCentredString(
        col_qty,
        top - 7 * mm,
        "Qty",
    )

    pdf.drawRightString(
        col_price,
        top - 7 * mm,
        "Unit Price",
    )

    pdf.drawRightString(
        col_total,
        top - 7 * mm,
        "Total",
    )

    return top - header_h


def _draw_item_row(
    pdf: canvas.Canvas,
    *,
    x: float,
    top: float,
    line,
    currency_code: str | None,
    row_index: int | None = None,
) -> None:
    left = x
    right = x + CONTENT_WIDTH

    col_num = left + 4 * mm
    col_item = left + 14 * mm
    col_sku = left + 83 * mm
    col_qty = left + 121 * mm
    col_price = left + 147 * mm
    col_total = right - 2 * mm
    row_text_y = top - 8 * mm

    qty = int(line.quantity_ordered or 0)

    line_total = float(
        line.line_total_amount or 0
    )

    unit_price = (
        line_total / qty
        if qty
        else line_total
    )

    # ---------------------------------------------------------
    # ROW NUMBER
    # ---------------------------------------------------------

    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica", 9.3)

    pdf.drawString(
        col_num,
        row_text_y,
        str(row_index or ""),
    )

    # ---------------------------------------------------------
    # PRODUCT NAME
    # ---------------------------------------------------------

    name_width = max(
        col_sku - col_item - 7 * mm,
        45 * mm,
    )

    name_lines = _wrap_text(
        line.product_name_snapshot or "Unnamed item",
        max_width=name_width,
        font_name="Helvetica-Bold",
        font_size=9.4,
        max_lines=2,
    )

    pdf.setFont("Helvetica-Bold", 9.4)

    for index, text in enumerate(name_lines):
        pdf.drawString(
            col_item,
            row_text_y - (index * 9),
            text,
        )

    # ---------------------------------------------------------
    # SKU
    # ---------------------------------------------------------

    pdf.setFillColor(MUTED_TEXT_COLOR)
    pdf.setFont("Helvetica", 9)

    if line.sku:
        _draw_fit_text(
            pdf,
            str(line.sku),
            x=col_sku,
            y=row_text_y,
            max_width=31 * mm,
            font_name="Helvetica",
            font_size=9,
        )

    # ---------------------------------------------------------
    # NUMBERS
    # ---------------------------------------------------------

    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica", 9.4)

    pdf.drawCentredString(
        col_qty,
        row_text_y,
        str(qty),
    )

    pdf.drawRightString(
        col_price,
        row_text_y,
        _format_currency(
            unit_price,
            currency_code,
        ),
    )

    pdf.drawRightString(
        col_total,
        row_text_y,
        _format_currency(
            line_total,
            currency_code,
        ),
    )

    # Row divider
    pdf.setStrokeColor(LIGHT_BORDER)
    pdf.setLineWidth(0.5)

    pdf.line(
        left,
        top - 16 * mm,
        right,
        top - 16 * mm,
    )


def _draw_bottom_section(
    pdf: canvas.Canvas,
    *,
    x: float,
    top: float,
    operation: OrderOperation,
    lines,
    delivery_label: str = "Delivery",
) -> None:
    subtotal = float(
        sum(
            float(line.line_total_amount or 0)
            for line in lines
        )
    )

    delivery = float(
        operation.checkout_delivery_charge_amount or 0
    )

    total = float(
        operation.order_total_amount
        or subtotal + delivery
    )

    # Top divider
    pdf.setStrokeColor(LIGHT_BORDER)
    pdf.setLineWidth(0.6)

    pdf.line(
        x,
        top + 5 * mm,
        x + CONTENT_WIDTH,
        top + 5 * mm,
    )

    notes_w = 108 * mm

    divider_x = (
        x
        + notes_w
        + 8 * mm
    )

    totals_left = divider_x + 10 * mm
    totals_right = x + CONTENT_WIDTH

    # ---------------------------------------------------------
    # NOTES
    # ---------------------------------------------------------

    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 10.5)

    pdf.drawString(
        x,
        top - 5 * mm,
        "Notes",
    )

    pdf.setFont("Helvetica", 9.5)

    pdf.drawString(
        x,
        top - 12 * mm,
        "Thank you for shopping with BuyBetter!",
    )

    pdf.drawString(
        x,
        top - 17.5 * mm,
        "For any enquiries, please contact our customer support.",
    )

    # Vertical divider
    pdf.setStrokeColor(LIGHT_BORDER)

    pdf.line(
        divider_x,
        top,
        divider_x,
        top - 38 * mm,
    )

    # ---------------------------------------------------------
    # TOTALS
    # ---------------------------------------------------------

    label_x = totals_left
    value_right = totals_right - 2 * mm

    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica", 10)

    pdf.drawString(
        label_x,
        top - 4 * mm,
        "Subtotal:",
    )

    pdf.drawRightString(
        value_right,
        top - 4 * mm,
        _format_currency(
            subtotal,
            operation.currency_code,
        ),
    )

    _draw_fit_text(pdf, f"{delivery_label}:", x=label_x, y=top - 10 * mm,
        max_width=max(40, value_right - label_x - stringWidth(_format_currency(delivery, operation.currency_code), "Helvetica", 10) - 8),
        font_name="Helvetica", font_size=10, min_font_size=7)

    pdf.drawRightString(
        value_right,
        top - 10 * mm,
        _format_currency(
            delivery,
            operation.currency_code,
        ),
    )

    # Total separator
    pdf.setStrokeColor(HEADER_BLOCK_BORDER)
    pdf.setLineWidth(0.6)

    pdf.line(
        totals_left,
        top - 15 * mm,
        totals_right,
        top - 15 * mm,
    )

    pdf.setFont("Helvetica-Bold", 12.6)

    pdf.drawString(
        label_x,
        top - 23.5 * mm,
        "Total:",
    )

    pdf.drawRightString(
        value_right,
        top - 23.5 * mm,
        _format_currency(
            total,
            operation.currency_code,
        ),
    )

    # ---------------------------------------------------------
    # FOOTER
    # ---------------------------------------------------------

    footer_y = PAGE_MARGIN_Y + 14 * mm

    pdf.setStrokeColor(HEADER_BLOCK_BORDER)
    pdf.setLineWidth(0.8)

    pdf.line(
        x,
        footer_y + 21 * mm,
        x + CONTENT_WIDTH,
        footer_y + 21 * mm,
    )

    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 7.9)

    benefit_y = footer_y + 8 * mm
    icon_y = benefit_y - 3.2 * mm
    first_x = x + 7 * mm
    second_x = x + CONTENT_WIDTH * 0.37
    third_x = x + CONTENT_WIDTH * 0.69

    _draw_box_icon(pdf, first_x, icon_y, 8.5 * mm)
    _draw_footer_benefit_text(
        pdf,
        first_x + 16 * mm,
        benefit_y + 1.5 * mm,
        "100% Authentic",
        "Beauty Products",
    )

    _draw_truck_icon(pdf, second_x, icon_y, 9.5 * mm)
    _draw_footer_benefit_text(
        pdf,
        second_x + 17 * mm,
        benefit_y + 1.5 * mm,
        "Fast & Reliable",
        "Delivery",
    )

    _draw_heart_icon(pdf, third_x, icon_y, 9 * mm)
    _draw_footer_benefit_text(
        pdf,
        third_x + 15 * mm,
        benefit_y + 1.5 * mm,
        "Skincare Experts",
        "You Can Trust",
    )


def _draw_footer_benefit_text(
    pdf: canvas.Canvas,
    x: float,
    top: float,
    line_1: str,
    line_2: str,
) -> None:
    pdf.drawString(
        x,
        top,
        line_1,
    )
    pdf.drawString(
        x,
        top - 5 * mm,
        line_2,
    )


def _draw_box_icon(pdf: canvas.Canvas, x: float, y: float, size: float) -> None:
    pdf.setStrokeColor(TEXT_COLOR)
    pdf.setLineWidth(1.1)
    top = y + size
    mid_x = x + size / 2
    pdf.line(x, y + size * 0.25, x, top - size * 0.2)
    pdf.line(x + size, y + size * 0.25, x + size, top - size * 0.2)
    pdf.line(x, y + size * 0.25, mid_x, y)
    pdf.line(x + size, y + size * 0.25, mid_x, y)
    pdf.line(x, top - size * 0.2, mid_x, top)
    pdf.line(x + size, top - size * 0.2, mid_x, top)
    pdf.line(mid_x, y, mid_x, top * 0 + y + size * 0.53)


def _draw_truck_icon(pdf: canvas.Canvas, x: float, y: float, size: float) -> None:
    pdf.setStrokeColor(TEXT_COLOR)
    pdf.setLineWidth(1.1)
    body_h = size * 0.5
    pdf.rect(x, y + size * 0.24, size * 0.62, body_h, stroke=1, fill=0)
    pdf.line(x + size * 0.62, y + size * 0.24, x + size * 0.84, y + size * 0.24)
    pdf.line(x + size * 0.62, y + size * 0.74, x + size * 0.76, y + size * 0.74)
    pdf.line(x + size * 0.76, y + size * 0.74, x + size * 0.92, y + size * 0.52)
    pdf.line(x + size * 0.92, y + size * 0.52, x + size * 0.92, y + size * 0.24)
    pdf.circle(x + size * 0.22, y + size * 0.18, size * 0.09, stroke=1, fill=0)
    pdf.circle(x + size * 0.75, y + size * 0.18, size * 0.09, stroke=1, fill=0)


def _draw_heart_icon(pdf: canvas.Canvas, x: float, y: float, size: float) -> None:
    pdf.setStrokeColor(TEXT_COLOR)
    pdf.setLineWidth(1.1)
    pdf.bezier(
        x + size * 0.5,
        y + size * 0.16,
        x - size * 0.1,
        y + size * 0.55,
        x + size * 0.05,
        y + size,
        x + size * 0.5,
        y + size * 0.78,
    )
    pdf.bezier(
        x + size * 0.5,
        y + size * 0.16,
        x + size * 1.1,
        y + size * 0.55,
        x + size * 0.95,
        y + size,
        x + size * 0.5,
        y + size * 0.78,
    )


def _draw_qr(
    pdf: canvas.Canvas,
    payload: str,
    x: float,
    y: float,
    size: float,
) -> None:
    qr = QrCodeWidget(payload)

    bounds = qr.getBounds()

    width = bounds[2] - bounds[0]
    height = bounds[3] - bounds[1]

    scale = min(
        size / width,
        size / height,
    )

    drawing = Drawing(
        size,
        size,
        transform=[
            scale,
            0,
            0,
            scale,
            0,
            0,
        ],
    )

    drawing.add(qr)

    renderPDF.draw(
        drawing,
        pdf,
        x,
        y,
    )


def _qr_payload_for_order(
    operation: OrderOperation,
    *,
    app_base_url: str | None = None,
) -> str:
    base_url = _clean_text(app_base_url) or _clean_text(get_settings().app_base_url) or "https://orders.buybetter.ng"
    return f"{base_url.rstrip('/')}/orders/{operation.id}"


def _draw_logo(
    pdf: canvas.Canvas,
    x: float,
    y: float,
    width: float,
    height: float,
) -> None:
    if not LOGO_PATH.exists():
        return

    logo = ImageReader(str(LOGO_PATH))

    image_width, image_height = logo.getSize()

    if not image_width or not image_height:
        return

    scale = min(
        width / image_width,
        height / image_height,
    )

    draw_w = image_width * scale
    draw_h = image_height * scale

    draw_x = x + ((width - draw_w) / 2)
    draw_y = y + ((height - draw_h) / 2)

    pdf.drawImage(
        logo,
        draw_x,
        draw_y,
        width=draw_w,
        height=draw_h,
        preserveAspectRatio=True,
        mask="auto",
    )


def _company_lines(
    operation: OrderOperation,
) -> list[str]:
    return list(OPS_ADDRESS_LINES)


def _ship_to_lines(
    operation: OrderOperation,
) -> list[str]:
    address_lines = _pickup_address_lines(
        operation
    ) or _delivery_address_lines(
        operation
    )

    lines = [
        operation.customer_name_snapshot
        or "Customer",
        operation.customer_phone
        or None,
        operation.customer_ref
        or None,
        *address_lines,
    ]

    return [
        line
        for line in lines
        if line
    ]


def _pickup_address_lines(
    operation: OrderOperation,
) -> list[str]:
    service_level = canonical_service_level_code(
        operation.service_level_code
    )
    haystack = " ".join(
        str(value or "")
        .strip()
        .lower()
        for value in (
            operation.route_code,
            operation.pickup_location_code,
            operation.pickup_location_label,
        )
    )

    if (
        service_level
        not in {
            "pickup",
            "locker",
        }
        and "pickup" not in haystack
        and "locker" not in haystack
    ):
        return []

    if "surulere" in haystack:
        return list(PICKUP_ADDRESS_LINES["surulere"])

    if "lekki" in haystack:
        return list(PICKUP_ADDRESS_LINES["lekki"])

    label = _clean_text(
        operation.pickup_location_label
    )
    return [label] if label else []


def _destination_state_name(operation: OrderOperation) -> str | None:
    state = _clean_text(operation.delivery_state) or _clean_text(operation.state_code)
    if not state or (operation.delivery_country or "NG").strip().lower() not in {"ng", "nigeria"}:
        return state
    code = state.upper().removeprefix("NG-")
    for reference in NIGERIA_REFERENCE_STATES:
        if code == reference["state_code"] or state.casefold() == reference["state_name"].casefold():
            return reference["state_name"]
    return state


def _delivery_address_lines(
    operation: OrderOperation,
) -> list[str]:
    lines = [
        _clean_text(
            operation.delivery_address_line_1
        ),
        _clean_text(
            operation.delivery_address_line_2
        ),
    ]

    city_state_postcode = ", ".join(
        value
        for value in [
            _clean_text(
                operation.delivery_city
            ),
            _destination_state_name(operation),
        ]
        if value
    )

    postcode = _clean_text(
        operation.delivery_postcode
    )

    if postcode:
        city_state_postcode = (
            f"{city_state_postcode} {postcode}"
            .strip()
        )

    lines.extend(
        [
            city_state_postcode,
            _clean_text(
                operation.delivery_country
            ),
        ]
    )

    return [
        line
        for line in lines
        if line
    ]


def _clean_text(
    value: str | None,
) -> str | None:
    if value is None:
        return None

    cleaned = " ".join(
        str(value).split()
    )

    return cleaned or None


def _title_case(
    value: str,
) -> str:
    return (
        value
        .replace("_", " ")
        .replace("-", " ")
        .title()
    )


def _format_date(value) -> str:
    if value is None:
        return ""

    return value.strftime(
        "%d/%m/%Y"
    )


def _as_lagos_datetime(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return (
            value
            .replace(tzinfo=ZoneInfo("UTC"))
            .astimezone(ZoneInfo("Africa/Lagos"))
        )
    return value.astimezone(
        ZoneInfo("Africa/Lagos")
    )


def _service_label(
    service_level_code: str | None,
    route_code: str | None,
    *,
    coverage_code: str | None = None,
    state_code: str | None = None,
    pickup_location_code: str | None = None,
    pickup_location_label: str | None = None,
) -> str:
    normalized_service_level = (
        canonical_service_level_code(
            service_level_code
        )
    )

    route_text = (
        route_code or ""
    ).lower()

    pickup_text = " ".join(
        str(value or "")
        .strip()
        .lower()
        for value in (
            pickup_location_code,
            pickup_location_label,
            route_code,
        )
    )

    if normalized_service_level in {
        "pickup",
        "locker",
    }:
        return _pickup_service_label(
            normalized_service_level,
            pickup_text,
            pickup_location_label,
        )

    if (
        "pickup" in route_text
        or "locker" in route_text
    ):
        return _pickup_service_label(
            (
                "locker"
                if "locker" in route_text
                else "pickup"
            ),
            pickup_text,
            pickup_location_label,
        )

    zone_label = _delivery_zone_label(
        coverage_code,
        route_code,
        state_code,
    )

    if normalized_service_level == "same_day":
        return f"Same-Day · {zone_label} Delivery" if zone_label else "Same-Day Delivery"

    if zone_label:
        return f"{zone_label} Delivery"
    if normalized_service_level == "extended":
        return "Extended Delivery"
    if normalized_service_level == "standard":
        return "Standard Delivery"

    return "Delivery"


def _delivery_zone_label(
    coverage_code: str | None,
    route_code: str | None,
    state_code: str | None,
) -> str | None:
    haystack = " ".join(
        str(value or "")
        .strip()
        .lower()
        for value in (
            coverage_code,
            route_code,
        )
    )

    if "mainland" in haystack:
        return "Mainland"

    if "island" in haystack:
        return "Island"

    normalized_coverage = (
        str(coverage_code or "")
        .strip()
        .lower()
    )

    if (
        normalized_coverage
        in {
            "interstate",
            "international",
        }
        or "interstate" in haystack
        or "international" in haystack
    ):
        return "Interstate"

    normalized_state = (
        str(state_code or "")
        .strip()
        .lower()
    )

    if (
        normalized_state
        and normalized_state
        not in {
            "la",
            "lagos",
            "ng-la",
        }
    ):
        return "Interstate"

    return None


def _pickup_service_label(
    service_level_code: str | None,
    haystack: str,
    pickup_location_label: str | None,
) -> str:
    if service_level_code == "locker":
        if (
            "fez" in haystack
            or "abuja" in haystack
        ):
            label = str(
                pickup_location_label or ""
            ).strip()

            return (
                f"FEZ Locker - {label}"
                if (
                    label
                    and "fez locker"
                    not in label.lower()
                )
                else label
                or "FEZ Locker"
            )

        if "lekki" in haystack:
            return "Lekki Smart Locker"

        return (
            str(
                pickup_location_label
                or ""
            ).strip()
            or "Locker Pickup"
        )

    if "surulere" in haystack:
        return "Surulere Store Pickup"

    if "lekki" in haystack:
        return "Lekki Store Pickup"

    return (
        str(
            pickup_location_label
            or ""
        ).strip()
        or "Pickup"
    )


def _format_currency(
    value: float,
    currency_code: str | None,
) -> str:
    code = (
        currency_code or "NGN"
    ).upper()

    prefix = {
        "NGN": "NGN",
        "USD": "$",
        "GBP": "GBP",
        "EUR": "EUR",
    }.get(
        code,
        code,
    )

    return (
        f"{prefix} "
        f"{value:,.2f}"
    )


def _wrap_text(
    text: str,
    *,
    max_width: float,
    font_name: str,
    font_size: float,
    max_lines: int,
) -> list[str]:
    words = str(
        text or ""
    ).split()

    if not words:
        return [""]

    lines: list[str] = []
    current = ""
    consumed_words = 0

    for word in words:
        candidate = (
            word
            if not current
            else f"{current} {word}"
        )

        if (
            stringWidth(
                candidate,
                font_name,
                font_size,
            )
            <= max_width
        ):
            current = candidate
            consumed_words += 1
            continue

        if current:
            lines.append(current)

        current = word

        if len(lines) >= max_lines:
            break

        consumed_words += 1

    if (
        current
        and len(lines) < max_lines
    ):
        lines.append(current)

    if len(lines) > max_lines:
        lines = lines[:max_lines]

    used_word_count = sum(
        len(line.split())
        for line in lines
    )

    if (
        len(lines) == max_lines
        and (
            used_word_count < len(words)
            or consumed_words < len(words)
        )
    ):
        lines[-1] = _ellipsize_text(
            lines[-1],
            max_width=max_width,
            font_name=font_name,
            font_size=font_size,
            force=True,
        )

    return lines or [""]


def _ellipsize_text(
    text: str,
    *,
    max_width: float,
    font_name: str,
    font_size: float,
    force: bool = False,
) -> str:
    suffix = "..."
    value = str(text or "")

    if (
        not force
        and stringWidth(
            value,
            font_name,
            font_size,
        )
        <= max_width
    ):
        return value

    while (
        value
        and stringWidth(
            f"{value}{suffix}",
            font_name,
            font_size,
        )
        > max_width
    ):
        value = value[:-1].rstrip()

    return (
        f"{value}{suffix}"
        if value
        else suffix
    )


def _draw_fit_text(
    pdf: canvas.Canvas,
    text: str,
    *,
    x: float,
    y: float,
    max_width: float,
    font_name: str,
    font_size: float,
    min_font_size: float = 6.5,
) -> None:
    size = font_size

    while (
        size > min_font_size
        and stringWidth(
            text,
            font_name,
            size,
        )
        > max_width
    ):
        size -= 0.25

    pdf.setFont(
        font_name,
        size,
    )

    pdf.drawString(
        x,
        y,
        text,
    )


def _draw_text_lines(
    pdf: canvas.Canvas,
    lines: list[str],
    *,
    x: float,
    top: float,
    max_width: float,
    first_font_name: str,
    first_font_size: float,
    rest_font_name: str,
    rest_font_size: float,
    leading: float,
) -> None:
    for index, line in enumerate(lines):
        y = top - (
            index * leading
        )

        if index == 0:
            _draw_fit_text(
                pdf,
                line,
                x=x,
                y=y,
                max_width=max_width,
                font_name=first_font_name,
                font_size=first_font_size,
            )
        else:
            _draw_fit_text(
                pdf,
                line,
                x=x,
                y=y,
                max_width=max_width,
                font_name=rest_font_name,
                font_size=rest_font_size,
            )
