from __future__ import annotations

import re
import secrets
import smtplib
import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime
from email.message import EmailMessage

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.rbac import ROLE_DEFINITIONS
from app.models.auth import AuthUser
from app.repositories.auth import get_roles_by_codes, get_user_by_email, list_users
from app.services.passwords import hash_password
from app.services.token_auth import AuthContext

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PASSWORD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*"


def create_auth_user(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    if get_settings().zoho_enabled and "provider_user" not in payload.get("role_codes", []):
        raise HTTPException(422, "Use Zoho staff onboarding")
    if any(key in payload for key in ("access_owner", "access_manager", "zoho_approved", "zoho_subject", "zoho_issuer")):
        raise HTTPException(422, "Protected access fields are not accepted here")
    email = _clean_email(payload.get("email"))
    first_name = _clean_required_text(payload.get("first_name"), field_name="first_name")
    last_name = _clean_required_text(payload.get("last_name"), field_name="last_name")
    name = f"{first_name} {last_name}".strip()
    raw_role_codes = payload.get("role_codes")
    provider_code_raw = payload.get("provider_code")
    provider_code = str(provider_code_raw).strip() if provider_code_raw is not None else None
    is_active = bool(payload.get("is_active", True))
    send_welcome_email = bool(payload.get("send_welcome_email", True))
    generate_password = bool(payload.get("generate_password", True))

    if not isinstance(raw_role_codes, list) or not raw_role_codes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="role_codes must be a non-empty list")

    role_codes = sorted({str(code).strip() for code in raw_role_codes if str(code).strip()})
    if not role_codes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="role_codes must include at least one valid role")

    if get_user_by_email(db, email) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="user already exists")

    role_map = {row.code: row for row in get_roles_by_codes(db, role_codes)}
    unknown_role_codes = [code for code in role_codes if code not in role_map]
    if unknown_role_codes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"unknown role_codes: {', '.join(unknown_role_codes)}",
        )

    password_draft_token = str(payload.get("password_draft_token") or "").strip()
    if password_draft_token:
        password_draft = _parse_password_draft_token(password_draft_token)
        expected = {
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
            "role_codes": role_codes,
        }
        if any(password_draft.get(key) != value for key, value in expected.items()):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="password draft does not match current form state")
        temporary_password = str(password_draft["temporary_password"])
    else:
        temporary_password = _generate_password() if generate_password else _clean_required_text(payload.get("password"), field_name="password")

    user = AuthUser(
        email=email,
        first_name=first_name,
        last_name=last_name,
        name=name,
        password_hash=hash_password(temporary_password),
        provider_code=provider_code or None,
        is_active=is_active,
        created_by=auth.email,
        invite_status="pending" if send_welcome_email else None,
    )
    for role_code in role_codes:
        user.roles.append(role_map[role_code])
    db.add(user)
    db.flush()

    email_result = {"status": "not_requested"} if not send_welcome_email else _send_welcome_email(email=email, first_name=first_name, temporary_password=temporary_password)
    if email_result["status"] == "sent":
        user.invite_status = "invited"
        user.invite_sent_at = datetime.now(UTC)
    elif send_welcome_email:
        user.invite_status = "email_failed"

    from app.services.staff_access import record_change
    record_change(db, user, auth, "legacy_user_created", {})
    db.commit()
    db.refresh(user)
    return _serialize_auth_user(user, created_by=auth.email, temporary_password=temporary_password, welcome_email=email_result)


def get_auth_user_role_options() -> dict:
    return {
        "role_options": [
            {"value": definition.code, "label": definition.label, "description": definition.description}
            for definition in ROLE_DEFINITIONS
        ],
        "password_policy": {
            "min_length": 12,
            "generated_server_side": True,
        },
        "can_send_welcome_email": True,
    }


def generate_password_draft(payload: dict) -> dict:
    email = _clean_email(payload.get("email"))
    first_name = _clean_required_text(payload.get("first_name"), field_name="first_name")
    last_name = _clean_required_text(payload.get("last_name"), field_name="last_name")
    raw_role_codes = payload.get("role_codes")
    if not isinstance(raw_role_codes, list) or not raw_role_codes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="role_codes must be a non-empty list")
    role_codes = sorted({str(code).strip() for code in raw_role_codes if str(code).strip()})
    if not role_codes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="role_codes must include at least one valid role")
    temporary_password = _generate_password()
    token = _build_password_draft_token(
        {
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
            "role_codes": role_codes,
            "temporary_password": temporary_password,
            "issued_at": datetime.now(UTC).isoformat(),
        }
    )
    return {
        "draft_token": token,
        "temporary_password": temporary_password,
    }


def get_auth_user_directory(
    db: Session,
    *,
    search: str | None = None,
    role_code: str | None = None,
    status_filter: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict:
    items, total = list_users(db, search=search, role_code=role_code, status=status_filter, limit=limit, offset=offset)
    active_admin_ids = [user.id for user in items if _is_admin_capable(user) and user.is_active]
    if total > len(items):
        all_items, _ = list_users(db, limit=1000, offset=0)
        active_admin_ids = [user.id for user in all_items if _is_admin_capable(user) and user.is_active]

    return {
        "items": [_serialize_directory_user(user, active_admin_count=len(active_admin_ids)) for user in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def record_login(db: Session, user: AuthUser) -> None:
    user.last_login_at = datetime.now(UTC)
    db.add(user)
    db.commit()


def _serialize_directory_user(user: AuthUser, *, active_admin_count: int) -> dict:
    protected_admin = _is_admin_capable(user) and user.is_active and active_admin_count <= 1
    role_codes = sorted(role.code for role in user.roles)
    return {
        "access_owner": user.access_owner,
        "access_manager": user.access_manager,
        "zoho_approved": user.zoho_approved,
        "access_version": user.access_version,
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "full_name": user.name,
        "email": user.email,
        "role_codes": role_codes,
        "primary_role_code": role_codes[0] if role_codes else None,
        "status": _user_status(user),
        "is_active": user.is_active,
        "is_protected_admin": protected_admin,
        "can_deactivate": not protected_admin,
        "can_delete": False,
        "created_at": user.created_at,
        "created_by": user.created_by,
        "last_login_at": user.last_login_at,
        "invite_sent_at": user.invite_sent_at,
    }


def _serialize_auth_user(user: AuthUser, *, created_by: str, temporary_password: str, welcome_email: dict) -> dict:
    return {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "name": user.name,
        "full_name": user.name,
        "email": user.email,
        "provider_code": user.provider_code,
        "is_active": user.is_active,
        "status": _user_status(user),
        "role_codes": sorted(role.code for role in user.roles),
        "created_by": created_by,
        "created_at": user.created_at,
        "temporary_password": temporary_password,
        "welcome_email": welcome_email,
    }


def _clean_email(raw_value) -> str:
    value = str(raw_value or "").strip().lower()
    if not value or not EMAIL_PATTERN.match(value):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Enter a valid email address.")
    return value


def _clean_required_text(raw_value, *, field_name: str) -> str:
    value = str(raw_value or "").strip()
    if not value:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} is required")
    return value


def _generate_password(length: int = 14) -> str:
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


def _send_welcome_email(*, email: str, first_name: str, temporary_password: str) -> dict:
    settings = get_settings()
    if not settings.mail_smtp_host or not settings.mail_from_email:
        return {"status": "failed", "reason": "provider_unavailable"}

    message = EmailMessage()
    message["Subject"] = "Your BuyBetter Cart Titan account"
    message["From"] = f"{settings.mail_from_name} <{settings.mail_from_email}>"
    message["To"] = email
    message.set_content(
        "\n".join(
            [
                f"Hi {first_name},",
                "",
                "Your BuyBetter Cart Titan account is ready.",
                f"Login URL: {settings.app_base_url}",
                f"Email: {email}",
                f"Temporary password: {temporary_password}",
                "",
                "Please sign in and change your password after first login.",
                "If you need help, contact BuyBetter operations.",
            ]
        )
    )

    try:
        with smtplib.SMTP(settings.mail_smtp_host, settings.mail_smtp_port, timeout=10) as smtp:
            if settings.mail_smtp_use_tls:
                smtp.starttls()
            if settings.mail_smtp_username and settings.mail_smtp_password:
                smtp.login(settings.mail_smtp_username, settings.mail_smtp_password)
            smtp.send_message(message)
    except Exception:
        return {"status": "failed", "reason": "provider_unavailable"}

    return {"status": "sent", "sent_at": datetime.now(UTC).isoformat()}


def _is_admin_capable(user: AuthUser) -> bool:
    return any(permission.key == "admin.settings" for role in user.roles for permission in role.permissions)


def _user_status(user: AuthUser) -> str:
    if not user.is_active:
        return "inactive"
    if user.invite_status == "invited" and user.last_login_at is None:
        return "invited"
    return "active"


def _build_password_draft_token(payload: dict) -> str:
    encoded = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")).decode("ascii")
    signature = _sign_value(encoded)
    return f"{encoded}.{signature}"


def _parse_password_draft_token(token: str) -> dict:
    try:
        encoded, signature = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid password draft token") from exc
    expected = _sign_value(encoded)
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid password draft token")
    try:
        return json.loads(base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid password draft token") from exc


def _sign_value(value: str) -> str:
    secret = get_settings().auth_jwt_secret.encode("utf-8")
    return hmac.new(secret, value.encode("utf-8"), hashlib.sha256).hexdigest()
