"""Upgrade real old tables and verify approved owner initialization is idempotent."""

import importlib.util
import os
from pathlib import Path
from uuid import uuid4
from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import create_engine, text
from test_staff_access import access_client as _access_client

from app.cli.bootstrap_access_owner import bind_owner

access_client = _access_client


@pytest.mark.parametrize("backend", ["sqlite", "postgres"])
def test_access_upgrade_preserves_accounts_and_has_no_implicit_manager(
    tmp_path, backend
):
    url = (
        f'sqlite:///{tmp_path / "staff.db"}'
        if backend == "sqlite"
        else os.getenv("CT_TEST_POSTGRES_URL")
    )
    if not url:
        pytest.skip("PostgreSQL verified in normal deployment gate")
    engine = create_engine(url)
    schema = "staff_" + uuid4().hex
    spec = importlib.util.spec_from_file_location(
        "staff_migration", Path("alembic/versions/20261018_0032_staff_access.py")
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
                    "CREATE TABLE auth_user (id INTEGER PRIMARY KEY, email VARCHAR(255) NOT NULL, password_hash VARCHAR(255) NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO auth_user VALUES (1, 'admin@buybetter.ng', 'unchanged')"
                )
            )
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
                migration.upgrade()
            row = conn.execute(
                text(
                    "SELECT email,password_hash,access_owner,access_manager,access_version FROM auth_user"
                )
            ).one()
            assert row == ("admin@buybetter.ng", "unchanged", False, False, 0)
            with Operations.context(MigrationContext.configure(conn)):
                migration.downgrade()
            assert conn.execute(
                text("SELECT email,password_hash FROM auth_user")
            ).one() == ("admin@buybetter.ng", "unchanged")
    finally:
        if backend == "postgres":
            with engine.begin() as conn:
                conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        engine.dispose()


def test_owner_binding_refuses_reassignment_and_does_not_duplicate_audit(access_client):
    from sqlalchemy import select, func
    from app.models.auth import AuthAccessEvent

    client, users, db = access_client
    users["owner"].access_owner = False
    db.commit()
    bind_owner(db, "owner@buybetter.ng")
    bind_owner(db, "owner@buybetter.ng")
    assert db.scalar(select(func.count()).select_from(AuthAccessEvent)) == 1
    with pytest.raises(RuntimeError, match="refusing reassignment"):
        bind_owner(db, "manager@buybetter.ng")


def test_initial_team_grant_never_restores_later_revocation(access_client):
    from app.cli.bootstrap_access_owner import grant_initial_team
    from app.models.auth import AuthUser
    from sqlalchemy import select

    client, users, db = access_client
    grant_initial_team(db, "owner@buybetter.ng", ["newtech@buybetter.ng"])
    user = db.scalar(select(AuthUser).where(AuthUser.email == "newtech@buybetter.ng"))
    assert user.access_manager and user.zoho_approved and user.access_managed
    assert user.roles == []
    user.access_manager = False
    user.is_active = False
    db.commit()
    grant_initial_team(db, "owner@buybetter.ng", ["newtech@buybetter.ng"])
    db.refresh(user)
    assert not user.access_manager and not user.is_active
