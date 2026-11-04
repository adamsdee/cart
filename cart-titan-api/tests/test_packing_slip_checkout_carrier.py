from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from pypdf import PdfReader

from app.models import OrderOperation, OrderOperationLine, ProviderAssignment
from app.services.packing_slips import generate_packing_slips_pdf
from app.services.ymir_ingest import ingest_ymir_normalized_order
from test_checkout_partner_visibility import db, envelope


@pytest.mark.parametrize("paper", ["a4", "thermal_4x6", "thermal_roll", "letter"])
def test_delivery_fee_names_the_checkout_carrier_even_after_staff_reassignment(db, paper):
    data = envelope("abc", quote_only=True)
    data["payload"]["state_code"] = "RI"
    order_id, _ = ingest_ymir_normalized_order(db, data)
    db.add(ProviderAssignment(order_operation_id=order_id, provider_code="fez", provider_mode="manual_update",
        assignment_status="assigned", assigned_by="staff@example.test", assigned_at=datetime.now(UTC)+timedelta(minutes=1)))
    db.commit()
    order=db.get(OrderOperation,order_id)
    before=(order.current_status,order.order_total_amount,order.checkout_delivery_charge_amount)
    reader=PdfReader(BytesIO(generate_packing_slips_pdf(db,[order_id],packing_slip_format=paper)))
    printed=" ".join(page.extract_text() for page in reader.pages)
    assert "Delivery · ABC Logistics" in printed
    assert "FEZ Delivery" not in printed
    assert "6,500.00" in printed
    assert (order.current_status,order.order_total_amount,order.checkout_delivery_charge_amount)==before
    assert db.query(ProviderAssignment).count()==2


def test_staff_only_assignment_is_not_presented_as_the_customers_choice(db):
    order_id,_=ingest_ymir_normalized_order(db,envelope("unknown_courier"))
    db.add(ProviderAssignment(order_operation_id=order_id,provider_code="fez",provider_mode="manual_update",assignment_status="assigned",assigned_by="staff@example.test"))
    db.commit()
    reader=PdfReader(BytesIO(generate_packing_slips_pdf(db,[order_id],packing_slip_format="a4")))
    printed=reader.pages[0].extract_text()
    assert "Delivery" in printed
    assert "FEZ Delivery" not in printed
    assert "Delivery ·" not in printed


@pytest.mark.parametrize("paper", ["a4", "thermal_4x6", "thermal_roll"])
@pytest.mark.parametrize("extra_items", [0, 12])
def test_order_number_is_below_the_qr_in_the_shared_layout(db, paper, extra_items, monkeypatch):
    from app.services import packing_slips
    order_id,_=ingest_ymir_normalized_order(db,envelope("abc"))
    order=db.get(OrderOperation,order_id)
    order.external_order_ref="549230"
    for index in range(extra_items):
        db.add(OrderOperationLine(order_operation_id=order_id,sku=f"EXTRA-{index}",product_name_snapshot=f"Extra product {index}",quantity_ordered=1,unit_price_amount=100,line_total_amount=100))
    db.commit()
    qr_positions=[]
    original=packing_slips._draw_qr
    def capture(pdf,payload,x,y,size):
        qr_positions.append((pdf.getPageNumber(),x,y,size,payload))
        return original(pdf,payload,x,y,size)
    monkeypatch.setattr(packing_slips,"_draw_qr",capture)
    reader=PdfReader(BytesIO(generate_packing_slips_pdf(db,[order_id],packing_slip_format=paper)))
    if paper=="thermal_roll":qr_positions=qr_positions[-len(reader.pages):]
    for page_index,page in enumerate(reader.pages,1):
        found=[]
        def visit(value,cm,tm,font,size):
            if value.strip()=="#549230":found.append((tm[4],tm[5]))
        page.extract_text(visitor_text=visit)
        assert len(found)==1
        _,qr_x,qr_y,qr_size,payload=next(q for q in qr_positions if q[0]==page_index)
        x,y=found[0]
        assert qr_x-8<=x<=qr_x+qr_size
        assert qr_y-14<=y<qr_y
        assert payload.endswith(f"/orders/{order_id}")
