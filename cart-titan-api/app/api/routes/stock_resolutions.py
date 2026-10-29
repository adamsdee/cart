from uuid import UUID
from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends, Query, HTTPException, File, Form, UploadFile, Response, Request
from sqlalchemy import select
from app.models import OrderOperation, ResolutionCase, ResolutionExecutionEffect, ResolutionFinancialReceipt
from sqlalchemy.orm import Session
from app.api.dependencies import get_db, require_permission, require_any_permission
from app.schemas.stock_resolutions import MarkPendingRequest, RecoveryRequest, CustomerDecisionRequest, AbandonDecisionRequest, FinancialJournalRequest
from app.services import stock_resolutions as stock
from app.services import stock_decisions as decisions, resolution_gateway as gateway
from app.services.token_auth import AuthContext
from app.services.order_financials import can_review_refunds
from app.services import resolution_finance
from app.services import stock_decision_revisions
from app.services import warehouse_cancellation
from app.schemas.stock_resolutions import WarehouseCancellationRequest

router=APIRouter(prefix="/orders",tags=["stock-resolutions"])


def case_response(db, case, auth):
    payload = stock.case_view(db, case)
    warehouse = warehouse_cancellation.review(db, case)
    if warehouse:
        payload['warehouse_review'] = warehouse
    if not can_review_refunds(auth):
        payload.pop("refund_confirmation", None)
        payload.pop("additional_payment_confirmation", None)
        if payload.get("decision"):
            payload["decision"] = {key: value for key, value in payload["decision"].items()
                                   if key not in {"native_preview", "source"}}
        payload["previous_decisions"]=[{**entry,"decision":{key:value for key,value in entry['decision'].items()
            if key not in {"native_preview","source"}}} for entry in payload.get("previous_decisions",[])]
        payload["effects"] = [{"id": effect["id"], "type": effect["type"], "status": effect["status"]} for effect in payload.get("effects", [])]
    return payload


@router.get("/replacement-products")
def replacement_products(q: str=Query(min_length=2,max_length=100),order_id: UUID=Query(...),
    quantity: int=Query(default=1,ge=1,le=100000),db: Session=Depends(get_db),
    auth: AuthContext=Depends(require_permission("stock_resolution.decide"))):
    order=db.get(OrderOperation,order_id)
    if order is None:raise HTTPException(404,"Order not found")
    if stock.active_case(db,order_id) is None:raise HTTPException(409,"Open the stock case before choosing replacements")
    return gateway.products(q,order=order,quantity=quantity)


@router.get("/{order_id}/stock-resolutions")
def get_cases(order_id: UUID,db: Session=Depends(get_db),auth: AuthContext=Depends(require_permission("order.read"))):
    return {"items":[case_response(db, case, auth) for case in db.scalars(select(ResolutionCase).where(
        ResolutionCase.order_operation_id == order_id, ResolutionCase.resolution_type == "stock_exception")
        .order_by(ResolutionCase.created_at.desc()))]}


@router.post("/{order_id}/mark-pending")
def pending(order_id: UUID,payload: MarkPendingRequest,db: Session=Depends(get_db),auth: AuthContext=Depends(require_permission("order.pack.mark"))):
    case=stock.mark_pending(db,order_id,payload,actor=auth.email)
    return case_response(db,case,auth)


@router.post("/{order_id}/stock-resolutions/found-original")
def found(order_id: UUID,payload: RecoveryRequest,db: Session=Depends(get_db),auth: AuthContext=Depends(require_any_permission("stock_resolution.recover"))):
    case=stock.found_original(db,order_id,actor=auth.email,note=payload.note)
    return case_response(db,case,auth)


@router.get("/{order_id}/stock-resolutions/money-review")
def money_review(order_id:UUID,db:Session=Depends(get_db),auth:AuthContext=Depends(require_permission("stock_resolution.decide"))):
    order=db.get(OrderOperation,order_id);case=stock.active_case(db,order_id)
    if order is None:raise HTTPException(404,"Order not found")
    if case is None or case.decision_json:raise HTTPException(409,"No undecided stock case")
    return decisions.reviewed_money(db,order,case)


@router.post("/{order_id}/stock-resolutions/decision")
def decision(order_id: UUID,payload: CustomerDecisionRequest,db: Session=Depends(get_db),auth: AuthContext=Depends(require_permission("stock_resolution.decide"))):
    return case_response(db,decisions.record_decision(db,order_id,payload,actor=auth.email),auth)


@router.post("/{order_id}/stock-resolutions/approve")
def approve(order_id: UUID,payload: RecoveryRequest,db: Session=Depends(get_db),auth: AuthContext=Depends(require_permission("refund.approve"))):
    return case_response(db,decisions.approve(db,order_id,actor=auth.email,note=payload.note),auth)


@router.post("/{order_id}/stock-resolutions/refund-paid")
@router.post("/{order_id}/stock-resolutions/additional-payment-received")
async def confirm_financial_payment(order_id: UUID, request: Request, receipt_file: UploadFile=File(...), bank_name: str=Form(...),
    transaction_reference: str=Form(...), amount: Decimal=Form(...), currency: str=Form(...),
    paid_at: datetime=Form(...), confirmed: bool=Form(...), decision_hash:str=Form(...), journal_id:int|None=Form(default=None,gt=0), db: Session=Depends(get_db),
    auth: AuthContext=Depends(require_permission("refund.approve"))):
    if not can_review_refunds(auth):
        raise HTTPException(403,"Finance review access is required")
    payload=await receipt_file.read(resolution_finance.MAX_RECEIPT_BYTES+1)
    case=resolution_finance.confirm_paid(db,order_id,actor=auth.email,bank_name=bank_name,
        reference=transaction_reference,amount=amount,currency=currency,paid_at=paid_at,confirmed=confirmed,
        decision_hash=decision_hash,file_name=receipt_file.filename or "financial-receipt",payload=payload,
        purpose="additional_payment" if request.url.path.endswith("/additional-payment-received") else "refund", journal_id=journal_id)
    return case_response(db,case,auth)


@router.get("/{order_id}/stock-resolutions/financial-journals")
def financial_journals(order_id:UUID, purpose:str=Query(pattern="^(refund|additional_payment)$"),
    db:Session=Depends(get_db), auth:AuthContext=Depends(require_permission("refund.approve"))):
    if not can_review_refunds(auth):raise HTTPException(403,"Finance review access is required")
    order=db.get(OrderOperation,order_id)
    if order is None:raise HTTPException(404,"Order not found")
    case=stock.active_case(db,order_id)
    if case is None or not case.decision_json:raise HTTPException(409,"Record the customer decision first")
    return gateway.financial_journals(order,purpose)


@router.get("/{order_id}/stock-resolutions/refund-receipts/{receipt_id}")
@router.get("/{order_id}/stock-resolutions/financial-receipts/{receipt_id}")
def refund_receipt(order_id: UUID,receipt_id: UUID,db: Session=Depends(get_db),
    auth: AuthContext=Depends(require_permission("payment_verification.review"))):
    from urllib.parse import quote
    row=db.get(ResolutionFinancialReceipt,receipt_id)
    case=db.get(ResolutionCase,row.resolution_case_id) if row else None
    if not case or case.order_operation_id!=order_id:
        raise HTTPException(404,"Financial receipt not found for this order")
    return Response(content=row.file_payload,media_type=row.content_type,headers={
        "Content-Disposition":"attachment; filename*=UTF-8''"+quote(row.file_name,safe=""),
        "Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})


@router.post("/{order_id}/stock-resolutions/financial-receipts/{receipt_id}/journal")
def select_receipt_journal(order_id:UUID, receipt_id:UUID, payload:FinancialJournalRequest,
    db:Session=Depends(get_db), auth:AuthContext=Depends(require_permission("refund.approve"))):
    if not can_review_refunds(auth):raise HTTPException(403,"Finance review access is required")
    case=resolution_finance.select_existing_journal(db,order_id,receipt_id,actor=auth.email,
        journal_id=payload.journal_id,decision_hash=payload.decision_hash)
    return case_response(db,case,auth)


@router.post("/{order_id}/stock-resolutions/reserve-stock")
def reserve_stock(order_id: UUID,db: Session=Depends(get_db),auth: AuthContext=Depends(require_permission("stock_resolution.decide"))):
    return case_response(db,decisions.reserve_stock(db,order_id,actor=auth.email),auth)


@router.post("/{order_id}/stock-resolutions/abandon-decision")
def abandon_decision(order_id:UUID,payload:AbandonDecisionRequest,db:Session=Depends(get_db),
    auth:AuthContext=Depends(require_permission('stock_resolution.decide'))):
    return case_response(db,stock_decision_revisions.abandon(db,order_id,payload,actor=auth.email),auth)


@router.post("/{order_id}/stock-resolutions/release-stock")
def release_stock(order_id:UUID,db:Session=Depends(get_db),auth:AuthContext=Depends(require_permission('stock_resolution.decide'))):
    return case_response(db,stock_decision_revisions.resume(db,order_id,actor=auth.email),auth)


@router.post("/{order_id}/stock-resolutions/execute")
def execute(order_id: UUID,db: Session=Depends(get_db),auth: AuthContext=Depends(require_any_permission("stock_resolution.decide","refund.approve"))):
    return case_response(db,decisions.execute(db,order_id,actor=auth.email),auth)


@router.post("/{order_id}/stock-resolutions/warehouse-confirmation")
def warehouse_confirmation(order_id:UUID, payload:WarehouseCancellationRequest, db:Session=Depends(get_db),
    auth:AuthContext=Depends(require_permission('stock_resolution.recover'))):
    return case_response(db,warehouse_cancellation.confirm(db,order_id,payload,actor=auth.email),auth)
