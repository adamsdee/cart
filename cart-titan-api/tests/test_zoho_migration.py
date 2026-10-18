"""Test the real pre-pilot table shape, not just create_all with current models."""

import importlib.util
import os
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import create_engine, inspect, text


@pytest.mark.parametrize("backend", ["sqlite", "postgres"])
def test_existing_account_and_role_assignment_survive_upgrade(tmp_path, backend):
    url = (
        f'sqlite:///{tmp_path / "old-auth.db"}'
        if backend == "sqlite"
        else os.getenv("CT_TEST_POSTGRES_URL")
    )
    if not url:
        pytest.skip("PostgreSQL migration exercised in the deployment gate")
    engine = create_engine(url)
    schema = "ct_auth_" + uuid4().hex
    spec = importlib.util.spec_from_file_location(
        "zoho_migration", Path("alembic/versions/20261017_0031_zoho_sessions.py")
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    try:
        with engine.begin() as conn:
            if backend == "postgres":
                conn.execute(text(f"CREATE SCHEMA {schema}"))
                conn.execute(text(f"SET LOCAL search_path TO {schema}"))
            conn.execute(
                text(
                    "CREATE TABLE auth_user (id INTEGER PRIMARY KEY, email VARCHAR(255) UNIQUE NOT NULL, password_hash VARCHAR(255) NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE auth_user_role (user_id INTEGER REFERENCES auth_user(id), role_id INTEGER)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO auth_user VALUES (1, 'admin@buybetter.ng', 'preserved-hash')"
                )
            )
            conn.execute(text("INSERT INTO auth_user_role VALUES (1, 9)"))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
            assert conn.execute(
                text("SELECT email, password_hash, zoho_subject FROM auth_user")
            ).one() == ("admin@buybetter.ng", "preserved-hash", None)
            assert conn.execute(
                text("SELECT user_id, role_id FROM auth_user_role")
            ).one() == (1, 9)
            assert "auth_session" in inspect(conn).get_table_names()
            with Operations.context(MigrationContext.configure(conn)):
                migration.downgrade()
            assert conn.execute(
                text("SELECT email, password_hash FROM auth_user")
            ).one() == ("admin@buybetter.ng", "preserved-hash")
            assert (
                conn.execute(text("SELECT role_id FROM auth_user_role")).scalar() == 9
            )
    finally:
        if backend == "postgres":
            with engine.begin() as conn:
                conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        engine.dispose()
