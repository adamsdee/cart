import importlib.util
import os
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import create_engine, func, select, text

from app.models.operations import DeliveryPricingRule


@pytest.mark.parametrize("backend", ["sqlite", "postgres"])
def test_rate_upgrade_is_repeatable_and_preserves_operator_prices(tmp_path, backend):
    url = f"sqlite:///{tmp_path / 'rates.db'}" if backend == "sqlite" else os.getenv("CT_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("PostgreSQL required in deployment gate")
    engine = create_engine(url)
    schema = "rates_" + uuid4().hex
    spec = importlib.util.spec_from_file_location("rate_migration", Path("alembic/versions/20261018_0033_pricing_change_history.py"))
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    try:
        with engine.begin() as conn:
            if backend == "postgres":
                conn.execute(text(f"CREATE SCHEMA {schema}"))
                conn.execute(text(f"SET LOCAL search_path TO {schema}"))
            table = DeliveryPricingRule.__table__
            table.create(conn)
            conn.execute(table.insert().values(
                rule_name="Existing operator price", store_code="uby", scope_type="interstate_rate",
                area_code="abc_default", area_label="ABC", fulfillment_method_code="delivery",
                service_level_code="extended", customer_charge_amount=7000, approval_status="approved",
            ))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
                migration.upgrade()
            assert conn.scalar(select(func.count()).select_from(table)) == 20
            assert conn.scalar(select(table.c.customer_charge_amount).where(table.c.store_code == "uby", table.c.area_code == "abc_default")) == 7000
            assert conn.scalar(select(table.c.customer_charge_amount).where(table.c.store_code == "trr", table.c.area_code == "abc_default")) == 6500
            assert conn.execute(text("SELECT COUNT(*) FROM delivery_pricing_change")).scalar_one() == 0
    finally:
        if backend == "postgres":
            with engine.begin() as conn:
                conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        engine.dispose()
