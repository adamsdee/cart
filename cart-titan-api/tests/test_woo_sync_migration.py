"""Existing databases and metadata bootstraps retain acknowledgement evidence."""
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_woo_migration_upgrades_existing_database_and_preserves_table_on_rollback(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'woo-migration.db'}"
    monkeypatch.setenv("CART_TITAN_DATABASE_URL", url)
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "20261019_0036")
    engine = create_engine(url)
    # Remove only this empty test table to model a pre-feature database.
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE woo_fulfillment_sync"))
    command.upgrade(config, "head")
    inspector = inspect(engine)
    assert {row["name"] for row in inspector.get_columns("woo_fulfillment_sync")} >= {
        "event_id", "lease_token", "acknowledged_at", "last_error"
    }
    assert "ix_woo_fulfillment_sync_next_attempt_at" in {
        row["name"] for row in inspector.get_indexes("woo_fulfillment_sync")
    }
    command.downgrade(config, "20261019_0036")
    assert inspect(engine).has_table("woo_fulfillment_sync")
    command.upgrade(config, "head")
    assert inspect(engine).has_table("woo_fulfillment_sync")
