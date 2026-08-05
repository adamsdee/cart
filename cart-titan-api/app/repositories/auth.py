from __future__ import annotations

from sqlalchemy import func, select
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


def list_users(
    db: Session,
    *,
    search: str | None = None,
    role_code: str | None = None,
    status: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> tuple[list[AuthUser], int]:
    query = select(AuthUser).distinct().order_by(AuthUser.created_at.desc(), AuthUser.id.desc())
    count_query = select(func.count(func.distinct(AuthUser.id)))

    if role_code:
        query = query.join(AuthUser.roles).where(AuthRole.code == role_code)
        count_query = count_query.select_from(AuthUser).join(AuthUser.roles).where(AuthRole.code == role_code)
    else:
        count_query = count_query.select_from(AuthUser)

    if status == "active":
        query = query.where(AuthUser.is_active.is_(True))
        count_query = count_query.where(AuthUser.is_active.is_(True))
    elif status == "inactive":
        query = query.where(AuthUser.is_active.is_(False))
        count_query = count_query.where(AuthUser.is_active.is_(False))
    elif status == "invited":
        query = query.where(AuthUser.invite_status == "invited")
        count_query = count_query.where(AuthUser.invite_status == "invited")

    if search:
        normalized = f"%{search.strip().lower()}%"
        query = query.where(
            func.lower(AuthUser.email).like(normalized)
            | func.lower(AuthUser.name).like(normalized)
            | func.lower(func.coalesce(AuthUser.first_name, "")).like(normalized)
            | func.lower(func.coalesce(AuthUser.last_name, "")).like(normalized)
        )
        count_query = count_query.where(
            func.lower(AuthUser.email).like(normalized)
            | func.lower(AuthUser.name).like(normalized)
            | func.lower(func.coalesce(AuthUser.first_name, "")).like(normalized)
            | func.lower(func.coalesce(AuthUser.last_name, "")).like(normalized)
        )

    items = list(db.scalars(query.limit(limit).offset(offset)))
    total = int(db.scalar(count_query) or 0)
    return items, total
