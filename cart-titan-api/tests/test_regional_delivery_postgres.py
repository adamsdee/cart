"""Native database release checks; isolated schemas never touch business data."""
import importlib.util
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.models.operations import FreeDeliveryPolicy
from test_regional_delivery_offers import save


@pytest.fixture
def postgres():
    url = os.getenv("CT_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Native PostgreSQL is required by the deployment gate")
    engine = create_engine(url)
    schema = "delivery_offers_" + uuid4().hex
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    try:
        yield engine, schema
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()


def test_concurrent_overlapping_saves_keep_exactly_one_campaign(postgres):
    engine, schema = postgres
    isolated = engine.execution_options(schema_translate_map={None: schema})
    FreeDeliveryPolicy.__table__.create(isolated)
    barrier = Barrier(2)

    def attempt(index):
        with Session(isolated) as db:
            barrier.wait(timeout=10)
            try:
                save(db, policy_name=f"Concurrent campaign {index}")
                return 200
            except HTTPException as exc:
                db.rollback()
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [200, 409]
    with Session(isolated) as db:
        rows = list(db.scalars(select(FreeDeliveryPolicy)))
        assert len(rows) == 1 and rows[0].is_enabled
        assert rows[0].discount_percent == 30
        # A campaign for the other region must still save without replacing it.
        save(db, "lagos")
        assert len(list(db.scalars(select(FreeDeliveryPolicy)))) == 2


def test_native_migration_preserves_legacy_terms_and_downgrade(postgres):
    engine, schema = postgres
    spec = importlib.util.spec_from_file_location(
        "regional_delivery_migration",
        Path("alembic/versions/20261122_0047_regional_delivery_offers.py"),
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with engine.begin() as conn:
        conn.execute(text(f"SET LOCAL search_path TO {schema}"))
        conn.execute(text("CREATE TABLE free_delivery_policy (id INTEGER PRIMARY KEY, policy_name TEXT, threshold_amount NUMERIC(12,2), is_enabled BOOLEAN, effective_from TIMESTAMPTZ, effective_to TIMESTAMPTZ)"))
        conn.execute(text("INSERT INTO free_delivery_policy VALUES (1, 'Existing Lagos offer', 120000, true, '2026-10-01T00:00:00+01:00', '2026-11-23T00:00:00+01:00')"))
        before = conn.execute(text("SELECT * FROM free_delivery_policy")).mappings().one()
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            migration.upgrade()
            after = conn.execute(text("SELECT * FROM free_delivery_policy")).mappings().one()
            assert {key: after[key] for key in before} == dict(before)
            assert (after["destination_scope"], after["discount_percent"], after["subtotal_basis"], after["end_exclusive"]) == ("lagos", 100, "legacy_fallback", False)
            migration.downgrade()
        assert dict(conn.execute(text("SELECT * FROM free_delivery_policy")).mappings().one()) == dict(before)
