from fastapi import Response
from app.config import RuntimeSettings


def set_auth_cookies(
    response: Response, token: str, csrf: str, settings: RuntimeSettings
) -> None:
    for name, value, httponly in (
        (settings.auth_cookie_name, token, True),
        (settings.auth_csrf_cookie_name, csrf, False),
    ):
        response.set_cookie(
            key=name,
            value=value,
            httponly=httponly,
            secure=settings.auth_cookie_secure,
            samesite=settings.auth_cookie_samesite,
            max_age=settings.auth_token_ttl_minutes * 60,
            domain=settings.auth_cookie_domain,
            path="/",
        )
