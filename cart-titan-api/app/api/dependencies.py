from __future__ import annotations

from collections.abc import Generator

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import SessionLocal
from app.repositories.auth import get_user_by_id
from app.services.auth_sessions import session_user, zoho_required
from app.services.token_auth import AuthContext, build_auth_context, decode_token


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_auth_context(
    request: Request,
    cart_titan_session: str | None = Cookie(default=None),
    cart_titan_csrf: str | None = Cookie(default=None),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> AuthContext:
    token = None
    using_cookie_auth = False
    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
    elif cart_titan_session:
        token = cart_titan_session
        using_cookie_auth = True

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing authentication token")

    if using_cookie_auth and request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        if not cart_titan_csrf or not x_csrf_token or cart_titan_csrf != x_csrf_token:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="csrf validation failed")
    settings = get_settings()
    if token.startswith("ct1_"):
        csrf = x_csrf_token if using_cookie_auth and request.method.upper() not in {"GET", "HEAD", "OPTIONS"} else None
        user = session_user(db, token, settings, csrf=csrf)
    else:
        payload = decode_token(token, settings)
        user = get_user_by_id(db, int(payload["sub"]))
        if user is None or not user.is_active or user.access_managed or zoho_required(user, settings):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="authentication token stale")
    return build_auth_context(user)


def require_permission(permission: str):
    def dependency(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if permission not in auth.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
        return auth

    return dependency


def require_any_permission(*permissions: str):
    required_permissions = frozenset(permissions)

    def dependency(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if not required_permissions.intersection(auth.permissions):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
        return auth

    return dependency


def require_provider_user(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
    if "provider_user" not in auth.role_codes or not auth.provider_code:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    return auth
