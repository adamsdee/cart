from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, Request, UploadFile
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission
from app.schemas.operations import (
    OrderFeedbackCreateRequest,
    OrderFeedbackCreateResponse,
    PublicOrderFeedbackContextResponse,
    PublicOrderFeedbackMediaUploadResponse,
    PublicOrderFeedbackSubmitRequest,
    PublicOrderFeedbackSubmitResponse,
)
from app.services.order_feedback import (
    create_order_feedback_request,
    get_public_order_feedback_context,
    submit_public_order_feedback,
    upload_public_order_feedback_media,
)
from app.services.token_auth import AuthContext

router = APIRouter(tags=["order-feedback"])


@router.post("/orders/{order_operation_id}/feedback-requests", response_model=OrderFeedbackCreateResponse)
def order_create_feedback_request(
    order_operation_id: UUID,
    payload: OrderFeedbackCreateRequest,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("order.read")),
) -> OrderFeedbackCreateResponse:
    return create_order_feedback_request(
        db,
        order_operation_id=order_operation_id,
        trigger_event_type=payload.trigger_event_type,
    )


@router.get("/public/order-feedback/{token}", response_model=PublicOrderFeedbackContextResponse)
def public_order_feedback_context(
    token: str,
    db: Session = Depends(get_db),
) -> PublicOrderFeedbackContextResponse:
    return get_public_order_feedback_context(db, token=token)


@router.post("/public/order-feedback/{token}/media", response_model=PublicOrderFeedbackMediaUploadResponse)
async def public_order_feedback_media_upload(
    token: str,
    media_file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> PublicOrderFeedbackMediaUploadResponse:
    payload = await media_file.read()
    return upload_public_order_feedback_media(
        db,
        token=token,
        file_name=media_file.filename or "feedback-media",
        content_type=media_file.content_type,
        payload=payload,
    )


@router.post("/public/order-feedback/{token}/submit", response_model=PublicOrderFeedbackSubmitResponse)
def public_order_feedback_submit(
    token: str,
    payload: PublicOrderFeedbackSubmitRequest,
    request: Request,
    user_agent: str | None = Header(default=None, alias="User-Agent"),
    db: Session = Depends(get_db),
) -> PublicOrderFeedbackSubmitResponse:
    return submit_public_order_feedback(
        db,
        token=token,
        overall_rating=payload.overall_rating,
        delivery_rating=payload.delivery_rating,
        order_quality_rating=payload.order_quality_rating,
        packaging_rating=payload.packaging_rating,
        item_accuracy_rating=payload.item_accuracy_rating,
        issue_category=payload.issue_category,
        comments=payload.comments,
        customer_user_agent=user_agent,
        customer_ip=request.client.host if request.client else None,
    )
