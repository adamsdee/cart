from __future__ import annotations

import secrets

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_auth_context, get_db
from app.config import get_settings
from app.repositories.auth import get_user_by_email
from app.schemas.auth import AuthUserResponse, LoginRequest
from app.services.auth_admin import record_login
from app.services.passwords import verify_password
from app.services.token_auth import AuthContext, issue_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=AuthUserResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AuthUserResponse:
    user = get_user_by_email(db, payload.email)
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid email or password")

    record_login(db, user)
    settings = get_settings()
    token = issue_token(user, settings)
    csrf_token = secrets.token_urlsafe(32)
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        max_age=settings.auth_token_ttl_minutes * 60,
        domain=settings.auth_cookie_domain,
        path="/",
    )
    response.set_cookie(
        key=settings.auth_csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        max_age=settings.auth_token_ttl_minutes * 60,
        domain=settings.auth_cookie_domain,
        path="/",
    )
    return AuthUserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        provider_code=user.provider_code,
        role_codes=sorted(role.code for role in user.roles),
        permissions=sorted(permission.key for role in user.roles for permission in role.permissions),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    cart_titan_session: str | None = Cookie(default=None),
    cart_titan_csrf: str | None = Cookie(default=None),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> Response:
    settings = get_settings()
    if cart_titan_session and (not cart_titan_csrf or not x_csrf_token or cart_titan_csrf != x_csrf_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="csrf validation failed")
    response.status_code = status.HTTP_204_NO_CONTENT
    response.delete_cookie(
        key=settings.auth_cookie_name,
        domain=settings.auth_cookie_domain,
        path="/",
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
    )
    response.delete_cookie(
        key=settings.auth_csrf_cookie_name,
        domain=settings.auth_cookie_domain,
        path="/",
        secure=settings.auth_cookie_secure,
        httponly=False,
        samesite=settings.auth_cookie_samesite,
    )
    return response


@router.get("/me", response_model=AuthUserResponse)
def me(auth: AuthContext = Depends(get_auth_context)) -> AuthUserResponse:
    return AuthUserResponse(
        id=auth.user_id,
        email=auth.email,
        name=auth.name,
        provider_code=auth.provider_code,
        role_codes=list(auth.role_codes),
        permissions=sorted(auth.permissions),
    )
