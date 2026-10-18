from __future__ import annotations

from decimal import Decimal
from fnmatch import fnmatch
import multiprocessing
import os
import time
from uuid import uuid4

from fastapi import HTTPException
import pytest
import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import build_engine
from app.models import Base
from app.models.operations import DeliveryPricingRule
from app.services import storefront_config_cache as cache
from app.services.settings_workspace import update_pricing_rule_draft
from test_storefront_config_cache import _auth, _pricing_rule


class MemoryRedis:
    def __init__(self):
        self.values = {}
        self.offline = False

    def get(self, key):
        if self.offline:
            raise redis.ConnectionError("test outage")
        return self.values.get(key)

    def set(self, key, value, ex=None):
        if self.offline:
            raise redis.ConnectionError("test outage")
        self.values[key] = value

    def keys(self, pattern):
        return [key for key in self.values if fnmatch(key, pattern)]

    def delete(self, *keys):
        for key in keys:
            self.values.pop(key, None)


@pytest.fixture
def database(tmp_path):
    url = f"sqlite+pysqlite:///{tmp_path / 'quotes.db'}"
    engine = build_engine(url)
    Base.metadata.create_all(engine)
    yield engine, url
    engine.dispose()


@pytest.fixture
def memory_cache(monkeypatch):
    client = MemoryRedis()
    monkeypatch.setattr(cache, "_get_redis_client", lambda: client)
    cache.clear_in_process_storefront_config_cache()
    yield client
    cache.clear_in_process_storefront_config_cache()


def seed(engine, store):
    with Session(engine) as db:
        rule = _pricing_rule(store_code=store, channel_code="woocommerce", area_code="locker", amount="2500.00")
        db.add(rule)
        db.commit()
        return str(rule.id)


def change_price(engine, store):
    with Session(engine) as db:
        rule = db.scalar(select(DeliveryPricingRule).where(DeliveryPricingRule.store_code == store))
        rule.customer_charge_amount = Decimal("3500.00")
        db.commit()


def amount(db, store, channel="woocommerce"):
    snapshot = cache.get_storefront_config_snapshot(db, store_code=store, channel_code=channel)
    return snapshot.pricing_rules[0].customer_charge_amount


def test_saved_price_refreshes_shared_and_channel_less_snapshots(database, memory_cache):
    engine, _ = database
    rule_id = seed(engine, "uby")
    with Session(engine) as db:
        assert amount(db, "uby") == amount(db, "uby", None) == Decimal("2500")
    with Session(engine) as db:
        update_pricing_rule_draft(db, auth=_auth(), rule_id=rule_id, payload={"customer_charge_amount": "3500.00"})
    with Session(engine) as db:
        assert amount(db, "uby") == amount(db, "uby", None) == Decimal("3500")


def test_old_in_flight_snapshot_cannot_repopulate_the_current_generation(database, memory_cache, monkeypatch):
    engine, _ = database
    seed(engine, "uby")
    build = cache._build_storefront_config_snapshot
    raced = False

    def delayed_build(db, **kwargs):
        nonlocal raced
        snapshot = build(db, **kwargs)
        if not raced:
            raced = True
            change_price(engine, "uby")
            cache.invalidate_storefront_config_cache(store_code="uby", channel_code="woocommerce")
        return snapshot

    monkeypatch.setattr(cache, "_build_storefront_config_snapshot", delayed_build)
    with Session(engine) as db:
        assert amount(db, "uby") == Decimal("2500")  # Request already in flight before the save.
    with Session(engine) as db:
        assert amount(db, "uby") == Decimal("3500")


def test_redis_outage_reads_current_database_instead_of_old_process_memory(database, memory_cache):
    engine, _ = database
    seed(engine, "uby")
    with Session(engine) as db:
        assert amount(db, "uby") == Decimal("2500")
    change_price(engine, "uby")
    memory_cache.offline = True
    with Session(engine) as db:
        assert amount(db, "uby") == Decimal("3500")


def test_failed_invalidation_explains_the_saved_change_instead_of_claiming_success(database, memory_cache):
    engine, _ = database
    rule_id = seed(engine, "uby")
    memory_cache.offline = True
    with Session(engine) as db, pytest.raises(HTTPException) as error:
        update_pricing_rule_draft(db, auth=_auth(), rule_id=rule_id, payload={"customer_charge_amount": "3500.00"})
    assert error.value.status_code == 503
    assert "setting was saved" in error.value.detail
    assert "Retry saving" in error.value.detail
    with Session(engine) as db:
        assert db.scalar(select(DeliveryPricingRule)).customer_charge_amount == Decimal("3500")
    memory_cache.offline = False
    with Session(engine) as db:
        update_pricing_rule_draft(db, auth=_auth(), rule_id=rule_id, payload={"customer_charge_amount": "3500.00"})
    with Session(engine) as db:
        assert amount(db, "uby") == Decimal("3500")


def test_invalidating_one_store_preserves_another_store_with_the_same_prefix(database, memory_cache):
    engine, _ = database
    seed(engine, "uby")
    seed(engine, "uby_extra")
    with Session(engine) as db:
        amount(db, "uby")
        amount(db, "uby_extra")
    other_before = {k: v for k, v in memory_cache.values.items() if "uby_extra" in k}
    cache.invalidate_storefront_config_cache(store_code="uby", channel_code=None)
    assert {k: v for k, v in memory_cache.values.items() if "uby_extra" in k} == other_before


def test_without_redis_only_the_current_transaction_reuses_a_snapshot(database, monkeypatch):
    engine, _ = database
    seed(engine, "uby")
    monkeypatch.setattr(cache, "_get_redis_client", lambda: None)
    with Session(engine) as db:
        first = cache.get_storefront_config_snapshot(db, store_code="uby", channel_code="woocommerce")
        assert cache.get_storefront_config_snapshot(db, store_code="uby", channel_code="woocommerce") is first
        db.commit()
        change_price(engine, "uby")
        assert amount(db, "uby") == Decimal("3500")
    with Session(engine) as db:
        assert amount(db, "uby") == Decimal("3500")


@pytest.fixture
def live_test_cache(monkeypatch):
    url = os.environ.get("CT_TEST_REDIS_URL")
    if not url:
        pytest.fail("Set CT_TEST_REDIS_URL to a disposable Redis instance for the cache process/expiry checks")
    client = redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1)
    assert client.ping()
    store = "cache_test_" + uuid4().hex
    monkeypatch.setenv("CART_TITAN_CACHE_REDIS_URL", url)
    monkeypatch.setenv("CART_TITAN_CACHE_REDIS_TTL_SECONDS", "1")
    get_settings.cache_clear()
    cache._get_redis_client.cache_clear()
    yield client, url, store
    keys = list(client.scan_iter(f"storefront_config:{store}*")) + [f"storefront_config_version:{store}"]
    client.delete(*keys)
    cache._get_redis_client.cache_clear()
    get_settings.cache_clear()


def _reader_process(database_url, redis_url, store, connection):
    os.environ["CART_TITAN_CACHE_REDIS_URL"] = redis_url
    os.environ["CART_TITAN_CACHE_REDIS_TTL_SECONDS"] = "60"
    get_settings.cache_clear()
    cache._get_redis_client.cache_clear()
    engine = build_engine(database_url)
    try:
        while connection.recv() == "read":
            with Session(engine) as db:
                connection.send((os.getpid(), str(amount(db, store))))
    finally:
        engine.dispose()
        connection.close()


def test_two_independent_serving_processes_refresh_and_a_restart_keeps_the_saved_price(database, live_test_cache):
    engine, database_url = database
    _, redis_url, store = live_test_cache
    seed(engine, store)
    context = multiprocessing.get_context("spawn")
    workers = []

    def start_reader():
        parent, child = context.Pipe()
        process = context.Process(target=_reader_process, args=(database_url, redis_url, store, child))
        process.start()
        child.close()
        workers.append((process, parent))
        return process, parent

    def read(reader):
        reader[1].send("read")
        assert reader[1].poll(20), "reader did not return a quote"
        return reader[1].recv()

    try:
        first, second = start_reader(), start_reader()
        first_pid, first_amount = read(first)
        second_pid, second_amount = read(second)
        assert first_pid != second_pid
        assert Decimal(first_amount) == Decimal(second_amount) == Decimal("2500")
        change_price(engine, store)
        cache.invalidate_storefront_config_cache(store_code=store, channel_code="woocommerce")
        assert Decimal(read(first)[1]) == Decimal(read(second)[1]) == Decimal("3500")
        second[1].send("stop")
        second[0].join(10)
        assert second[0].exitcode == 0
        assert Decimal(read(start_reader())[1]) == Decimal("3500")
    finally:
        for process, connection in workers:
            if process.is_alive():
                connection.send("stop")
                process.join(10)
            if process.is_alive():
                process.terminate()
                process.join(5)
            connection.close()


def test_shared_cache_expiry_is_not_hidden_by_process_memory(database, live_test_cache):
    engine, _ = database
    client, _, store = live_test_cache
    seed(engine, store)
    with Session(engine) as db:
        assert amount(db, store) == Decimal("2500")
    change_price(engine, store)  # Simulate an out-of-band write; Redis TTL must still work.
    deadline = time.monotonic() + 5
    while list(client.scan_iter(f"storefront_config:{store}:*")) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not list(client.scan_iter(f"storefront_config:{store}:*"))
    with Session(engine) as db:
        assert amount(db, store) == Decimal("3500")
