import json
from pathlib import Path

from sqlalchemy import select
from app.db.session import build_engine, build_session_factory
from app.models import Base, OrderOperation, Provider
from app.services.provider_directory import provider_supports_assignment
from app.services.sandbox_fixtures import seed_sandbox_fixtures


def test_export_is_seeded_idempotently_with_pickup_routes_and_manual_partners():
    rows = json.loads((Path(__file__).parents[1] / "data/sandbox_orders_20261130.json").read_text(encoding="utf-8"))
    assert len(rows) == 45
    assert sum(row["route_code"] == "sandbox_lekki_pickup" for row in rows) == 3
    assert sum(row["route_code"] == "sandbox_surulere_pickup" for row in rows) == 6
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with build_session_factory(engine)() as db:
        assert seed_sandbox_fixtures(db, rows) == 45
        order = db.scalar(select(OrderOperation).where(OrderOperation.route_code == "sandbox_surulere_pickup"))
        order.current_status = "picked"
        db.commit()
        assert seed_sandbox_fixtures(db, rows) == 0
        assert order.current_status == "picked"
        for code in ("sandbox_partner_a", "sandbox_partner_b"):
            provider = db.get(Provider, code)
            assert provider_supports_assignment(provider, required_fulfillment_method_code="provider_delivery")[0]
            assert not provider.integration_enabled and not provider.supports_api
