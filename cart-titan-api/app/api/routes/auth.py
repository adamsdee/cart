from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_auth_context, get_db
from app.config import get_settings
from app.repositories.auth import get_user_by_email
from app.schemas.auth import AuthUserResponse, LoginRequest
from app.services.auth_admin import record_login
from app.services.auth_bootstrap import permission_keys_for_user
from app.services.passwords import verify_password
from app.services.token_auth import AuthContext
from app.services.auth_sessions import issue_session, revoke_session, session_user, zoho_required
from app.services.auth_cookies import set_auth_cookies
from app.services.settlement_workspace import settlement_workspace_metadata

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=AuthUserResponse, response_model_exclude_unset=True)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AuthUserResponse:
    user = get_user_by_email(db, payload.email)
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid email or password")

    settings = get_settings()
    if zoho_required(user, settings):
        raise HTTPException(status_code=403, detail="Use Sign in with Zoho")
    record_login(db, user)
    token, csrf_token = issue_session(db, user, settings, auth_method="password")
    set_auth_cookies(response, token, csrf_token, settings)
    return AuthUserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        provider_code=user.provider_code,
        role_codes=sorted(role.code for role in user.roles),
        permissions=sorted(permission_keys_for_user(user)),
        **settlement_workspace_metadata(),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    cart_titan_session: str | None = Cookie(default=None),
    cart_titan_csrf: str | None = Cookie(default=None),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    db: Session = Depends(get_db),
) -> Response:
    settings = get_settings()
    if cart_titan_session and (not cart_titan_csrf or not x_csrf_token or cart_titan_csrf != x_csrf_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="csrf validation failed")
    if cart_titan_session and cart_titan_session.startswith("ct1_"):
        try:
            session_user(db, cart_titan_session, settings, csrf=x_csrf_token)
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
        revoke_session(db, cart_titan_session)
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


@router.get("/me", response_model=AuthUserResponse, response_model_exclude_unset=True)
def me(auth: AuthContext = Depends(get_auth_context)) -> AuthUserResponse:
    return AuthUserResponse(
        id=auth.user_id,
        email=auth.email,
        name=auth.name,
        provider_code=auth.provider_code,
        role_codes=list(auth.role_codes),
        permissions=sorted(auth.permissions),
        **settlement_workspace_metadata(),
    )
