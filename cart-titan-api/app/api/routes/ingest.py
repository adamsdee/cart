from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import get_settings
from app.schemas.operations import WorkflowMutationResponse, YmirNormalizedOrderPayload
from app.services.ymir_ingest import YmirOrderIngestValidationError, ingest_ymir_normalized_order

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/ymir/orders", response_model=WorkflowMutationResponse, status_code=status.HTTP_202_ACCEPTED)
def ingest_ymir_order(
    payload: YmirNormalizedOrderPayload,
    db: Session = Depends(get_db),
    ingest_secret: str | None = Header(default=None, alias="X-Cart-Titan-Ingest-Secret"),
) -> WorkflowMutationResponse:
    expected_secret = get_settings().ymir_ingest_secret
    if expected_secret and ingest_secret != expected_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid ingest secret")
    try:
        operation_id, created = ingest_ymir_normalized_order(db, payload.model_dump())
    except YmirOrderIngestValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return WorkflowMutationResponse(status="created" if created else "existing", order_operation_id=operation_id)
