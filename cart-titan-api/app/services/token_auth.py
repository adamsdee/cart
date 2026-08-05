from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status

from app.config import RuntimeSettings
from app.models.auth import AuthUser
from app.services.auth_bootstrap import permission_keys_for_user


@dataclass(frozen=True)
class AuthContext:
    user_id: int
    email: str
    name: str
    provider_code: str | None
    role_codes: tuple[str, ...]
    permissions: frozenset[str]


def issue_token(user: AuthUser, settings: RuntimeSettings) -> str:
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.auth_token_ttl_minutes)
    payload = {
        "sub": user.id,
        "email": user.email,
        "exp": int(expires_at.timestamp()),
    }
    return _encode_signed_payload(payload, settings.auth_jwt_secret)


def decode_token(token: str, settings: RuntimeSettings) -> dict:
    try:
        payload_b64, signature_b64 = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid authentication token") from exc

    expected_signature = _sign(payload_b64.encode("utf-8"), settings.auth_jwt_secret)
    actual_signature = _urlsafe_b64decode(signature_b64)
    if not hmac.compare_digest(expected_signature, actual_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid authentication token")

    payload = json.loads(_urlsafe_b64decode(payload_b64).decode("utf-8"))
    expires_at = int(payload.get("exp", 0))
    if expires_at <= int(datetime.now(UTC).timestamp()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="authentication token expired")
    return payload


def build_auth_context(user: AuthUser) -> AuthContext:
    role_codes = tuple(sorted(role.code for role in user.roles))
    return AuthContext(
        user_id=user.id,
        email=user.email,
        name=user.name,
        provider_code=user.provider_code,
        role_codes=role_codes,
        permissions=frozenset(permission_keys_for_user(user)),
    )


def _encode_signed_payload(payload: dict, secret: str) -> str:
    payload_json = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _urlsafe_b64encode(payload_json)
    signature = _sign(payload_b64.encode("utf-8"), secret)
    return f"{payload_b64}.{_urlsafe_b64encode(signature)}"


def _sign(value: bytes, secret: str) -> bytes:
    return hmac.new(secret.encode("utf-8"), value, hashlib.sha256).digest()


def _urlsafe_b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("utf-8").rstrip("=")


def _urlsafe_b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(f"{value}{padding}")
