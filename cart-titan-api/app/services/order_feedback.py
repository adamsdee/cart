from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import RuntimeSettings, get_settings
from app.models.operations import (
    FulfillmentEvent,
    FulfillmentRoute,
    OrderFeedbackMedia,
    OrderFeedbackRequest,
    OrderFeedbackResponse,
    OrderOperation,
    OrderOperationLine,
    Provider,
)
from app.repositories.operations import OrderOperationContext, create_fulfillment_event
from app.schemas.operations import (
    OrderFeedbackCreateResponse,
    OrderFeedbackMediaSummaryResponse,
    OrderFeedbackRequestSummaryResponse,
    OrderFeedbackResponseSummaryResponse,
    OrderFeedbackSummaryResponse,
    PublicOrderFeedbackMediaUploadResponse,
    PublicOrderFeedbackContextResponse,
    PublicOrderFeedbackLineResponse,
    PublicOrderFeedbackSubmitResponse,
)
from app.services.object_storage import (
    _feedback_media_kind,
    _normalize_feedback_media_content_type,
    store_order_feedback_media_file,
)
from app.services.order_customer_comms import send_order_feedback_notification
from app.services.token_auth import AuthContext

MAX_ORDER_FEEDBACK_MEDIA_COUNT = 5


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _ip_hash(ip_address: str | None) -> str | None:
    if not ip_address:
        return None
    return hashlib.sha256(ip_address.encode("utf-8")).hexdigest()


def _settings_or_default(settings: RuntimeSettings | None = None) -> RuntimeSettings:
    return settings if settings is not None else get_settings()


def _public_url(token: str, settings: RuntimeSettings) -> str:
    return f"{settings.order_feedback_public_base_url.rstrip('/')}/order-feedback/{token}"


def _validate_rating(value: int | None, *, field_name: str, required: bool = False) -> int | None:
    if value is None:
        if required:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} is required")
        return None
    if value < 1 or value > 5:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be between 1 and 5")
    return value


def create_order_feedback_request(
    db: Session,
    *,
    order_operation_id: UUID,
    trigger_event_type: str = "manual",
    settings: RuntimeSettings | None = None,
) -> OrderFeedbackCreateResponse:
    runtime_settings = _settings_or_default(settings)
    operation = db.get(OrderOperation, order_operation_id)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")

    row, token = _create_request_row(
        db,
        operation=operation,
        trigger_event_type=trigger_event_type,
        settings=runtime_settings,
    )
    db.commit()
    db.refresh(row)
    return OrderFeedbackCreateResponse(
        feedback_request_id=row.id,
        order_operation_id=operation.id,
        status=row.status,
        public_url=row.public_url,
        token=token,
        expires_at=row.expires_at,
    )


def request_order_feedback_notification(
    db: Session,
    *,
    context: OrderOperationContext,
    route: FulfillmentRoute | None,
    trigger_event_type: str,
    auth: AuthContext,
    provider: Provider | None = None,
    settings: RuntimeSettings | None = None,
    defer: bool = False,
) -> bool:
    runtime_settings = _settings_or_default(settings)
    request = _get_latest_request_for_trigger(
        db,
        order_operation_id=context.operation.id,
        trigger_event_type=trigger_event_type,
    )
    if request is None:
        request, _ = _create_request_row(
            db,
            operation=context.operation,
            trigger_event_type=trigger_event_type,
            settings=runtime_settings,
        )
    elif request.send_requested_at is not None or request.notification_id is not None:
        return False

    response = send_order_feedback_notification(
        context=context,
        route=route,
        feedback_url=request.public_url,
        trigger_event_type=trigger_event_type,
        provider=provider,
        **({"handoff_db": db} if defer else {}),
    )
    if response is None:
        request.status = "send_failed"
        request.last_error = "ymir_notification_request_failed"
        return False

    requested_at = _now()
    request.status = "send_requested"
    request.send_requested_at = requested_at
    request.last_error = None
    notification_id = response.get("notification_id")
    if notification_id:
        request.notification_id = UUID(str(notification_id))
    if response.get("status") == "sent":
        request.sent_at = requested_at
        request.status = "sent"

    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=context.operation.id,
            event_type="order_feedback_notification_requested",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=trigger_event_type,
        ),
    )
    return True


def _create_request_row(
    db: Session,
    *,
    operation: OrderOperation,
    trigger_event_type: str,
    settings: RuntimeSettings,
) -> tuple[OrderFeedbackRequest, str]:
    token = secrets.token_urlsafe(32)
    created_at = _now()
    row = OrderFeedbackRequest(
        order_operation_id=operation.id,
        trigger_event_type=trigger_event_type[:80] if trigger_event_type else "manual",
        token_hash=_token_hash(token),
        public_url=_public_url(token, settings),
        status="created",
        expires_at=created_at + timedelta(days=settings.order_feedback_token_ttl_days),
    )
    db.add(row)
    db.flush()
    return row, token


def _get_latest_request_for_trigger(
    db: Session,
    *,
    order_operation_id: UUID,
    trigger_event_type: str,
) -> OrderFeedbackRequest | None:
    return db.scalar(
        select(OrderFeedbackRequest)
        .where(
            OrderFeedbackRequest.order_operation_id == order_operation_id,
            OrderFeedbackRequest.trigger_event_type == trigger_event_type,
        )
        .order_by(OrderFeedbackRequest.created_at.desc())
    )


def get_public_order_feedback_context(db: Session, *, token: str) -> PublicOrderFeedbackContextResponse:
    request = _get_request_by_token(db, token)
    _raise_if_expired(request)
    operation = db.get(OrderOperation, request.order_operation_id)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    if request.opened_at is None and request.status in {"created", "send_requested", "sent"}:
        request.opened_at = _now()
        request.status = "opened"
        db.commit()
        db.refresh(request)

    response = _get_response_for_request(db, request.id)
    lines = list(
        db.scalars(
            select(OrderOperationLine)
            .where(OrderOperationLine.order_operation_id == operation.id)
            .order_by(OrderOperationLine.created_at.asc())
        )
    )
    return PublicOrderFeedbackContextResponse(
        feedback_request_id=request.id,
        order_reference=operation.external_order_ref,
        customer_display_name=operation.customer_name_snapshot,
        storefront_code=operation.storefront_code,
        channel_code=operation.channel_code,
        route_code=operation.route_code,
        status=request.status,
        expires_at=request.expires_at,
        submitted_at=response.submitted_at if response else None,
        lines=[
            PublicOrderFeedbackLineResponse(
                product_name_snapshot=line.product_name_snapshot,
                variant_name_snapshot=line.variant_name_snapshot,
                quantity_ordered=line.quantity_ordered,
            )
            for line in lines
        ],
    )


def submit_public_order_feedback(
    db: Session,
    *,
    token: str,
    overall_rating: int,
    delivery_rating: int | None = None,
    order_quality_rating: int | None = None,
    packaging_rating: int | None = None,
    item_accuracy_rating: int | None = None,
    issue_category: str | None = None,
    comments: str | None = None,
    customer_user_agent: str | None = None,
    customer_ip: str | None = None,
) -> PublicOrderFeedbackSubmitResponse:
    request = _get_request_by_token(db, token)
    _raise_if_expired(request)
    if _get_response_for_request(db, request.id) is not None or request.status == "submitted":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="feedback already submitted")

    submitted_at = _now()
    row = OrderFeedbackResponse(
        order_operation_id=request.order_operation_id,
        feedback_request_id=request.id,
        overall_rating=_validate_rating(overall_rating, field_name="overall_rating", required=True),
        delivery_rating=_validate_rating(delivery_rating, field_name="delivery_rating"),
        order_quality_rating=_validate_rating(order_quality_rating, field_name="order_quality_rating"),
        packaging_rating=_validate_rating(packaging_rating, field_name="packaging_rating"),
        item_accuracy_rating=_validate_rating(item_accuracy_rating, field_name="item_accuracy_rating"),
        issue_category=_clean_text(issue_category, 120),
        comments=_clean_text(comments, 3000),
        needs_followup=_needs_followup(
            overall_rating=overall_rating,
            delivery_rating=delivery_rating,
            order_quality_rating=order_quality_rating,
            packaging_rating=packaging_rating,
            item_accuracy_rating=item_accuracy_rating,
            issue_category=issue_category,
        ),
        submitted_at=submitted_at,
        customer_user_agent=_clean_text(customer_user_agent, 500),
        customer_ip_hash=_ip_hash(customer_ip),
    )
    request.status = "submitted"
    request.submitted_at = submitted_at
    db.add(row)
    db.flush()
    media_rows = list(
        db.scalars(
            select(OrderFeedbackMedia)
            .where(
                OrderFeedbackMedia.feedback_request_id == request.id,
                OrderFeedbackMedia.feedback_response_id.is_(None),
                OrderFeedbackMedia.upload_status == "uploaded",
            )
            .order_by(OrderFeedbackMedia.created_at.asc())
        )
    )
    for media in media_rows:
        media.feedback_response_id = row.id
    db.commit()
    db.refresh(row)
    return PublicOrderFeedbackSubmitResponse(
        ok=True,
        feedback_response_id=row.id,
        status="submitted",
        submitted_at=row.submitted_at,
    )


def upload_public_order_feedback_media(
    db: Session,
    *,
    token: str,
    file_name: str,
    content_type: str | None,
    payload: bytes,
) -> PublicOrderFeedbackMediaUploadResponse:
    request = _get_request_by_token(db, token)
    _raise_if_expired(request)
    if _get_response_for_request(db, request.id) is not None or request.status == "submitted":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="feedback already submitted")

    existing_count = int(
        db.scalar(
            select(func.count())
            .select_from(OrderFeedbackMedia)
            .where(
                OrderFeedbackMedia.feedback_request_id == request.id,
                OrderFeedbackMedia.upload_status == "uploaded",
            )
        )
        or 0
    )
    if existing_count >= MAX_ORDER_FEEDBACK_MEDIA_COUNT:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"feedback media limit reached; upload at most {MAX_ORDER_FEEDBACK_MEDIA_COUNT} files",
        )

    normalized_content_type = _normalize_feedback_media_content_type(file_name=file_name, content_type=content_type)
    stored = store_order_feedback_media_file(
        feedback_request_id=str(request.id),
        file_name=file_name,
        content_type=normalized_content_type,
        payload=payload,
    )
    row = OrderFeedbackMedia(
        order_operation_id=request.order_operation_id,
        feedback_request_id=request.id,
        media_kind=_feedback_media_kind(normalized_content_type),
        file_name=_clean_text(file_name, 255),
        content_type=normalized_content_type,
        byte_size=len(payload),
        storage_key=stored.storage_key,
        storage_url=stored.storage_url,
        upload_status="uploaded",
        uploaded_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return PublicOrderFeedbackMediaUploadResponse(ok=True, media=_serialize_media(row))


def get_order_feedback_summary(db: Session, *, order_operation_id: UUID) -> OrderFeedbackSummaryResponse:
    request = db.scalar(
        select(OrderFeedbackRequest)
        .where(OrderFeedbackRequest.order_operation_id == order_operation_id)
        .order_by(OrderFeedbackRequest.created_at.desc())
    )
    if request is None:
        return OrderFeedbackSummaryResponse()
    response = _get_response_for_request(db, request.id)
    media_rows = list(
        db.scalars(
            select(OrderFeedbackMedia)
            .where(OrderFeedbackMedia.feedback_request_id == request.id, OrderFeedbackMedia.upload_status == "uploaded")
            .order_by(OrderFeedbackMedia.created_at.asc())
        )
    )
    return OrderFeedbackSummaryResponse(
        request=OrderFeedbackRequestSummaryResponse(
            id=request.id,
            status=request.status,
            public_url=request.public_url,
            sent_at=request.sent_at,
            opened_at=request.opened_at,
            submitted_at=request.submitted_at,
            expires_at=request.expires_at,
        ),
        response=(
            OrderFeedbackResponseSummaryResponse(
                id=response.id,
                overall_rating=response.overall_rating,
                delivery_rating=response.delivery_rating,
                order_quality_rating=response.order_quality_rating,
                packaging_rating=response.packaging_rating,
                item_accuracy_rating=response.item_accuracy_rating,
                comments=response.comments,
                issue_category=response.issue_category,
                needs_followup=response.needs_followup,
                submitted_at=response.submitted_at,
            )
            if response
            else None
        ),
        media=[_serialize_media(row) for row in media_rows],
    )


def _get_request_by_token(db: Session, token: str) -> OrderFeedbackRequest:
    token = token.strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="feedback request not found")
    request = db.scalar(select(OrderFeedbackRequest).where(OrderFeedbackRequest.token_hash == _token_hash(token)))
    if request is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="feedback request not found")
    return request


def _get_response_for_request(db: Session, feedback_request_id: UUID) -> OrderFeedbackResponse | None:
    return db.scalar(
        select(OrderFeedbackResponse).where(OrderFeedbackResponse.feedback_request_id == feedback_request_id)
    )


def _serialize_media(row: OrderFeedbackMedia) -> OrderFeedbackMediaSummaryResponse:
    return OrderFeedbackMediaSummaryResponse(
        id=row.id,
        media_kind=row.media_kind,
        file_name=row.file_name,
        content_type=row.content_type,
        byte_size=row.byte_size,
        storage_url=row.storage_url,
        uploaded_at=row.uploaded_at,
    )


def _raise_if_expired(request: OrderFeedbackRequest) -> None:
    if _aware(request.expires_at) <= _now():
        request.status = "expired"
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="feedback link expired")


def _clean_text(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return cleaned[:limit]


def _needs_followup(
    *,
    overall_rating: int,
    delivery_rating: int | None,
    order_quality_rating: int | None,
    packaging_rating: int | None,
    item_accuracy_rating: int | None,
    issue_category: str | None,
) -> bool:
    ratings = [overall_rating, delivery_rating, order_quality_rating, packaging_rating, item_accuracy_rating]
    return any(rating is not None and rating <= 2 for rating in ratings) or bool(issue_category and issue_category.strip())
