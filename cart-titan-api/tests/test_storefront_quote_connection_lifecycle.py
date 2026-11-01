"""Checkout bursts must release database slots before response validation."""
from __future__ import annotations

import asyncio

import anyio
import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.pool import QueuePool

from app.api.dependencies import get_db
from app.api.routes import health, storefront
from app.db.session import build_session_factory
from app.models import Base
from app.services import storefront_config_cache
from test_storefront_woo_quotes_api import _seed_quote_foundation


@pytest.mark.parametrize("path", ["/api/v1/storefront/woo/quotes", "/api/v1/storefront/quotes"])
def test_checkout_burst_releases_connections_before_response_validation(tmp_path, monkeypatch, path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'quotes.db'}", poolclass=QueuePool,
        pool_size=1, max_overflow=0, pool_timeout=2,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    with factory() as db:
        _seed_quote_foundation(db)
    monkeypatch.setattr(storefront_config_cache, "_get_redis_client", lambda: None)
    app = FastAPI()
    app.include_router(storefront.router)
    app.include_router(health.router)

    def request_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = request_db
    app.dependency_overrides[storefront._require_storefront_secret] = lambda: None
    payload = {
        "channel": "woocommerce", "store_code": "trr", "currency": "NGN",
        "requested_at": "2026-07-14T10:00:00+01:00",
        "cart": {"subtotal_amount": 11850, "lines": []},
        "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
        "fulfillment_intent": {"mode": "delivery"},
    }

    async def burst():
        limiter = anyio.to_thread.current_default_thread_limiter()
        previous = limiter.total_tokens
        limiter.total_tokens = 4
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as client:
                control = await client.post(path, json=payload)
                assert control.status_code == 200
                expected = control.json()
                responses = await asyncio.gather(*(client.post(path, json=payload) for _ in range(12)))
                assert [r.status_code for r in responses] == [200] * 12
                for response in responses:
                    body = response.json()
                    assert body["options"] == expected["options"]
                    assert body["allowed_modes"] == expected["allowed_modes"]
                assert (await client.get("/health")).json() == {"status": "ok"}
                assert engine.pool.checkedout() == 0
        finally:
            limiter.total_tokens = previous

    try:
        asyncio.run(burst())
    finally:
        engine.dispose()
