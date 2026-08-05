from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_build_info_exposes_build_git_sha_and_contract_version(monkeypatch) -> None:
    monkeypatch.setenv("CART_TITAN_BUILD_GIT_SHA", "abc123def456")
    monkeypatch.setenv("CART_TITAN_BUILD_TIMESTAMP_UTC", "2026-08-04T09:00:00Z")
    monkeypatch.setenv("CART_TITAN_API_CONTRACT_VERSION", "cart-titan-2026-08-04.settings-v1")
    get_settings.cache_clear()

    client = TestClient(app)
    response = client.get("/build-info")

    assert response.status_code == 200
    assert response.json()["service"] == "cart-titan-api"
    assert response.json()["package_version"]
    assert response.json()["git_sha"] == "abc123def456"
    assert response.json()["build_timestamp_utc"] == "2026-08-04T09:00:00Z"
    assert response.json()["api_contract_version"] == "cart-titan-2026-08-04.settings-v1"

    get_settings.cache_clear()
