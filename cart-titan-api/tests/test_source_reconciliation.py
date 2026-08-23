from __future__ import annotations

from types import SimpleNamespace

import httpx

from app.services.source_reconciliation import fetch_source_reconciliation_envelope


def test_source_reconciliation_reports_http_status_failures(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.source_reconciliation.get_settings",
        lambda: SimpleNamespace(
            ymir_admin_base_url="https://ymir.example.test",
            ymir_api_token="token",
            ymir_request_timeout_seconds=1,
        ),
    )

    def fake_post(*args, **kwargs):
        response = httpx.Response(503, request=httpx.Request("POST", "https://ymir.example.test/internal/orders/woo_order:1/source-reconciliation"))
        response.raise_for_status()

    monkeypatch.setattr("app.services.source_reconciliation.httpx.post", fake_post)

    result = fetch_source_reconciliation_envelope(SimpleNamespace(storefront_code="woocommerce", external_order_ref="1"))

    assert result.status == "unavailable"
    assert result.reason == "Ymir source reconciliation returned HTTP 503."


def test_source_reconciliation_reports_request_failures(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.source_reconciliation.get_settings",
        lambda: SimpleNamespace(
            ymir_admin_base_url="https://ymir.example.test",
            ymir_api_token="token",
            ymir_request_timeout_seconds=1,
        ),
    )

    def fake_post(*args, **kwargs):
        request = httpx.Request("POST", "https://ymir.example.test/internal/orders/woo_order:1/source-reconciliation")
        raise httpx.ConnectError("connection failed", request=request)

    monkeypatch.setattr("app.services.source_reconciliation.httpx.post", fake_post)

    result = fetch_source_reconciliation_envelope(SimpleNamespace(storefront_code="woocommerce", external_order_ref="1"))

    assert result.status == "unavailable"
    assert result.reason == "Ymir source reconciliation request failed: ConnectError."
