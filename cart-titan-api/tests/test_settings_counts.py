from dataclasses import replace

import pytest

from app.api.dependencies import get_auth_context, get_db
from app.main import app
from app.services.token_auth import build_auth_context
from app.models.auth import AuthUser
from test_settings_workspace import _build_session, _client, _seed_admins


@pytest.mark.parametrize("permissions,expected", [
    ({"admin.settings", "staff.manage"}, {"pricingRules", "interstatePrices", "providers", "coverage", "deliveryRules", "freeDelivery", "fallbackRules", "sameDayPolicies", "integrations", "users"}),
    ({"provider.settings.approve"}, {"providers"}),
    ({"staff.manage"}, {"users"}),
    (set(), set()),
])
def test_counts_match_directories_and_respect_permissions(permissions, expected, monkeypatch):
    from app.services import coverage_workspace
    with _build_session() as session:
        _seed_admins(session)
        auth = build_auth_context(session.query(AuthUser).filter_by(email="ops1@buybetter.ng").one())
        app.dependency_overrides[get_auth_context] = lambda: replace(auth, permissions=frozenset(permissions))
        try:
            client = _client(session)
            response = client.get("/settings/counts")
            if not expected:
                assert response.status_code == 403
                return
            assert response.status_code == 200
            counts = response.json()
            assert set(counts) == expected
            paths = {"providers": "providers", "coverage": "coverage", "deliveryRules": "delivery-rules", "freeDelivery": "free-delivery-policy", "fallbackRules": "fallback-rules", "sameDayPolicies": "same-day-policies", "integrations": "integrations", "users": "users"}
            for key, path in paths.items():
                if key in expected:
                    directory = client.get(f"/settings/{path}").json()
                    assert counts[key] == directory.get("total", len(directory["items"]))
            if "pricingRules" in expected:
                rows = client.get("/settings/pricing-rules").json()["items"]
                assert counts["pricingRules"] == sum(row["fulfillment_method_code"] in ("store_pickup", "locker_pickup") for row in rows)
                assert counts["interstatePrices"] == sum(row["scope_type"] == "interstate_rate" for row in rows)
            # Summary reads must never resolve checkout prices for every coverage row.
            monkeypatch.setattr(coverage_workspace, "_coverage_resolution_posture", lambda *a, **kw: pytest.fail("Counts performed a coverage quote"))
            assert client.get("/settings/counts").json() == counts
        finally:
            app.dependency_overrides.pop(get_auth_context, None)
            app.dependency_overrides.pop(get_db, None)
