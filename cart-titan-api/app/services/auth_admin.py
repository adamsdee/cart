from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.domain.rbac import ROLE_DEFINITIONS
from app.models.auth import AuthUser
from app.repositories.auth import get_roles_by_codes, get_user_by_email
from app.services.passwords import hash_password
from app.services.token_auth import AuthContext


def create_auth_user(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    email = str(payload.get("email", "")).strip().lower()
    name = str(payload.get("name", "")).strip()
    password = str(payload.get("password", "")).strip()
    raw_role_codes = payload.get("role_codes")
    provider_code_raw = payload.get("provider_code")
    provider_code = str(provider_code_raw).strip() if provider_code_raw is not None else None
    is_active = bool(payload.get("is_active", True))

    if not email or not name or not password:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="email, name, and password are required")
    if "@" not in email:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="email must be a valid email address")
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

    user = AuthUser(
        email=email,
        name=name,
        password_hash=hash_password(password),
        provider_code=provider_code or None,
        is_active=is_active,
    )
    for role_code in role_codes:
        user.roles.append(role_map[role_code])
    db.add(user)
    db.flush()
    db.commit()
    return _serialize_auth_user(user, created_by=auth.email)


def get_auth_user_role_options() -> dict:
    return {
        "role_options": [
            {"value": definition.code, "label": definition.label, "description": definition.description}
            for definition in ROLE_DEFINITIONS
        ]
    }


def _serialize_auth_user(user: AuthUser, *, created_by: str) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "provider_code": user.provider_code,
        "is_active": user.is_active,
        "role_codes": sorted(role.code for role in user.roles),
        "created_by": created_by,
    }
