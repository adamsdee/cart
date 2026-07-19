from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.auth import AuthPermission, AuthRole, AuthUser


def get_permissions_by_keys(db: Session, keys: list[str]) -> list[AuthPermission]:
    if not keys:
        return []
    return list(db.scalars(select(AuthPermission).where(AuthPermission.key.in_(keys))))


def get_roles_by_codes(db: Session, codes: list[str]) -> list[AuthRole]:
    if not codes:
        return []
    return list(db.scalars(select(AuthRole).where(AuthRole.code.in_(codes))))


def get_user_by_email(db: Session, email: str) -> AuthUser | None:
    return db.scalar(select(AuthUser).where(AuthUser.email == email.strip().lower()))


def get_user_by_id(db: Session, user_id: int) -> AuthUser | None:
    return db.scalar(select(AuthUser).where(AuthUser.id == user_id))
