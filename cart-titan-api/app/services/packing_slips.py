from __future__ import annotations

from io import BytesIO
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.models.operations import OrderOperation
from app.repositories.operations import get_order_operation_context

PAGE_WIDTH, PAGE_HEIGHT = landscape(A4)
PAGE_MARGIN_X = 12 * mm
PAGE_MARGIN_Y = 10 * mm
CONTENT_WIDTH = PAGE_WIDTH - (PAGE_MARGIN_X * 2)
CONTENT_HEIGHT = PAGE_HEIGHT - (PAGE_MARGIN_Y * 2)
TEXT_COLOR = HexColor("#111111")
MUTED_TEXT_COLOR = HexColor("#444444")
LIGHT_BORDER = HexColor("#d4d4d4")
LIGHT_FILL = HexColor("#f8f8f8")
HEADER_BLOCK_BORDER = HexColor("#111111")
LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "buybetter-logo.png"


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
    order_date = _format_date(operation.placed_at or operation.created_at)
    shipping_label = _title_case(operation.route_code or "standard_delivery").replace(" Delivery", "")
    shipping_line = shipping_label
    if operation.odoo_delivery_ref:
        shipping_line = f"{shipping_label} ({operation.odoo_delivery_ref})"

    x = PAGE_MARGIN_X
    top = PAGE_HEIGHT - PAGE_MARGIN_Y

    _draw_header(
        pdf,
        x=x,
        top=top,
        external_order_ref=operation.external_order_ref,
        order_date=order_date,
        shipping_line=shipping_line,
        item_count=item_count,
        qr_payload=str(operation.id),
    )

    address_top = top - 46 * mm
    identity_lines = _identity_lines(operation)
    _draw_identity_block(pdf, x=x, top=address_top, label="Bill to", lines=identity_lines)
    _draw_identity_block(pdf, x=x + (CONTENT_WIDTH / 2), top=address_top, label="Ship to", lines=identity_lines)

    table_top = address_top - 40 * mm
    y = _draw_items_table_header(pdf, x=x, top=table_top)
    row_height = 22 * mm
    bottom_limit = PAGE_MARGIN_Y + 16 * mm

    for line in lines:
        if y - row_height < bottom_limit:
            pdf.showPage()
            y = _draw_items_table_header(pdf, x=x, top=PAGE_HEIGHT - PAGE_MARGIN_Y - 8 * mm)
        _draw_item_row(pdf, x=x, top=y, line=line)
        y -= row_height

    notes_top = max(y - 8 * mm, PAGE_MARGIN_Y + 8 * mm)
    _draw_notes(pdf, x=x, top=notes_top)


def _draw_header(
    pdf: canvas.Canvas,
    *,
    x: float,
    top: float,
    external_order_ref: str,
    order_date: str,
    shipping_line: str,
    item_count: int,
    qr_payload: str,
) -> None:
    block_w = 86 * mm
    block_h = 36 * mm
    block_x = x
    block_y = top - block_h + 2
    qr_size = 25 * mm
    qr_pad = 4 * mm
    qr_box_w = qr_size + (qr_pad * 2)
    logo_box_w = block_w - qr_box_w

    pdf.setLineWidth(1.2)
    pdf.setStrokeColor(HEADER_BLOCK_BORDER)
    pdf.rect(block_x, block_y, block_w, block_h, stroke=1, fill=0)
    pdf.line(block_x + logo_box_w, block_y, block_x + logo_box_w, block_y + block_h)

    _draw_logo(pdf, block_x + 4 * mm, block_y + 5 * mm, logo_box_w - 8 * mm, block_h - 10 * mm)
    _draw_qr(pdf, qr_payload, block_x + logo_box_w + qr_pad, block_y + qr_pad, qr_size)

    text_x = PAGE_WIDTH - PAGE_MARGIN_X - 92 * mm
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 24)
    pdf.drawString(text_x, top - 8, "Packing Slip")

    details_top = top - 28
    details = [
        ("Order #", external_order_ref),
        ("Order Date", order_date or "—"),
        ("Shipping", shipping_line),
        ("Total items", str(item_count)),
    ]
    line_gap = 14
    label_right_x = text_x + 33 * mm
    value_x = label_right_x + 6
    for index, (label, value) in enumerate(details):
        row_y = details_top - (index * line_gap)
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawRightString(label_right_x, row_y, label)
        pdf.setFont("Helvetica", 11)
        pdf.drawString(value_x, row_y, value)


def _draw_identity_block(pdf: canvas.Canvas, *, x: float, top: float, label: str, lines: list[str]) -> None:
    label_w = 22 * mm
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(x, top, label)
    pdf.setFont("Helvetica", 11)
    line_gap = 14
    for index, line in enumerate(lines):
        pdf.drawString(x + label_w, top - (index * line_gap), line)


def _draw_items_table_header(pdf: canvas.Canvas, *, x: float, top: float) -> float:
    pdf.setLineWidth(0.8)
    pdf.line(x, top, x + CONTENT_WIDTH, top)
    pdf.line(x, top - 22, x + CONTENT_WIDTH, top - 22)
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(x + 8, top - 15, "Item Description")
    qty_label = "Qty"
    qty_width = stringWidth(qty_label, "Helvetica-Bold", 11)
    pdf.drawString(x + CONTENT_WIDTH - qty_width, top - 15, qty_label)
    return top - 24


def _draw_item_row(pdf: canvas.Canvas, *, x: float, top: float, line) -> None:
    logo_w = 18 * mm
    logo_h = 12 * mm
    logo_x = x + 8
    logo_y = top - logo_h - 6
    pdf.setStrokeColor(LIGHT_BORDER)
    pdf.setFillColor(HexColor("#ffffff"))
    pdf.rect(logo_x, logo_y, logo_w, logo_h, stroke=1, fill=1)
    _draw_logo(pdf, logo_x + 1.5, logo_y + 1.5, logo_w - 3, logo_h - 3)

    text_x = logo_x + logo_w + 10
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(text_x, top - 8, line.product_name_snapshot or "Unnamed item")
    pdf.setFillColor(MUTED_TEXT_COLOR)
    pdf.setFont("Helvetica", 10)
    if line.sku:
        pdf.drawString(text_x, top - 21, line.sku)
    qty = f"X {int(line.quantity_ordered or 0)}"
    qty_width = stringWidth(qty, "Helvetica-Bold", 12)
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(x + CONTENT_WIDTH - qty_width, top - 10, qty)


def _draw_notes(pdf: canvas.Canvas, *, x: float, top: float) -> None:
    pdf.setFillColor(TEXT_COLOR)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(x, top, "Notes")
    pdf.setFont("Helvetica", 10.5)
    pdf.setFillColor(MUTED_TEXT_COLOR)
    pdf.drawString(x, top - 14, "Print for picking and QC workflow.")


def _draw_qr(pdf: canvas.Canvas, payload: str, x: float, y: float, size: float) -> None:
    qr = QrCodeWidget(payload)
    bounds = qr.getBounds()
    width = bounds[2] - bounds[0]
    height = bounds[3] - bounds[1]
    scale = min(size / width, size / height)
    drawing = Drawing(size, size, transform=[scale, 0, 0, scale, 0, 0])
    drawing.add(qr)
    renderPDF.draw(drawing, pdf, x, y)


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


def _identity_lines(operation: OrderOperation) -> list[str]:
    lines = [
        operation.customer_name_snapshot or "Customer",
        operation.customer_ref or None,
        f"Order ref {operation.odoo_sale_order_ref}" if operation.odoo_sale_order_ref else None,
        f"Delivery ref {operation.odoo_delivery_ref}" if operation.odoo_delivery_ref else None,
    ]
    return [line for line in lines if line]


def _title_case(value: str) -> str:
    return value.replace("_", " ").replace("-", " ").title()


def _format_date(value) -> str:
    if value is None:
        return ""
    return value.strftime("%d/%m/%Y")
