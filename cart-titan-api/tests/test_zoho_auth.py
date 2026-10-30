"""Exercise the real Authlib code exchange and signature/claim validation over mock HTTP."""

import base64
import hashlib
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from joserfc import jwt
from joserfc.jwk import RSAKey
from sqlalchemy import select

from app.api.routes import zoho_auth
from app.config import get_settings
from app.main import app
from app.models.auth import AuthSession, AuthUser
from app.services.token_auth import issue_token
from test_api_workflow import _build_session, _client_with_seed, _seed_foundation


@pytest.fixture
def pilot(monkeypatch):
    values = {
        "ZOHO_ENABLED": "true",
        "ZOHO_CLIENT_ID": "cart-test-client",
        "ZOHO_CLIENT_SECRET": "test-client-secret",
        "ZOHO_SERVER_METADATA_URL": "https://zoho.test/.well-known/openid-configuration",
        "ZOHO_REDIRECT_URI": "https://cart.test/auth/zoho/callback",
        "ZOHO_ALLOWED_EMAILS": "admin@buybetter.ng",
        "APP_BASE_URL": "https://cart.test/",
    }
    for key, value in values.items():
        monkeypatch.setenv("CART_TITAN_" + key, value)
    get_settings.cache_clear()
    zoho_auth._client.cache_clear()
    settings = get_settings()
    oauth = zoho_auth.oauth_client()
    key = RSAKey.generate_key(2048)
    key.ensure_kid()
    state = {"claims": {}, "token_requests": 0, "key": key}

    def respond(request):
        if request.url.path == "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": "https://zoho.test",
                    "authorization_endpoint": "https://zoho.test/authorize",
                    "token_endpoint": "https://zoho.test/token",
                    "jwks_uri": "https://zoho.test/jwks",
                    "id_token_signing_alg_values_supported": ["RS256"],
                },
            )
        if request.url.path == "/userinfo":
            return httpx.Response(200, json=state["profile"])
        if request.url.path == "/jwks":
            return httpx.Response(200, json={"keys": [key.as_dict(private=False)]})
        assert request.url.path == "/token"
        state["token_requests"] += 1
        body = parse_qs(request.content.decode())
        assert body["redirect_uri"] == [settings.zoho_redirect_uri]
        challenge = (
            base64.urlsafe_b64encode(
                hashlib.sha256(body["code_verifier"][0].encode()).digest()
            )
            .decode()
            .rstrip("=")
        )
        assert challenge == state["challenge"]
        claims = dict(
            iss="https://zoho.test",
            sub="zoho-staff-1",
            aud=settings.zoho_client_id,
            iat=int(time.time()),
            exp=int(time.time()) + 300,
            nonce=state["nonce"],
            email="admin@buybetter.ng",
            email_verified=True,
        )
        claims.update(state["claims"])
        if state.get("remove"):
            del claims[state["remove"]]
        token = jwt.encode({"alg": "RS256", "kid": key.kid}, claims, state["key"])
        return httpx.Response(
            200,
            json={
                "access_token": "test-access",
                "token_type": "Bearer",
                "id_token": token,
            },
        )

    oauth.client_kwargs["transport"] = httpx.MockTransport(respond)
    with _build_session() as db:
        _seed_foundation(db)
        user = db.scalar(select(AuthUser).where(AuthUser.email == "ops@buybetter.ng"))
        user.email = "admin@buybetter.ng"
        db.commit()
        client = _client_with_seed(db)

        def start():
            response = client.get("/auth/zoho/login", follow_redirects=False)
            assert response.status_code == 302
            params = parse_qs(urlparse(response.headers["location"]).query)
            assert params["code_challenge_method"] == ["S256"]
            assert params["prompt"] == ["login"]
            state.update(
                nonce=params["nonce"][0],
                challenge=params["code_challenge"][0],
                state=params["state"][0],
            )

        def finish(**params):
            return client.get(
                "/auth/zoho/callback",
                params={"state": state["state"], "code": "one-use-code", **params},
                follow_redirects=False,
            )

        yield client, db, user, state, start, finish
    app.dependency_overrides.clear()
    zoho_auth._client.cache_clear()
    get_settings.cache_clear()


def test_verified_pilot_login_preserves_roles_and_revokes_on_logout(pilot):
    client, db, user, state, start, finish = pilot
    start()
    response = finish()
    assert response.status_code == 303
    assert response.headers["location"] == "https://cart.test/"
    assert user.zoho_subject == "zoho-staff-1"
    assert user.zoho_issuer == "https://zoho.test"
    token = client.cookies["cart_titan_session"]
    assert token.startswith("ct1_")
    assert token not in repr(db.scalar(select(AuthSession)).__dict__)
    me = client.get("/auth/me").json()
    assert me["email"] == "admin@buybetter.ng"
    assert me["role_codes"] == ["head_ops"]
    assert (
        client.post(
            "/auth/logout", headers={"X-CSRF-Token": client.cookies["cart_titan_csrf"]}
        ).status_code
        == 204
    )
    assert (
        client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
    assert state["token_requests"] == 1


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://attacker.test"},
        {"aud": "different-client"},
        {"exp": 1},
        {"nonce": "wrong-nonce"},
        {"email_verified": False},
        {"email_verified": "true"},
        {"email": "processor@buybetter.ng"},
        {"email": "unknown@buybetter.ng"},
        {"sub": ""},
    ],
)
def test_untrusted_identity_cannot_create_session(pilot, claims):
    client, db, user, state, start, finish = pilot
    state["claims"] = claims
    start()
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
    assert not client.cookies.get("cart_titan_session")
    assert db.scalar(select(AuthSession)) is None
    assert user.zoho_subject is None


def test_invalid_signature_cannot_create_session(pilot):
    client, db, user, state, start, finish = pilot
    state["key"] = RSAKey.generate_key(2048)
    start()
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
    assert db.scalar(select(AuthSession)) is None


@pytest.mark.parametrize("missing", ["nonce", "email_verified", "iss", "sub"])
def test_missing_claim_is_rejected(pilot, missing):
    client, db, user, state, start, finish = pilot
    state["remove"] = missing
    start()
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
    assert db.scalar(select(AuthSession)) is None


def test_callback_state_is_bound_to_browser(pilot):
    client, db, user, state, start, finish = pilot
    start()
    assert (
        finish(state="forged")
        .headers["location"]
        .endswith("auth_error=zoho_sign_in_failed")
    )
    assert state["token_requests"] == 0
    start()
    client.cookies.clear()
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
    assert state["token_requests"] == 0


def test_pilot_cannot_bypass_zoho_with_password_or_old_token(pilot):
    client, db, user, state, start, finish = pilot
    legacy = issue_token(user, get_settings())
    assert (
        client.get(
            "/auth/me", headers={"Authorization": f"Bearer {legacy}"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login", json={"email": user.email, "password": "secret"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/auth/login",
            json={"email": "processor@buybetter.ng", "password": "secret"},
        ).status_code
        == 200
    )


def test_linked_subject_cannot_be_replaced(pilot):
    client, db, user, state, start, finish = pilot
    user.zoho_subject, user.zoho_issuer = "previous-identity", "https://zoho.test"
    db.commit()
    start()
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
    assert user.zoho_subject == "previous-identity"


def test_inactive_pilot_cannot_sign_in(pilot):
    client, db, user, state, start, finish = pilot
    user.is_active = False
    db.commit()
    start()
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
    assert db.scalar(select(AuthSession)) is None


def test_expired_handshake_cannot_exchange_code(pilot, monkeypatch):
    from types import SimpleNamespace

    client, db, user, state, start, finish = pilot
    start()
    later = time.time() + 601
    monkeypatch.setattr(zoho_auth, "time", SimpleNamespace(time=lambda: later))
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
    assert state["token_requests"] == 0


@pytest.mark.parametrize(
    "subject,success", [("zoho-staff-1", True), ("other-user", False)]
)
def test_userinfo_email_must_belong_to_validated_subject(pilot, subject, success):
    client, db, user, state, start, finish = pilot
    start()
    zoho_auth.oauth_client().server_metadata["userinfo_endpoint"] = (
        "https://zoho.test/userinfo"
    )
    state["remove"] = "email_verified"
    state["profile"] = {
        "sub": subject,
        "email": "admin@buybetter.ng",
        "email_verified": True,
    }
    response = finish()
    assert (response.headers["location"] == "https://cart.test/") == success
    assert bool(client.cookies.get("cart_titan_session")) == success


def test_removing_account_from_pilot_revokes_session(pilot, monkeypatch):
    client, db, user, state, start, finish = pilot
    start()
    finish()
    monkeypatch.setenv("CART_TITAN_ZOHO_ALLOWED_EMAILS", "someone-else@buybetter.ng")
    get_settings.cache_clear()
    assert client.get("/auth/me").status_code == 401
