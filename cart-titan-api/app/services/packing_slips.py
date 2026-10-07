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
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch, mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import OrderOperation
from app.repositories.operations import get_order_operation_context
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
        if packing_slip_format == "thermal_4x6":
            _draw_order_thermal_4x6(pdf, context.operation, context.lines)
        else:
            _draw_order(pdf, context.operation, context.lines)

        if index < len(contexts) - 1:
            pdf.showPage()

    pdf.save()

    return buffer.getvalue()


def _page_size_for_format(
    packing_slip_format: str,
) -> tuple[float, float]:
    if packing_slip_format == "thermal_4x6":
        return THERMAL_4X6_PAGE_SIZE
    return LETTER_PAGE_SIZE


def _draw_order(
    pdf: canvas.Canvas,
    operation: OrderOperation,
    lines,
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
    )


def _draw_order_thermal_4x6(
    pdf: canvas.Canvas,
    operation: OrderOperation,
    lines,
) -> None:
    page_width, page_height = THERMAL_4X6_PAGE_SIZE
    margin_x = 5 * mm
    margin_y = 5 * mm
    content_width = page_width - (margin_x * 2)
    top = page_height - margin_y
    bottom_limit = margin_y + 12 * mm

    order_date = _format_date(_as_lagos_datetime(operation.placed_at or operation.created_at))
    service_label = _service_label(
        operation.service_level_code,
        operation.route_code,
        coverage_code=operation.coverage_code,
        state_code=operation.state_code,
        pickup_location_code=operation.pickup_location_code,
        pickup_location_label=operation.pickup_location_label,
    )
    item_count = sum(int(line.quantity_ordered or 0) for line in lines)

    def draw_page_header(page_label: str | None = None) -> float:
        pdf.setFillColor(TEXT_COLOR)
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(margin_x, top - 3 * mm, "BuyBetter")
        pdf.setFont("Helvetica-Bold", 9.5)
        pdf.drawString(margin_x, top - 9 * mm, "PACKING SLIP")

        external_ref = _clean_text(operation.external_order_ref) or str(operation.id)
        pdf.setFont("Helvetica-Bold", 14)
        _draw_fit_text(
            pdf,
            f"#{external_ref}",
            x=margin_x,
            y=top - 18 * mm,
            max_width=content_width - 35 * mm,
            font_name="Helvetica-Bold",
            font_size=14,
            min_font_size=9,
        )

        _draw_qr(
            pdf,
            _qr_payload_for_order(operation),
            page_width - margin_x - 27 * mm,
            top - 28 * mm,
            27 * mm,
        )

        details = [
            service_label,
            order_date,
            f"{item_count} item{'s' if item_count != 1 else ''}",
        ]
        if page_label:
            details.append(page_label)
        pdf.setFillColor(MUTED_TEXT_COLOR)
        pdf.setFont("Helvetica", 7.8)
        detail_y = top - 25 * mm
        for detail in details:
            _draw_fit_text(
                pdf,
                detail,
                x=margin_x,
                y=detail_y,
                max_width=content_width - 34 * mm,
                font_name="Helvetica",
                font_size=7.8,
                min_font_size=6.4,
            )
            detail_y -= 4 * mm

        pdf.setStrokeColor(HEADER_BLOCK_BORDER)
        pdf.setLineWidth(0.8)
        pdf.line(margin_x, top - 33 * mm, page_width - margin_x, top - 33 * mm)
        return top - 39 * mm

    def draw_table_header(y: float) -> float:
        pdf.setFillColor(LIGHT_FILL)
        pdf.rect(margin_x, y - 7 * mm, content_width, 7 * mm, stroke=0, fill=1)
        pdf.setFillColor(TEXT_COLOR)
        pdf.setFont("Helvetica-Bold", 7.2)
        pdf.drawString(margin_x + 2 * mm, y - 4.8 * mm, "Item")
        pdf.drawRightString(page_width - margin_x - 2 * mm, y - 4.8 * mm, "Qty")
        return y - 9 * mm

    y = draw_page_header()
    ship_to_lines = _ship_to_lines(operation)
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawString(margin_x, y, "Ship To")
    y -= 4.5 * mm
    for line in ship_to_lines[:5]:
        wrapped = _wrap_text(line, max_width=content_width, font_name="Helvetica", font_size=7.3, max_lines=2)
        pdf.setFillColor(TEXT_COLOR)
        pdf.setFont("Helvetica", 7.3)
        for text in wrapped:
            pdf.drawString(margin_x, y, text)
            y -= 3.6 * mm
    y -= 1.5 * mm

    pdf.setStrokeColor(LIGHT_BORDER)
    pdf.setLineWidth(0.5)
    pdf.line(margin_x, y, page_width - margin_x, y)
    y -= 4 * mm
    y = draw_table_header(y)

    for row_index, line in enumerate(lines, start=1):
        row_height = 11 * mm
        name = line.product_name_snapshot or "Unnamed item"
        variant = _clean_text(line.variant_name_snapshot)
        sku = _clean_text(line.sku)
        item_lines = _wrap_text(
            f"{name} {variant or ''}".strip(),
            max_width=content_width - 18 * mm,
            font_name="Helvetica-Bold",
            font_size=7.1,
            max_lines=2,
        )

        if y - row_height < bottom_limit:
            pdf.showPage()
            y = draw_page_header(page_label="continued")
            y = draw_table_header(y)

        pdf.setFillColor(TEXT_COLOR)
        pdf.setFont("Helvetica-Bold", 7.1)
        for text_index, text in enumerate(item_lines):
            pdf.drawString(margin_x + 2 * mm, y - (text_index * 3.7 * mm), text)

        pdf.setFillColor(MUTED_TEXT_COLOR)
        pdf.setFont("Helvetica", 6.8)
        if sku:
            pdf.drawString(margin_x + 2 * mm, y - 7.4 * mm, sku)

        pdf.setFillColor(TEXT_COLOR)
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawRightString(page_width - margin_x - 2 * mm, y - 2.4 * mm, str(int(line.quantity_ordered or 0)))

        pdf.setStrokeColor(LIGHT_BORDER)
        pdf.setLineWidth(0.4)
        pdf.line(margin_x, y - row_height + 1.5 * mm, page_width - margin_x, y - row_height + 1.5 * mm)
        y -= row_height

    pdf.setFillColor(MUTED_TEXT_COLOR)
    pdf.setFont("Helvetica", 6.8)
    pdf.drawString(margin_x, margin_y + 4 * mm, "Scan QR to open the protected Cart Titan order detail.")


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
    qr_y = top - 52 * mm

    _draw_qr(
        pdf,
        qr_payload,
        qr_x,
        qr_y,
        qr_size,
    )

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

    pdf.drawString(
        label_x,
        top - 10 * mm,
        "Delivery:",
    )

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
            _clean_text(
                operation.delivery_state
            ),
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

    if zone_label:
        return f"{zone_label} Delivery"

    if normalized_service_level == "same_day":
        return "Same-Day Delivery"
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
