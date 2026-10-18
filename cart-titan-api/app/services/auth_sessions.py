"""Opaque browser sessions. Only hashes of session and CSRF secrets are persisted."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.config import RuntimeSettings
from app.models.auth import AuthSession, AuthUser


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def pilot_emails(settings: RuntimeSettings) -> set[str]:
    return {
        email.strip().lower()
        for email in settings.zoho_allowed_emails.split(",")
        if email.strip()
    }


def zoho_required(user: AuthUser, settings: RuntimeSettings) -> bool:
    return bool(user.zoho_approved or user.zoho_subject) or (
        settings.zoho_enabled and user.email.lower() in pilot_emails(settings)
    )


def issue_session(
    db: Session,
    user: AuthUser,
    settings: RuntimeSettings,
    *,
    auth_method: Literal["password", "zoho", "deployment_probe"],
) -> tuple[str, str]:
    now = datetime.now(UTC)
    ttl = (
        min(settings.auth_token_ttl_minutes, 15)
        if auth_method == "deployment_probe"
        else settings.auth_token_ttl_minutes
    )
    token, csrf = "ct1_" + secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            token_hash=fingerprint(token),
            user_id=user.id,
            csrf_hash=fingerprint(csrf),
            password_fingerprint=fingerprint(user.password_hash),
            auth_method=auth_method,
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(minutes=ttl),
        )
    )
    db.commit()
    return token, csrf


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def session_user(
    db: Session, token: str, settings: RuntimeSettings, *, csrf: str | None = None
) -> AuthUser:
    row = db.get(AuthSession, fingerprint(token))
    now = datetime.now(UTC)
    user = db.get(AuthUser, row.user_id) if row else None
    invalid = not row or row.revoked_at or not user or not user.is_active
    if not invalid:
        invalid = (
            _utc(row.expires_at) <= now
            or _utc(row.last_seen_at)
            + timedelta(minutes=settings.auth_session_idle_minutes)
            <= now
            or row.password_fingerprint != fingerprint(user.password_hash)
            or (
                zoho_required(user, settings)
                and row.auth_method not in {"zoho", "deployment_probe"}
            )
            or (
                row.auth_method == "zoho"
                and (
                    not settings.zoho_enabled
                    or not (user.zoho_approved or user.email.lower() in pilot_emails(settings))
                )
            )
        )
    if invalid:
        if row and not row.revoked_at:
            row.revoked_at = now
            db.commit()
        raise HTTPException(401, "authentication session expired or revoked")
    if csrf is not None and not hmac.compare_digest(row.csrf_hash, fingerprint(csrf)):
        raise HTTPException(403, "csrf validation failed")
    row.last_seen_at = now
    db.commit()
    return user


def revoke_session(db: Session, token: str) -> None:
    row = db.get(AuthSession, fingerprint(token))
    if row and not row.revoked_at:
        row.revoked_at = datetime.now(UTC)
        db.commit()
