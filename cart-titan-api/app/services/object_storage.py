from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import mimetypes
import re
from urllib.parse import quote
from uuid import uuid4

from fastapi import HTTPException, status

from app.config import RuntimeSettings, get_settings


MAX_PROVIDER_CONTRACT_BYTES = 10 * 1024 * 1024
MAX_ORDER_FEEDBACK_IMAGE_BYTES = 8 * 1024 * 1024
MAX_ORDER_FEEDBACK_VIDEO_BYTES = 50 * 1024 * 1024
ALLOWED_PROVIDER_CONTRACT_CONTENT_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
}
ALLOWED_ORDER_FEEDBACK_IMAGE_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_ORDER_FEEDBACK_VIDEO_CONTENT_TYPES = {"video/mp4", "video/quicktime", "video/webm"}
ALLOWED_ORDER_FEEDBACK_MEDIA_CONTENT_TYPES = (
    ALLOWED_ORDER_FEEDBACK_IMAGE_CONTENT_TYPES | ALLOWED_ORDER_FEEDBACK_VIDEO_CONTENT_TYPES
)


@dataclass(frozen=True)
class StoredObject:
    storage_key: str
    storage_url: str


def store_provider_contract_file(
    *,
    provider_code: str,
    file_name: str,
    content_type: str | None,
    payload: bytes,
    settings: RuntimeSettings | None = None,
) -> StoredObject:
    active_settings = settings or get_settings()
    _ensure_storage_is_configured(active_settings)
    normalized_content_type = _normalize_contract_content_type(file_name=file_name, content_type=content_type)
    if len(payload) > MAX_PROVIDER_CONTRACT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="contract file is too large; keep it under 10 MB",
        )
    storage_key = _build_provider_contract_storage_key(
        prefix=active_settings.object_storage_prefix,
        provider_code=provider_code,
        file_name=file_name,
    )
    client = _build_object_storage_client(active_settings)
    client.put_object(
        Bucket=active_settings.object_storage_bucket,
        Key=storage_key,
        Body=payload,
        ContentType=normalized_content_type,
    )
    return StoredObject(
        storage_key=storage_key,
        storage_url=_build_public_storage_url(active_settings, storage_key),
    )


def store_order_feedback_media_file(
    *,
    feedback_request_id: str,
    file_name: str,
    content_type: str | None,
    payload: bytes,
    settings: RuntimeSettings | None = None,
) -> StoredObject:
    normalized_content_type = _normalize_feedback_media_content_type(file_name=file_name, content_type=content_type)
    limit = (
        MAX_ORDER_FEEDBACK_VIDEO_BYTES
        if normalized_content_type in ALLOWED_ORDER_FEEDBACK_VIDEO_CONTENT_TYPES
        else MAX_ORDER_FEEDBACK_IMAGE_BYTES
    )
    if len(payload) > limit:
        media_label = "video" if normalized_content_type in ALLOWED_ORDER_FEEDBACK_VIDEO_CONTENT_TYPES else "image"
        limit_mb = limit // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"feedback {media_label} is too large; keep it under {limit_mb} MB",
        )

    active_settings = settings or get_settings()
    _ensure_storage_is_configured(active_settings)
    storage_key = _build_order_feedback_media_storage_key(
        prefix=active_settings.object_storage_prefix,
        feedback_request_id=feedback_request_id,
        file_name=file_name,
    )
    client = _build_object_storage_client(active_settings)
    client.put_object(
        Bucket=active_settings.object_storage_bucket,
        Key=storage_key,
        Body=payload,
        ContentType=normalized_content_type,
    )
    return StoredObject(
        storage_key=storage_key,
        storage_url=_build_public_storage_url(active_settings, storage_key),
    )


def _ensure_storage_is_configured(settings: RuntimeSettings) -> None:
    missing = [
        key
        for key, value in (
            ("object_storage_endpoint", settings.object_storage_endpoint),
            ("object_storage_bucket", settings.object_storage_bucket),
            ("object_storage_access_key_id", settings.object_storage_access_key_id),
            ("object_storage_secret_access_key", settings.object_storage_secret_access_key),
        )
        if not value
    ]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"object storage is not configured for contract uploads ({', '.join(missing)})",
        )


def _normalize_contract_content_type(*, file_name: str, content_type: str | None) -> str:
    guessed_content_type = content_type or mimetypes.guess_type(file_name)[0] or "application/octet-stream"
    if guessed_content_type not in ALLOWED_PROVIDER_CONTRACT_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="only PDF or image contract files are allowed",
        )
    return guessed_content_type


def _normalize_feedback_media_content_type(*, file_name: str, content_type: str | None) -> str:
    guessed_content_type = content_type or mimetypes.guess_type(file_name)[0] or "application/octet-stream"
    if guessed_content_type not in ALLOWED_ORDER_FEEDBACK_MEDIA_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="only JPG, PNG, WEBP, MP4, MOV, or WEBM feedback files are allowed",
        )
    return guessed_content_type


def _feedback_media_kind(content_type: str) -> str:
    if content_type in ALLOWED_ORDER_FEEDBACK_VIDEO_CONTENT_TYPES:
        return "video"
    return "image"


def _build_provider_contract_storage_key(*, prefix: str, provider_code: str, file_name: str) -> str:
    extension = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else "bin"
    safe_stem = re.sub(r"[^a-z0-9]+", "-", file_name.rsplit(".", 1)[0].lower()).strip("-") or "contract"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    normalized_prefix = prefix.strip("/")
    key_parts = [part for part in (normalized_prefix, "provider-contracts", provider_code, f"{stamp}-{uuid4().hex}-{safe_stem}.{extension}") if part]
    return "/".join(key_parts)


def _build_order_feedback_media_storage_key(*, prefix: str, feedback_request_id: str, file_name: str) -> str:
    extension = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else "bin"
    safe_stem = re.sub(r"[^a-z0-9]+", "-", file_name.rsplit(".", 1)[0].lower()).strip("-") or "feedback"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    normalized_prefix = prefix.strip("/")
    key_parts = [
        part
        for part in (
            normalized_prefix,
            "order-feedback",
            feedback_request_id,
            f"{stamp}-{uuid4().hex}-{safe_stem}.{extension}",
        )
        if part
    ]
    return "/".join(key_parts)


def _build_object_storage_client(settings: RuntimeSettings):
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=settings.object_storage_endpoint,
        aws_access_key_id=settings.object_storage_access_key_id,
        aws_secret_access_key=settings.object_storage_secret_access_key,
        region_name=settings.object_storage_region,
        config=Config(s3={"addressing_style": "path" if settings.object_storage_use_path_style else "virtual"}),
    )


def _build_public_storage_url(settings: RuntimeSettings, storage_key: str) -> str:
    if settings.object_storage_public_base_url:
        return f"{settings.object_storage_public_base_url.rstrip('/')}/{quote(storage_key, safe='/')}"
    return f"{settings.object_storage_endpoint.rstrip('/')}/{quote(settings.object_storage_bucket)}/{quote(storage_key, safe='/')}"
