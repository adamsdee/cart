from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import RuntimeSettings
from app.domain.rbac import PERMISSION_DEFINITIONS, ROLE_DEFINITIONS
from app.models.auth import AuthPermission, AuthRole, AuthUser
from app.repositories.auth import get_permissions_by_keys, get_roles_by_codes, get_user_by_email
from app.services.passwords import hash_password


@dataclass(frozen=True)
class BootstrapUser:
    email: str
    name: str
    password: str
    role_codes: tuple[str, ...]
    provider_code: str | None = None
    is_active: bool = True


def bootstrap_auth(db: Session, *, settings: RuntimeSettings) -> dict:
    created_permission_keys = _ensure_permissions(db)
    created_role_codes = _ensure_roles(db)
    created_user_emails, updated_user_emails = _ensure_users(db, settings.bootstrap_users_payload())
    return {
        "created_permission_keys": created_permission_keys,
        "created_role_codes": created_role_codes,
        "created_user_emails": created_user_emails,
        "updated_user_emails": updated_user_emails,
    }


def permission_check(user: AuthUser, permission_key: str) -> bool:
    return permission_key in permission_keys_for_user(user)


def permission_keys_for_user(user: AuthUser) -> set[str]:
    keys: set[str] = set()
    for role in user.roles:
        for permission in role.permissions:
            keys.add(permission.key)
    # Access administration is granted to people, never inherited from a business role.
    keys.difference_update({"staff.manage", "staff.owner"})
    if user.access_owner or user.access_manager:
        keys.add("staff.manage")
    if user.access_owner:
        keys.add("staff.owner")
    return keys


def _ensure_permissions(db: Session) -> list[str]:
    existing = {row.key: row for row in get_permissions_by_keys(db, list(PERMISSION_DEFINITIONS.keys()))}
    created_keys: list[str] = []
    for key, description in PERMISSION_DEFINITIONS.items():
        row = existing.get(key)
        if row is None:
            db.add(AuthPermission(key=key, description=description))
            created_keys.append(key)
        elif row.description != description:
            row.description = description
    db.flush()
    return created_keys


def _ensure_roles(db: Session) -> list[str]:
    existing = {row.code: row for row in get_roles_by_codes(db, [role.code for role in ROLE_DEFINITIONS])}
    created_codes: list[str] = []
    for role_definition in ROLE_DEFINITIONS:
        row = existing.get(role_definition.code)
        if row is None:
            row = AuthRole(
                code=role_definition.code,
                label=role_definition.label,
                description=role_definition.description,
            )
            db.add(row)
            db.flush()
            created_codes.append(role_definition.code)
        else:
            row.label = role_definition.label
            row.description = role_definition.description
        _sync_role_permissions(db, row, role_definition.permission_keys)
    db.flush()
    return created_codes


def _sync_role_permissions(db: Session, role: AuthRole, permission_keys: tuple[str, ...]) -> None:
    wanted = {row.key: row for row in get_permissions_by_keys(db, list(permission_keys))}
    current_keys = {permission.key for permission in role.permissions}
    for permission_key in permission_keys:
        if permission_key not in wanted:
            raise RuntimeError(f"Permission {permission_key} is missing during role bootstrap")
        if permission_key not in current_keys:
            role.permissions.append(wanted[permission_key])
    wanted_keys = set(permission_keys)
    stale_permissions = [permission for permission in role.permissions if permission.key not in wanted_keys]
    for permission in stale_permissions:
        role.permissions.remove(permission)


def _ensure_users(db: Session, raw_payload: list[dict]) -> tuple[list[str], list[str]]:
    created_emails: list[str] = []
    updated_emails: list[str] = []
    bootstrap_users = [_parse_bootstrap_user(item) for item in raw_payload]
    role_map = {row.code: row for row in get_roles_by_codes(db, sorted({code for item in bootstrap_users for code in item.role_codes}))}

    for item in bootstrap_users:
        user = get_user_by_email(db, item.email)
        if user is None:
            first_name, last_name = _split_name(item.name)
            user = AuthUser(
                email=item.email,
                first_name=first_name,
                last_name=last_name,
                name=item.name,
                password_hash=hash_password(item.password),
                provider_code=item.provider_code,
                is_active=item.is_active,
                created_by="bootstrap",
                invite_status="invited" if item.is_active else "inactive",
            )
            db.add(user)
            db.flush()
            created_emails.append(item.email)
        elif user.access_managed:
            # Once managed in Users, deployment bootstrap must not restore revoked access.
            continue
        else:
            first_name, last_name = _split_name(item.name)
            user.first_name = first_name
            user.last_name = last_name
            user.name = item.name
            user.provider_code = item.provider_code
            user.is_active = item.is_active
            if not user.created_by:
                user.created_by = "bootstrap"
            if not user.invite_status:
                user.invite_status = "invited" if item.is_active else "inactive"
            updated_emails.append(item.email)
        current_role_codes = {role.code for role in user.roles}
        for role_code in item.role_codes:
            role = role_map.get(role_code)
            if role is None:
                raise RuntimeError(f"Unknown role code in bootstrap payload: {role_code}")
            if role_code not in current_role_codes:
                user.roles.append(role)
    db.flush()
    return created_emails, updated_emails


def _parse_bootstrap_user(raw_item: dict) -> BootstrapUser:
    if not isinstance(raw_item, dict):
        raise ValueError("bootstrap user entry must be an object")
    email = str(raw_item.get("email", "")).strip().lower()
    name = str(raw_item.get("name", "")).strip()
    password = str(raw_item.get("password", "")).strip()
    raw_role_codes = raw_item.get("role_codes")
    if not email or not name or not password:
        raise ValueError("bootstrap user must include email, name, and password")
    if not isinstance(raw_role_codes, list) or not raw_role_codes:
        raise ValueError("bootstrap user must include non-empty role_codes")
    role_codes = tuple(sorted({str(code).strip() for code in raw_role_codes if str(code).strip()}))
    if not role_codes:
        raise ValueError("bootstrap user must include at least one valid role code")
    is_active = bool(raw_item.get("is_active", True))
    provider_code_raw = raw_item.get("provider_code")
    provider_code = str(provider_code_raw).strip() if provider_code_raw is not None else None
    return BootstrapUser(
        email=email,
        name=name,
        password=password,
        role_codes=role_codes,
        provider_code=provider_code or None,
        is_active=is_active,
    )


def _split_name(name: str) -> tuple[str, str | None]:
    parts = [part for part in str(name).strip().split(" ") if part]
    if not parts:
        return "", None
    if len(parts) == 1:
        return parts[0], None
    return parts[0], " ".join(parts[1:])
