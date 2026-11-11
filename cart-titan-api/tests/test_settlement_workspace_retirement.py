"""Cutover closes direct API/helper access without changing order Finance permission."""
from fastapi import HTTPException
import pytest

from app.config import get_settings
from app.main import app
from app.services import settlement_review
from app.services.settlement_workspace import require_settlement_workspace
from test_finance_settlements_api import _build_session, _client, _login, _seed_users


@pytest.fixture
def retired(monkeypatch):
    monkeypatch.setenv('CART_TITAN_SETTLEMENT_WORKSPACE_RETIRED', 'true')
    monkeypatch.setenv('CART_TITAN_SETTLEMENT_ODOO_URL', 'https://example.odoo.com/odoo/provider-settlements')
    get_settings.cache_clear()
    session = _build_session()
    _seed_users(session)
    client = _client(session)
    _login(client, 'finance@buybetter.ng')
    yield client
    app.dependency_overrides.clear()
    session.close()
    get_settings.cache_clear()


def test_retired_session_exposes_odoo_destination_and_preserves_other_finance_access(retired):
    response = retired.get('/auth/me')
    assert response.status_code == 200
    user = response.json()
    assert user['settlement_workspace_retired'] is True
    assert user['settlement_odoo_url'] == 'https://example.odoo.com/odoo/provider-settlements'
    assert 'payment_verification.review' in user['permissions']


@pytest.mark.parametrize('method,path', [('GET','/finance/settlements'), ('GET','/finance/settlement-accounts'),
    ('GET','/settlements'), ('GET','/settlements/paystack/payout'),
    ('POST','/settlements/paystack/payout/post-to-odoo'), ('POST','/finance/settlements/paystack/payout/verify-bank')])
def test_retired_routes_do_not_contact_the_provider_bridge(retired, monkeypatch, method, path):
    monkeypatch.setattr(settlement_review.httpx,'request',lambda *a,**k: pytest.fail('retired route called Ymir'))
    response = retired.request(method,path,json={} if method == 'POST' else None)
    assert response.status_code == 410
    assert response.json()['detail']['code'] == 'settlements_managed_in_odoo'


def test_in_process_bridge_cannot_bypass_retired_router(retired):
    with pytest.raises(HTTPException) as result:
        settlement_review._request_ymir('GET','/internal/finance/settlements')
    assert result.value.status_code == 410
    with pytest.raises(HTTPException):
        settlement_review._ymir_get('/internal/finance/settlements',params={})
    with pytest.raises(HTTPException):
        settlement_review._ymir_post('/internal/finance/settlements/a/post-to-odoo',payload={})
