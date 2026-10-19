import importlib.util
import os
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import create_engine, inspect, text


@pytest.mark.parametrize("backend", ["sqlite", "postgres"])
def test_upgrade_preserves_receipts_and_quarantines_only_legacy_pending(tmp_path, backend):
    url = f"sqlite:///{tmp_path / 'fez.db'}" if backend == "sqlite" else os.getenv("CT_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("PostgreSQL runs in deployment gate")
    engine = create_engine(url)
    schema = "fez_migration_" + uuid4().hex
    spec = importlib.util.spec_from_file_location("fez_migration", Path("alembic/versions/20261019_0035_fez_booking_execution.py"))
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    try:
        with engine.begin() as conn:
            if backend == "postgres":
                conn.execute(text(f"CREATE SCHEMA {schema}"))
                conn.execute(text(f"SET LOCAL search_path TO {schema}"))
            conn.execute(text("CREATE TABLE provider_order_submission (id INTEGER PRIMARY KEY, provider_code VARCHAR(80), submission_status VARCHAR(64), provider_reference VARCHAR(255), failure_reason TEXT)"))
            conn.execute(text("INSERT INTO provider_order_submission VALUES (1,'fez','pending',NULL,NULL),(2,'fez','succeeded','KNOWN',NULL),(3,'other','pending',NULL,NULL)"))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
            assert conn.execute(text("SELECT id, submission_status, provider_reference FROM provider_order_submission ORDER BY id")).all() == [(1, "unknown", None), (2, "succeeded", "KNOWN"), (3, "pending", None)]
            conn.execute(text("INSERT INTO provider_order_submission(id,provider_code,submission_status) VALUES (4,'fez','pending')"))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
                migration.downgrade()
            assert conn.execute(text("SELECT submission_status FROM provider_order_submission WHERE id=4")).scalar() == "pending"
            assert {"execution_token", "execution_deadline"} <= {row["name"] for row in inspect(conn).get_columns("provider_order_submission")}
    finally:
        if backend == "postgres":
            with engine.begin() as conn:
                conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        engine.dispose()
