from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from fastapi.responses import JSONResponse
import uvicorn

from app.api.routes import router
from app.config import get_settings

settings = get_settings()

app = FastAPI(title="Cart Titan API")
# Only the short-lived OIDC handshake lives here; application sessions are in the DB.
app.add_middleware(
    SessionMiddleware, secret_key=settings.auth_jwt_secret,
    session_cookie="cart_titan_oidc", max_age=600,
    same_site="lax", https_only=settings.auth_cookie_secure,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    response = JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)
    runtime_settings = get_settings()
    if exc.status_code == 401 and (
        request.cookies.get(runtime_settings.auth_cookie_name) or request.cookies.get(runtime_settings.auth_csrf_cookie_name)
    ):
        response.delete_cookie(
            key=runtime_settings.auth_cookie_name,
            domain=runtime_settings.auth_cookie_domain,
            path="/",
            secure=runtime_settings.auth_cookie_secure,
            httponly=True,
            samesite=runtime_settings.auth_cookie_samesite,
        )
        response.delete_cookie(
            key=runtime_settings.auth_csrf_cookie_name,
            domain=runtime_settings.auth_cookie_domain,
            path="/",
            secure=runtime_settings.auth_cookie_secure,
            httponly=False,
            samesite=runtime_settings.auth_cookie_samesite,
        )
    return response


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cache-Control"] = "no-store"
    return response

app.include_router(router)


def main() -> None:
    uvicorn.run("app.main:app", host="0.0.0.0", port=8100, reload=False)


if __name__ == "__main__":
    main()
