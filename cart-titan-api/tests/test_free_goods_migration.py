import importlib.util
import os
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import create_engine, inspect, text


@pytest.mark.parametrize("backend", ["sqlite", "postgres"])
def test_charge_evidence_upgrade_preserves_orders_and_existing_approvals(tmp_path, backend):
    url = f"sqlite:///{tmp_path / 'charges.db'}" if backend == "sqlite" else os.getenv("CT_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("PostgreSQL runs in deployment gate")
    engine = create_engine(url)
    schema = "charges_migration_" + uuid4().hex
    spec = importlib.util.spec_from_file_location("charges_migration", Path("alembic/versions/20261019_0036_free_goods_evidence.py"))
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    try:
        with engine.begin() as conn:
            if backend == "postgres":
                conn.execute(text(f"CREATE SCHEMA {schema}"))
                conn.execute(text(f"SET LOCAL search_path TO {schema}"))
            conn.execute(text("CREATE TABLE order_operation (id INTEGER PRIMARY KEY, order_total_amount NUMERIC(12,2), approved_zero_value_exception BOOLEAN)"))
            conn.execute(text("INSERT INTO order_operation VALUES (1,0,true),(2,2637.50,false)"))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
                migration.upgrade()
                migration.downgrade()
            assert [(row[0], float(row[1]), bool(row[2])) for row in conn.execute(text("SELECT id,order_total_amount,approved_zero_value_exception FROM order_operation ORDER BY id"))] == [(1, 0, True), (2, 2637.50, False)]
            assert conn.execute(text("SELECT source_charge_breakdown, zero_value_exception_snapshot FROM order_operation")).all() == [(None, None), (None, None)]
            assert {"source_charge_breakdown", "zero_value_exception_snapshot"} <= {row["name"] for row in inspect(conn).get_columns("order_operation")}
    finally:
        if backend == "postgres":
            with engine.begin() as conn:
                conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        engine.dispose()
