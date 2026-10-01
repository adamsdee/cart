from __future__ import annotations

from datetime import datetime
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
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.models.operations import OrderOperation
from app.repositories.operations import get_order_operation_context
from app.services.service_levels import canonical_service_level_code

PAGE_WIDTH, PAGE_HEIGHT = letter
PAGE_MARGIN_X = 13 * mm
PAGE_MARGIN_Y = 10 * mm
CONTENT_WIDTH = PAGE_WIDTH - (PAGE_MARGIN_X * 2)
CONTENT_HEIGHT = PAGE_HEIGHT - (PAGE_MARGIN_Y * 2)
TEXT_COLOR = HexColor("#111111")
MUTED_TEXT_COLOR = HexColor("#444444")
LIGHT_BORDER = HexColor("#d4d4d4")
LIGHT_FILL = HexColor("#f2f2f2")
HEADER_BLOCK_BORDER = HexColor("#111111")
LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "buybetter-logo.png"
OPS_ADDRESS_LINES = (
    "BuyBetter Operations",
    "16B Aliu Animashaun Avenue",
    "Lekki Phase 1, Lagos",
    "buybetter.ng",
)
QR_INSTRUCTION_LINES = (
    "Scan into Cart Titan",
    "search to open",
    "this order.",
)


def generate_packing_slips_pdf(db: Session, order_operation_ids: list[UUID]) -> bytes:
    order_ids = [order_id for order_id in dict.fromkeys(order_operation_ids) if order_id]
    if not order_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="at least one order is required")

    contexts = []
    for order_id in order_ids:
        context = get_order_operation_context(db, order_id)
        if context is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
        contexts.append(context)

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_WIDTH, PAGE_HEIGHT))
    pdf.setTitle("Cart Titan Packing Slips")
    pdf.setAuthor("BuyBetter Cart Titan")
    pdf.setSubject("Packing slips")

    for index, context in enumerate(contexts):
        _draw_order(pdf, context.operation, context.lines)
        if index < len(contexts) - 1:
            pdf.showPage()

    pdf.save()
    return buffer.getvalue()


def _draw_order(pdf: canvas.Canvas, operation: OrderOperation, lines) -> None:
    item_count = sum(int(line.quantity_ordered or 0) for line in lines)
    print_date = _format_date(_print_now())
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

    pdf.setStrokeColor(HEADER_BLOCK_BORDER)
    pdf.setLineWidth(0.8)
    pdf.rect(x, PAGE_MARGIN_Y, CONTENT_WIDTH, CONTENT_HEIGHT, stroke=1, fill=0)
    pdf.line(x + 8 * mm, top - 38 * mm, x + CONTENT_WIDTH - 8 * mm, top - 38 * mm)

    _draw_header(
        pdf,
        x=x + 5 * mm,
        top=top,
        external_order_ref=operation.external_order_ref,
        print_date=print_date,
        service_label=service_label,
        item_count=item_count,
        qr_payload=_qr_payload_for_order(operation),
    )

    address_top = top - 28 * mm
    company_lines = _company_lines(operation)
    ship_to_lines = _ship_to_lines(operation)
    _draw_bill_to_block(pdf, x=x + 8 * mm, top=address_top - 13 * mm, lines=company_lines)
    _draw_ship_to_block(pdf, x=x + 64 * mm, top=address_top - 16 * mm, lines=ship_to_lines)

    table_top = address_top - 56 * mm
    y = _draw_items_table_header(pdf, x=x, top=table_top)
    row_height = 20 * mm
    bottom_limit = PAGE_MARGIN_Y + 28 * mm

    for line in lines:
        if y - row_height < bottom_limit:
            pdf.showPage()
            y = _draw_items_table_header(pdf, x=x, top=PAGE_HEIGHT - PAGE_MARGIN_Y - 12 * mm)
        _draw_item_row(pdf, x=x, top=y, line=line, currency_code=operation.currency_code)
        y -= row_height

    totals_top = max(y - 5 * mm, PAGE_MARGIN_Y + 18 * mm)
    _draw_totals(pdf, x=x, top=totals_top, operation=operation, lines=lines)


def _draw_header(
    pdf: canvas.Canvas,
    *,
    x: float,
    top: float,
    external_order_ref: str,
    print_date: str,
    service_label: str,
    item_count: int,
    qr_payload: str,
) -> None:
    title_bar_w = CONTENT_WIDTH - (10 * mm)
    title_bar_x = x
    title_bar_y = top - 8 * mm
    title_bar_h = 7 * mm
    pdf.setFillColor(LIGHT_FILL)
    pdf.rect(title_bar_x, title_bar_y, title_bar_w, title_bar_h, stroke=0, fill=1)
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 9.5)
    pdf.drawCentredString(title_bar_x + (title_bar_w / 2), title_bar_y + 2.2 * mm, f"Packing Slip for Order #{external_order_ref}")

    logo_x = x
    logo_y = top - 31 * mm
    _draw_logo(pdf, logo_x, logo_y - 2 * mm, 28 * mm, 8 * mm)
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(logo_x, top - 20 * mm, service_label)
    _draw_text_lines(
        pdf,
        list(OPS_ADDRESS_LINES),
        x=logo_x + 31 * mm,
        top=top - 27.5 * mm,
        max_width=34 * mm,
        first_font_name="Helvetica",
        first_font_size=7.5,
        rest_font_name="Helvetica",
        rest_font_size=7.5,
        leading=8.5,
    )

    details_top = top - 18 * mm
    details = [
        ("Order ID:", f"#{external_order_ref}"),
        ("Print Date:", print_date or "—"),
        ("Mode:", service_label),
        ("Items:", str(item_count)),
    ]
    line_gap = 10
    label_right_x = PAGE_WIDTH - PAGE_MARGIN_X - 58 * mm
    value_x = label_right_x + 7
    for index, (label, value) in enumerate(details):
        row_y = details_top - (index * line_gap)
        pdf.setFont("Helvetica-Bold", 8.5)
        pdf.drawRightString(label_right_x, row_y, label)
        _draw_fit_text(pdf, value, x=value_x, y=row_y, max_width=52 * mm, font_name="Helvetica-Bold", font_size=8.5)

    qr_size = 20 * mm
    qr_x = PAGE_WIDTH - PAGE_MARGIN_X - qr_size - 8 * mm
    qr_y = top - 33 * mm
    _draw_qr(pdf, qr_payload, qr_x, qr_y, qr_size)
    _draw_text_lines(
        pdf,
        list(QR_INSTRUCTION_LINES),
        x=qr_x - 34 * mm,
        top=top - 31 * mm,
        max_width=30 * mm,
        first_font_name="Helvetica",
        first_font_size=7.5,
        rest_font_name="Helvetica",
        rest_font_size=7.5,
        leading=8,
    )


def _draw_bill_to_block(pdf: canvas.Canvas, *, x: float, top: float, lines: list[str]) -> None:
    if not lines:
        return
    _draw_text_lines(
        pdf,
        lines,
        x=x,
        top=top,
        max_width=54 * mm,
        first_font_name="Helvetica-Bold",
        first_font_size=8.5,
        rest_font_name="Helvetica-Bold",
        rest_font_size=8,
        leading=10,
    )


def _draw_ship_to_block(pdf: canvas.Canvas, *, x: float, top: float, lines: list[str]) -> None:
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 8.5)
    pdf.drawString(x, top, "Ship To:")
    if not lines:
        return
    _draw_text_lines(
        pdf,
        lines,
        x=x + 18 * mm,
        top=top,
        max_width=64 * mm,
        first_font_name="Helvetica-Bold",
        first_font_size=8.5,
        rest_font_name="Helvetica-Bold",
        rest_font_size=8,
        leading=10,
    )


def _draw_items_table_header(pdf: canvas.Canvas, *, x: float, top: float) -> float:
    left = x + 8 * mm
    right = x + CONTENT_WIDTH - 8 * mm
    pdf.setLineWidth(0.8)
    pdf.line(left, top - 8, right, top - 8)
    pdf.line(left, top - 22, right, top - 22)
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 9)
    columns = [
        ("ITEMS", left),
        ("QTY", right - 76 * mm),
        ("PRICE", right - 40 * mm),
        ("TOTAL", right - 2 * mm),
    ]
    for label, col_x in columns:
        pdf.drawString(col_x, top - 15, label)
    return top - 24


def _draw_item_row(pdf: canvas.Canvas, *, x: float, top: float, line, currency_code: str | None) -> None:
    left = x + 8 * mm
    right = x + CONTENT_WIDTH - 8 * mm
    text_x = left
    qty_x = right - 72 * mm
    price_x = right - 28 * mm
    total_x = right
    item_text_width = max(qty_x - text_x - (8 * mm), 40 * mm)
    qty = int(line.quantity_ordered or 0)
    line_total = float(line.line_total_amount or 0)
    unit_price = line_total / qty if qty else line_total

    name_lines = _wrap_text(
        line.product_name_snapshot or "Unnamed item",
        max_width=item_text_width,
        font_name="Helvetica-Bold",
        font_size=8.8,
        max_lines=2,
    )
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 8.8)
    for index, text in enumerate(name_lines):
        pdf.drawString(text_x, top - 6 - (index * 10), text)
    pdf.setFillColor(MUTED_TEXT_COLOR)
    pdf.setFont("Helvetica", 8.4)
    if line.sku:
        pdf.drawString(text_x, top - 30, line.sku)
    qty_text = str(qty)
    unit_text = _format_currency(unit_price, currency_code)
    total_text = _format_currency(line_total, currency_code)
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 9.5)
    pdf.drawString(qty_x, top - 6, qty_text)
    pdf.drawRightString(price_x, top - 6, unit_text)
    pdf.drawRightString(total_x, top - 6, total_text)
    pdf.setLineWidth(0.5)
    pdf.setStrokeColor(LIGHT_BORDER)
    pdf.line(left, top - 44, right, top - 44)


def _draw_totals(pdf: canvas.Canvas, *, x: float, top: float, operation: OrderOperation, lines) -> None:
    subtotal = float(sum(float(line.line_total_amount or 0) for line in lines))
    delivery = float(operation.checkout_delivery_charge_amount or 0)
    total = float(operation.order_total_amount or subtotal + delivery)
    label_x = x + CONTENT_WIDTH - 42 * mm
    value_x = x + CONTENT_WIDTH - 8 * mm
    pdf.setFont("Helvetica-Bold", 9.5)
    pdf.drawRightString(label_x, top - 3, "Subtotal:")
    pdf.drawRightString(value_x, top - 3, _format_currency(subtotal, operation.currency_code))
    if delivery:
        pdf.drawRightString(label_x, top - 15, "Delivery:")
        pdf.drawRightString(value_x, top - 15, _format_currency(delivery, operation.currency_code))
        final_y = top - 27
    else:
        final_y = top - 15
    pdf.setFont("Helvetica-Bold", 10.5)
    pdf.drawRightString(label_x, final_y, "Total:")
    pdf.drawRightString(value_x, final_y, _format_currency(total, operation.currency_code))


def _draw_qr(pdf: canvas.Canvas, payload: str, x: float, y: float, size: float) -> None:
    qr = QrCodeWidget(payload)
    bounds = qr.getBounds()
    width = bounds[2] - bounds[0]
    height = bounds[3] - bounds[1]
    scale = min(size / width, size / height)
    drawing = Drawing(size, size, transform=[scale, 0, 0, scale, 0, 0])
    drawing.add(qr)
    renderPDF.draw(drawing, pdf, x, y)


def _qr_payload_for_order(operation: OrderOperation) -> str:
    external_ref = _clean_text(operation.external_order_ref)
    return external_ref or str(operation.id)


def _draw_logo(pdf: canvas.Canvas, x: float, y: float, width: float, height: float) -> None:
    if not LOGO_PATH.exists():
        return
    logo = ImageReader(str(LOGO_PATH))
    image_width, image_height = logo.getSize()
    if not image_width or not image_height:
        return
    scale = min(width / image_width, height / image_height)
    draw_w = image_width * scale
    draw_h = image_height * scale
    draw_x = x + ((width - draw_w) / 2)
    draw_y = y + ((height - draw_h) / 2)
    pdf.drawImage(logo, draw_x, draw_y, width=draw_w, height=draw_h, preserveAspectRatio=True, mask="auto")


def _company_lines(operation: OrderOperation) -> list[str]:
    return list(OPS_ADDRESS_LINES)


def _ship_to_lines(operation: OrderOperation) -> list[str]:
    address_lines = _delivery_address_lines(operation)
    lines = [
        operation.customer_name_snapshot or "Customer",
        operation.customer_phone or None,
        operation.customer_ref or None,
        *address_lines,
        f"Order {operation.external_order_ref}" if operation.external_order_ref else None,
        f"Cart Titan ID {operation.id}",
    ]
    return [line for line in lines if line]


def _delivery_address_lines(operation: OrderOperation) -> list[str]:
    lines = [
        _clean_text(operation.delivery_address_line_1),
        _clean_text(operation.delivery_address_line_2),
    ]
    city_state_postcode = ", ".join(
        value
        for value in [
            _clean_text(operation.delivery_city),
            _clean_text(operation.delivery_state),
        ]
        if value
    )
    postcode = _clean_text(operation.delivery_postcode)
    if postcode:
        city_state_postcode = f"{city_state_postcode} {postcode}".strip()
    lines.extend([city_state_postcode, _clean_text(operation.delivery_country)])
    return [line for line in lines if line]


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(str(value).split())
    return cleaned or None


def _title_case(value: str) -> str:
    return value.replace("_", " ").replace("-", " ").title()


def _format_date(value) -> str:
    if value is None:
        return ""
    return value.strftime("%d/%m/%Y")


def _print_now():
    return datetime.now(ZoneInfo("Africa/Lagos"))


def _service_label(
    service_level_code: str | None,
    route_code: str | None,
    *,
    coverage_code: str | None = None,
    state_code: str | None = None,
    pickup_location_code: str | None = None,
    pickup_location_label: str | None = None,
) -> str:
    normalized_service_level = canonical_service_level_code(service_level_code)
    route_text = (route_code or "").lower()
    pickup_text = " ".join(
        str(value or "").strip().lower()
        for value in (pickup_location_code, pickup_location_label, route_code)
    )
    if normalized_service_level in {"pickup", "locker"}:
        return _pickup_service_label(normalized_service_level, pickup_text, pickup_location_label)
    if "pickup" in route_text or "locker" in route_text:
        return _pickup_service_label("locker" if "locker" in route_text else "pickup", pickup_text, pickup_location_label)

    zone_label = _delivery_zone_label(coverage_code, route_code, state_code)
    if zone_label:
        return f"{zone_label} Delivery"
    if normalized_service_level == "same_day":
        return "Same-Day Delivery"
    return "Delivery"


def _delivery_zone_label(coverage_code: str | None, route_code: str | None, state_code: str | None) -> str | None:
    haystack = " ".join(str(value or "").strip().lower() for value in (coverage_code, route_code))
    if "mainland" in haystack:
        return "Mainland"
    if "island" in haystack:
        return "Island"
    normalized_coverage = str(coverage_code or "").strip().lower()
    if normalized_coverage in {"interstate", "international"} or "interstate" in haystack or "international" in haystack:
        return "Interstate"
    normalized_state = str(state_code or "").strip().lower()
    if normalized_state and normalized_state not in {"la", "lagos", "ng-la"}:
        return "Interstate"
    return None


def _pickup_service_label(service_level_code: str | None, haystack: str, pickup_location_label: str | None) -> str:
    if service_level_code == "locker":
        if "fez" in haystack or "abuja" in haystack:
            label = str(pickup_location_label or "").strip()
            return f"FEZ Locker - {label}" if label and "fez locker" not in label.lower() else label or "FEZ Locker"
        if "lekki" in haystack:
            return "Lekki Smart Locker"
        return str(pickup_location_label or "").strip() or "Locker Pickup"
    if "surulere" in haystack:
        return "Surulere Store Pickup"
    if "lekki" in haystack:
        return "Lekki Store Pickup"
    return str(pickup_location_label or "").strip() or "Store Pickup"


def _format_currency(value: float, currency_code: str | None) -> str:
    code = (currency_code or "NGN").upper()
    prefix = {
        "NGN": "NGN",
        "USD": "$",
        "GBP": "GBP",
        "EUR": "EUR",
    }.get(code, code)
    return f"{prefix} {value:,.2f}"


def _wrap_text(text: str, *, max_width: float, font_name: str, font_size: float, max_lines: int) -> list[str]:
    words = str(text or "").split()
    if not words:
        return [""]

    lines: list[str] = []
    current = ""
    consumed_words = 0
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if stringWidth(candidate, font_name, font_size) <= max_width:
            current = candidate
            consumed_words += 1
            continue
        if current:
            lines.append(current)
        current = word
        if len(lines) >= max_lines:
            break
        consumed_words += 1
    if current and len(lines) < max_lines:
        lines.append(current)

    if len(lines) > max_lines:
        lines = lines[:max_lines]
    used_word_count = sum(len(line.split()) for line in lines)
    if len(lines) == max_lines and (used_word_count < len(words) or consumed_words < len(words)):
        lines[-1] = _ellipsize_text(lines[-1], max_width=max_width, font_name=font_name, font_size=font_size, force=True)
    return lines or [""]


def _ellipsize_text(text: str, *, max_width: float, font_name: str, font_size: float, force: bool = False) -> str:
    suffix = "..."
    value = str(text or "")
    if not force and stringWidth(value, font_name, font_size) <= max_width:
        return value
    while value and stringWidth(f"{value}{suffix}", font_name, font_size) > max_width:
        value = value[:-1].rstrip()
    return f"{value}{suffix}" if value else suffix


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
    while size > min_font_size and stringWidth(text, font_name, size) > max_width:
        size -= 0.25
    pdf.setFont(font_name, size)
    pdf.drawString(x, y, text)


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
        y = top - (index * leading)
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
