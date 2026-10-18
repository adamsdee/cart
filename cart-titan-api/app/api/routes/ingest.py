from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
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
