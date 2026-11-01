from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import get_settings
from app.models.operations import FulfillmentRoute, ProviderOrderSubmission
from app.repositories.operations import get_order_operation_by_source
from app.schemas.operations import (
    ExternalOrderProviderSubmissionStatusResponse,
    FezStatusIngestResponse,
    ProviderOrderSubmissionResponse,
    WorkflowMutationResponse,
    YmirNormalizedOrderPayload,
)
from app.services.fez_locker import ingest_fez_status_update
from app.services.ymir_ingest import YmirOrderIngestValidationError, ingest_ymir_normalized_order
from app.schemas.stock_resolutions import StockAlertRequest, MarkPendingRequest, MissingItem
from app.models import OrderOperationLine, ResolutionCase
from app.services import stock_resolutions as stock

router = APIRouter(prefix="/ingest", tags=["ingest"])


def _require_ingest_secret(ingest_secret: str | None) -> None:
    expected_secret = get_settings().ymir_ingest_secret
    if expected_secret and ingest_secret != expected_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid ingest secret")


@router.post("/ymir/orders", response_model=WorkflowMutationResponse, status_code=status.HTTP_202_ACCEPTED)
def ingest_ymir_order(
    payload: YmirNormalizedOrderPayload,
    db: Session = Depends(get_db),
    ingest_secret: str | None = Header(default=None, alias="X-Cart-Titan-Ingest-Secret"),
) -> WorkflowMutationResponse:
    _require_ingest_secret(ingest_secret)
    try:
        operation_id, created = ingest_ymir_normalized_order(db, payload.model_dump())
    except YmirOrderIngestValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return WorkflowMutationResponse(status="created" if created else "existing", order_operation_id=operation_id)


@router.post("/ymir/orders/{external_order_ref}/stock-shortage", status_code=202)
def ingest_shortage(external_order_ref: str,payload: StockAlertRequest,db: Session=Depends(get_db),
    ingest_secret: str | None=Header(default=None,alias="X-Cart-Titan-Ingest-Secret")):
    if not get_settings().ymir_ingest_secret:
        raise HTTPException(503,"System shortage ingest is not configured")
    _require_ingest_secret(ingest_secret)
    order=get_order_operation_by_source(db,storefront_code=payload.source_system,external_order_ref=external_order_ref)
    if order is None: raise HTTPException(404,"Relay the order before its shortage alert")
    order=stock.order_for_update(db,order.id)
    # A lost acknowledgement must return the original result even if the order
    # has subsequently advanced. A new observation must match the current attempt.
    from app.models import ResolutionEvent
    receipt=db.get(ResolutionEvent,payload.event_id)
    if receipt is not None:
        case=db.get(ResolutionCase,receipt.resolution_case_id)
        if case.order_operation_id!=order.id:
            raise HTTPException(409,"Request identity belongs to a different order")
        return stock.case_view(db,case)
    if payload.expected_order_version is not None and payload.expected_order_version!=stock.order_version(order):
        raise HTTPException(409,"Order changed after the shortage observation; read current facts again")
    if order.payment_state!="cleared": raise HTTPException(409,"Verify the paid order before reporting a fulfillment shortage")
    if not order.is_actionable and stock.active_case(db,order.id) is None:
        raise HTTPException(409,"The source order is held for payment, fulfilment or reconciliation review")
    lines=list(db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id==order.id)
        .execution_options(populate_existing=True)))
    missing=[]
    for item in payload.items:
        matches=[line for line in lines if line.sku==item.sku and (item.external_line_ref is None or line.external_line_ref==item.external_line_ref)]
        if not matches or len({line.product_ref for line in matches})!=1:
            raise HTTPException(409,"Shortage product identity needs review")
        if any(line.quantity_ordered<=0 for line in matches):
            raise HTTPException(409,"Shortage original line quantities need review")
        if item.external_line_ref is None and len({
            (line.unit_price_amount,line.line_total_amount/line.quantity_ordered) for line in matches
        })!=1:
            raise HTTPException(409,"Repeated product lines need an exact source line because their paid values differ")
        remaining=item.missing_quantity
        # Repeated lines for the same exact product share the shortage. Keep the
        # allocation stable and never assign more than a line's ordered quantity.
        for line in sorted(matches,key=lambda row:(row.external_line_ref or '',str(row.id)),reverse=True):
            quantity=min(remaining,line.quantity_ordered)
            if quantity:missing.append(MissingItem(order_line_id=line.id,missing_quantity=quantity))
            remaining-=quantity
        if remaining:raise HTTPException(422,"Shortage exceeds this order's demand")
    case=stock.mark_pending(db,order.id,MarkPendingRequest(items=missing,note=payload.note,request_id=payload.event_id),actor="ymir",source="ymir")
    return stock.case_view(db,case)


@router.get("/ymir/orders/{external_order_ref}/resolution-hold")
def resolution_hold(external_order_ref: str,source_system: str="woocommerce",db: Session=Depends(get_db),
    ingest_secret: str | None=Header(default=None,alias="X-Cart-Titan-Ingest-Secret")):
    if not get_settings().ymir_ingest_secret:
        raise HTTPException(503,"System hold lookup is not configured")
    _require_ingest_secret(ingest_secret)
    order=get_order_operation_by_source(db,storefront_code=source_system,external_order_ref=external_order_ref)
    if order is None: return {"known":False,"held":False,"case_ids":[]}
    cases=list(db.scalars(select(ResolutionCase).where(ResolutionCase.order_operation_id==order.id,ResolutionCase.current_status.notin_(("closed","rejected")))))
    applied=db.scalar(select(ResolutionCase.id).where(ResolutionCase.order_operation_id==order.id,
        ResolutionCase.current_status=="closed",ResolutionCase.decision_json["decision_hash"].as_string().is_not(None)).limit(1))
    return {"known":True,"held":bool(cases) or bool(applied),"case_ids":[str(case.id) for case in cases],
        "original_attempt_superseded":bool(applied),"order_status":order.current_status,
        "order_version":stock.order_version(order)}


@router.get(
    "/ymir/orders/{external_order_ref}/provider-submissions",
    response_model=ExternalOrderProviderSubmissionStatusResponse,
)
def get_ymir_order_provider_submissions(
    external_order_ref: str,
    source_system: str = "woocommerce",
    db: Session = Depends(get_db),
    ingest_secret: str | None = Header(default=None, alias="X-Cart-Titan-Ingest-Secret"),
) -> ExternalOrderProviderSubmissionStatusResponse:
    _require_ingest_secret(ingest_secret)
    operation = get_order_operation_by_source(db, storefront_code=source_system, external_order_ref=external_order_ref)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    route = db.get(FulfillmentRoute, operation.route_code)
    submissions = list(
        db.scalars(
            select(ProviderOrderSubmission)
            .where(ProviderOrderSubmission.order_operation_id == operation.id)
            .order_by(ProviderOrderSubmission.submitted_at.desc())
        )
    )
    return ExternalOrderProviderSubmissionStatusResponse(
        external_order_ref=operation.external_order_ref,
        order_operation_id=operation.id,
        current_status=operation.current_status,
        route_code=operation.route_code,
        fulfillment_method_code=route.provider_fulfillment_method_code if route else None,
        latest_provider_status_code=_latest_provider_status_code(submissions),
        booking_block_reasons=list(operation.reconciliation_block_reasons or []),
        payment_state=operation.payment_state,
        is_actionable=operation.is_actionable,
        provider_order_submissions=[
            ProviderOrderSubmissionResponse(
                id=row.id,
                provider_code=row.provider_code,
                provider_location_id=row.provider_location_id,
                provider_reference=row.provider_reference,
                submission_status=row.submission_status,
                attempt_count=row.attempt_count,
                failure_reason=row.failure_reason,
                submitted_by=row.submitted_by,
                submitted_at=row.submitted_at,
                last_attempted_at=row.last_attempted_at,
            )
            for row in submissions
        ],
    )


def _latest_provider_status_code(submissions: list[ProviderOrderSubmission]) -> str | None:
    for submission in submissions:
        payload = submission.response_payload_json
        if not isinstance(payload, dict):
            continue
        for key in ("orderStatus", "order_status", "deliveryStatus", "delivery_status", "status"):
            value = payload.get(key)
            if value is not None and str(value).strip():
                normalized = str(value).strip()
                if normalized.lower() not in {"success", "successful", "error", "failed", "failure", "ok"}:
                    return normalized
    return None


@router.post("/fez/status", response_model=FezStatusIngestResponse, status_code=status.HTTP_202_ACCEPTED)
def ingest_fez_status(
    payload: dict,
    db: Session = Depends(get_db),
    webhook_secret: str | None = Header(default=None, alias="X-Cart-Titan-Fez-Webhook-Secret"),
) -> FezStatusIngestResponse:
    expected_secret = get_settings().fez_webhook_secret
    if expected_secret and webhook_secret != expected_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid FEZ webhook secret")
    result = ingest_fez_status_update(db, payload=payload)
    return FezStatusIngestResponse(**result.__dict__)
