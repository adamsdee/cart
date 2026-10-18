"""One-provider OIDC login; Zoho authenticates, existing Cart roles authorize."""

from functools import lru_cache
import logging
from html import escape
import time
from urllib.parse import urlparse

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from httpx import HTTPError
from joserfc.errors import JoseError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import get_settings
from app.models.auth import AuthUser
from app.services.auth_admin import record_login
from app.services.auth_cookies import set_auth_cookies
from app.services.auth_sessions import issue_session, pilot_emails

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def configured() -> bool:
    settings = get_settings()
    return bool(
        settings.zoho_enabled
        and settings.zoho_client_id
        and settings.zoho_client_secret
        and settings.zoho_server_metadata_url
        and settings.zoho_redirect_uri
    )


@lru_cache(maxsize=4)
def _client(client_id: str, secret: str, metadata_url: str):
    oauth = OAuth()
    return oauth.register(
        name="zoho",
        client_id=client_id,
        client_secret=secret,
        server_metadata_url=metadata_url,
        client_kwargs={
            "scope": "openid email profile",
            "code_challenge_method": "S256",
            "timeout": 15,
        },
    )


def oauth_client():
    settings = get_settings()
    if not settings.zoho_enabled:
        raise HTTPException(404, "Zoho sign-in is not enabled")
    if not configured():
        raise HTTPException(503, "Zoho sign-in is not configured")
    for url in (
        settings.zoho_server_metadata_url,
        settings.zoho_redirect_uri,
        settings.app_base_url,
    ):
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            raise HTTPException(503, "Zoho sign-in requires HTTPS configuration")
    return _client(
        settings.zoho_client_id,
        settings.zoho_client_secret,
        settings.zoho_server_metadata_url,
    )


@router.get("/options")
def options() -> dict:
    return {"zoho_enabled": configured()}


def link_user(db: Session, claims: dict) -> AuthUser:
    settings = get_settings()
    email = claims.get("email")
    issuer, subject = claims.get("iss"), claims.get("sub")
    if (
        claims.get("email_verified") is not True
        or not isinstance(email, str)
        or not isinstance(issuer, str)
        or not issuer
        or not isinstance(subject, str)
        or not subject
    ):
        raise ValueError("required verified identity claims missing")
    user = db.scalar(
        select(AuthUser)
        .where(AuthUser.email == email.strip().lower())
        .with_for_update()
    )
    if user is None or not user.is_active:
        raise ValueError("existing active Cart account required")
    if not user.zoho_approved and email.strip().lower() not in pilot_emails(settings):
        raise ValueError("account is not approved for Zoho")
    if not user.roles and not (user.access_owner or user.access_manager):
        raise ValueError("account has no assigned access")
    if user.zoho_subject or user.zoho_issuer:
        if (user.zoho_issuer, user.zoho_subject) != (issuer, subject):
            raise ValueError("Zoho identity does not match linked account")
    else:
        user.zoho_issuer, user.zoho_subject = issuer, subject
        db.flush()  # Unique constraint also prevents linking the identity to two Cart users.
    return user


def failed_login(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse(
        get_settings().app_base_url.rstrip("/") + "/?auth_error=zoho_sign_in_failed",
        status_code=303,
    )


@router.get("/zoho/login")
async def zoho_login(request: Request):
    client = oauth_client()
    request.session.clear()
    request.session["started_at"] = time.time()
    try:
        # A fresh provider login is requested; MFA is enforced by the Zoho tenant policy.
        return await client.authorize_redirect(
            request, get_settings().zoho_redirect_uri, prompt="login"
        )
    except (OAuthError, HTTPError, ValueError) as exc:
        logger.warning("Zoho login could not start (%s)", type(exc).__name__)
        return failed_login(request)


@router.get("/zoho/callback")
async def zoho_callback(request: Request, db: Session = Depends(get_db)):
    client = oauth_client()
    try:
        started_at = request.session.get("started_at", 0)
        if not started_at or time.time() - started_at > 600:
            raise ValueError("expired sign-in")
        metadata = await client.load_server_metadata()
        issuer = metadata.get("issuer")
        if not issuer:
            raise ValueError("missing issuer in discovery")
        token = await client.authorize_access_token(
            request,
            claims_options={"iss": {"essential": True, "value": issuer}},
            leeway=30,
        )
        # Authlib validates signature, issuer, audience, expiry and nonce before returning userinfo.
        claims = dict(token.get("userinfo") or {})
        # Some providers put email claims only in UserInfo. Bind that response to
        # the already-validated ID token subject before using those fields.
        if (
            claims
            and ("email" not in claims or "email_verified" not in claims)
            and metadata.get("userinfo_endpoint")
        ):
            profile = await client.userinfo(token=token)
            if profile.get("sub") != claims.get("sub"):
                raise ValueError("UserInfo subject mismatch")
            claims.update(
                email=profile.get("email"), email_verified=profile.get("email_verified")
            )
        user = link_user(db, claims)
        db.commit()
        record_login(db, user)
        session_token, csrf = issue_session(
            db, user, get_settings(), auth_method="zoho"
        )
    except (OAuthError, JoseError, HTTPError, ValueError, IntegrityError) as exc:
        logger.warning("Zoho callback rejected (%s)", type(exc).__name__)
        db.rollback()
        return failed_login(request)
    request.session.clear()
    response = RedirectResponse(get_settings().app_base_url, status_code=303)
    set_auth_cookies(response, session_token, csrf, get_settings())
    return response


@router.get("/zoho/logout")
def zoho_logout_page(request: Request):
    # A provider navigation is not a trusted logout notification. Confirm with
    # a CSRF-protected form, which also works under the site's strict CSP.
    csrf = escape(
        request.cookies.get(get_settings().auth_csrf_cookie_name, ""), quote=True
    )
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign out of Cart</title></head>
<body><main><h1>Sign out of Cart</h1><p>This ends your Cart session on this browser.</p>
<form method="post" action="logout"><input type="hidden" name="csrf" value="{csrf}">
<button type="submit">Sign out</button></form><p><a href="/">Return to Cart</a></p></main></body></html>""")


@router.post("/zoho/logout")
def zoho_logout(
    request: Request, csrf: str = Form(default=""), db: Session = Depends(get_db)
):
    from app.api.routes.auth import logout

    settings = get_settings()
    response = logout(
        response=Response(),
        cart_titan_session=request.cookies.get(settings.auth_cookie_name),
        cart_titan_csrf=request.cookies.get(settings.auth_csrf_cookie_name),
        x_csrf_token=csrf,
        db=db,
    )
    response.status_code = 303
    response.headers["location"] = settings.app_base_url
    return response
