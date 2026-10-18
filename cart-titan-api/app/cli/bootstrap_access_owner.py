"""Bind the explicitly approved first owner once, through the normal release."""

import argparse
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models.auth import AuthUser
from app.services.staff_access import record_change
from app.services.token_auth import build_auth_context


def bind_owner(db, email: str):
    # Lock existing staff rows so concurrent bootstrap invocations agree on one owner.
    users = list(db.scalars(select(AuthUser).order_by(AuthUser.id).with_for_update()))
    owners = [u for u in users if u.access_owner]
    if owners:
        if (
            len(owners) != 1
            or owners[0].email.lower() != email.lower()
            or not owners[0].is_active
        ):
            raise RuntimeError(
                "Existing owner does not match approved active account; refusing reassignment"
            )
        return
    user = next((u for u in users if u.email.lower() == email.lower()), None)
    if user is None or not user.is_active:
        raise RuntimeError(
            "Approved owner must already have an active application account"
        )
    from app.services.staff_access import snapshot

    before = snapshot(user)
    user.access_owner = True
    user.access_managed = True
    record_change(db, user, build_auth_context(user), "owner_initialized", before)
    db.commit()


def grant_initial_team(db, owner_email: str, emails: list[str]):
    """Apply the owner-approved initial roster once; never undo later revocations."""
    import secrets
    from app.models.auth import AuthAccessEvent
    from app.services.passwords import hash_password
    from app.services.staff_access import snapshot

    owner = db.scalar(
        select(AuthUser).where(AuthUser.access_owner.is_(True)).with_for_update()
    )
    if not owner or not owner.is_active or owner.email != owner_email:
        raise RuntimeError("Approved active owner required for initial team grant")
    for email in sorted(set(value.strip().lower() for value in emails)):
        if email == owner.email:
            raise RuntimeError("Owner is not part of the delegated tech roster")
        user = db.scalar(
            select(AuthUser).where(AuthUser.email == email).with_for_update()
        )
        if user and db.scalar(
            select(AuthAccessEvent.id).where(
                AuthAccessEvent.user_id == user.id,
                AuthAccessEvent.action == "initial_team_granted",
            )
        ):
            continue
        if user and (not user.is_active or user.provider_code):
            raise RuntimeError(
                "Initial roster contains an inactive or provider account; review required"
            )
        before = snapshot(user) if user else {}
        if user is None:
            user = AuthUser(
                email=email,
                name=email.split("@")[0].capitalize(),
                first_name=email.split("@")[0].capitalize(),
                password_hash=hash_password(secrets.token_urlsafe(48)),
                zoho_approved=True,
                is_active=True,
                created_by=owner.email,
                invite_status="zoho_ready",
            )
            db.add(user)
            db.flush()
        user.access_manager = True
        user.access_managed = True
        user.access_version += 1
        record_change(
            db, user, build_auth_context(owner), "initial_team_granted", before
        )
    db.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--manager-email", action="append", default=[])
    args = parser.parse_args()
    with SessionLocal() as db:
        bind_owner(db, args.email.strip().lower())
        if args.manager_email:
            grant_initial_team(db, args.email.strip().lower(), args.manager_email)
    print("Approved owner binding verified")


if __name__ == "__main__":
    main()
