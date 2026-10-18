"""Explicit staff administration; business roles cannot confer this authority."""

from datetime import UTC, datetime

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.auth import AuthAccessEvent, AuthRole, AuthSession, AuthUser
from app.services.token_auth import AuthContext


class AccessChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(ge=0)
    access_manager: StrictBool | None = None
    zoho_approved: StrictBool | None = None
    role_codes: list[str] | None = None
    is_active: StrictBool | None = None


def snapshot(user: AuthUser) -> dict:
    return {
        "role_codes": sorted(r.code for r in user.roles),
        "is_active": user.is_active,
        "access_manager": user.access_manager,
        "access_owner": user.access_owner,
        "zoho_approved": user.zoho_approved,
        "version": user.access_version,
    }


def record_change(
    db: Session, user: AuthUser, auth: AuthContext, action: str, before: dict
):
    db.add(
        AuthAccessEvent(
            user_id=user.id,
            actor_id=auth.user_id,
            actor_email=auth.email,
            action=action,
            before=before,
            after=snapshot(user),
        )
    )


def change_access(
    db: Session, auth: AuthContext, user_id: int, change: AccessChange
) -> dict:
    # Serialize actors and targets in stable order: a manager revoked concurrently
    # cannot authorize a later change using a previously resolved AuthContext.
    locked = {
        u.id: u
        for u in db.scalars(
            select(AuthUser)
            .where(AuthUser.id.in_(sorted({auth.user_id, user_id})))
            .order_by(AuthUser.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    actor, target = locked.get(auth.user_id), locked.get(user_id)
    if (
        not actor
        or not actor.is_active
        or not (actor.access_owner or actor.access_manager)
    ):
        raise HTTPException(403, "Staff access management required")
    if target is None:
        raise HTTPException(404, "User not found")
    if target.access_owner:
        raise HTTPException(403, "The owner account cannot be changed here")
    if actor.id == target.id:
        raise HTTPException(403, "Another access manager must change your access")
    if change.access_manager is not None and not actor.access_owner:
        raise HTTPException(403, "Only the owner can grant or remove access management")
    if (
        target.access_manager
        and change.is_active is not None
        and not actor.access_owner
    ):
        raise HTTPException(
            403, "Only the owner can disable or enable an access manager"
        )
    if not change.model_fields_set - {"version"}:
        raise HTTPException(422, "Select an access change")
    if change.role_codes is not None:
        codes = sorted(set(change.role_codes))
        roles = list(db.scalars(select(AuthRole).where(AuthRole.code.in_(codes))))
        if set(codes) != {r.code for r in roles} or "provider_user" in codes:
            raise HTTPException(422, "Choose existing internal staff roles")
    else:
        roles = None
    if change.zoho_approved is False:
        raise HTTPException(422, "Zoho accounts cannot fall back to password sign-in")
    before = snapshot(target)
    # Optimistic guard also protects SQLite and stale form submissions.
    result = db.execute(
        update(AuthUser)
        .where(AuthUser.id == target.id, AuthUser.access_version == change.version)
        .values(access_version=change.version + 1)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            409, "Access changed since this form was opened. Reload and try again."
        )
    target.access_version = change.version + 1
    target.access_managed = True
    if change.zoho_approved is True:
        target.zoho_approved = True
    if change.access_manager is not None:
        target.access_manager = change.access_manager
    if roles is not None:
        target.roles = roles
    if change.is_active is not None:
        target.is_active = change.is_active
        if not change.is_active:
            db.execute(
                update(AuthSession)
                .where(
                    AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None)
                )
                .values(revoked_at=datetime.now(UTC))
            )
    record_change(db, target, auth, "access_changed", before)
    db.commit()
    return {"id": target.id, **snapshot(target)}


def access_history(db: Session, user_id: int) -> dict:
    events = db.scalars(
        select(AuthAccessEvent)
        .where(AuthAccessEvent.user_id == user_id)
        .order_by(AuthAccessEvent.id.desc())
        .limit(100)
    )
    return {
        "items": [
            {
                "id": e.id,
                "actor": e.actor_email,
                "action": e.action,
                "before": e.before,
                "after": e.after,
                "created_at": e.created_at,
            }
            for e in events
        ]
    }


class StaffCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    email: str
    first_name: str
    last_name: str
    role_codes: list[str]


def create_zoho_staff(db: Session, auth: AuthContext, payload: StaffCreate) -> dict:
    import secrets
    from sqlalchemy.exc import IntegrityError
    from app.services.auth_admin import _clean_email, _clean_required_text
    from app.services.passwords import hash_password

    actor = db.scalar(
        select(AuthUser)
        .where(AuthUser.id == auth.user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        not actor
        or not actor.is_active
        or not (actor.access_owner or actor.access_manager)
    ):
        raise HTTPException(403, "Staff access management required")
    email = _clean_email(payload.email)
    first_name = _clean_required_text(payload.first_name, field_name="first_name")
    last_name = _clean_required_text(payload.last_name, field_name="last_name")
    if db.scalar(select(AuthUser.id).where(AuthUser.email == email)) is not None:
        raise HTTPException(409, "user already exists")
    codes = set(payload.role_codes)
    roles = list(db.scalars(select(AuthRole).where(AuthRole.code.in_(codes))))
    if codes != {r.code for r in roles} or "provider_user" in codes:
        raise HTTPException(422, "Choose existing internal staff roles")
    if not codes and not actor.access_owner:
        raise HTTPException(422, "Assign at least one staff role")
    user = AuthUser(
        email=email,
        first_name=first_name,
        last_name=last_name,
        name=f"{first_name} {last_name}",
        roles=roles,
        password_hash=hash_password(secrets.token_urlsafe(48)),
        zoho_approved=True,
        access_managed=True,
        is_active=True,
        created_by=actor.email,
        invite_status="zoho_ready",
    )
    try:
        db.add(user)
        db.flush()
        record_change(db, user, auth, "staff_created", {})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "user already exists")
    return {"id": user.id, "email": user.email, "name": user.name, **snapshot(user)}
