from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import logging
import pickle
from uuid import uuid4
from weakref import WeakKeyDictionary, ref

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import (
    DeliveryAreaCoverage,
    DeliveryArea,
    DeliveryAreaAlias,
    DeliveryFallbackRule,
    DeliveryPriceRule,
    DeliveryPricingRule,
    DeliveryRouteEligibility,
    FreeDeliveryPolicy,
    FulfillmentLogicRule,
    ReferenceLga,
    ReferenceState,
    SameDayEligibilityPolicy,
)
from app.repositories.delivery_rules import (
    list_delivery_area_coverage_rows,
    list_delivery_area_aliases,
    list_delivery_areas,
    list_delivery_fallback_rules,
    list_delivery_price_rules,
    list_delivery_route_eligibility_rules,
    list_reference_lgas,
    list_reference_states,
    list_same_day_eligibility_policies,
)
from app.repositories.settings import list_free_delivery_policies, list_fulfillment_rules, list_pricing_rules


@dataclass(frozen=True)
class StorefrontConfigSnapshot:
    store_code: str
    channel_code: str | None
    delivery_areas: tuple[DeliveryArea, ...]
    delivery_area_aliases: tuple[DeliveryAreaAlias, ...]
    delivery_area_coverage_rows: tuple[DeliveryAreaCoverage, ...]
    reference_states: tuple[ReferenceState, ...]
    reference_lgas: tuple[ReferenceLga, ...]
    delivery_price_rules: tuple[DeliveryPriceRule, ...]
    delivery_route_eligibility_rules: tuple[DeliveryRouteEligibility, ...]
    delivery_fallback_rules: tuple[DeliveryFallbackRule, ...]
    same_day_eligibility_policies: tuple[SameDayEligibilityPolicy, ...]
    free_delivery_policies: tuple[FreeDeliveryPolicy, ...]
    fulfillment_rules: tuple[FulfillmentLogicRule, ...]
    pricing_rules: tuple[DeliveryPricingRule, ...]


logger = logging.getLogger(__name__)
# Without Redis, reuse only within the caller's current database transaction.
# A new request/session must read the database, never another process's memory.
_SESSION_CACHE: WeakKeyDictionary = WeakKeyDictionary()


def get_storefront_config_snapshot(
    db: Session,
    *,
    store_code: str,
    channel_code: str | None = None,
) -> StorefrontConfigSnapshot:
    cache_key = _in_process_cache_key(store_code=store_code, channel_code=channel_code)
    redis_client = _get_redis_client()
    if redis_client is None:
        cached = _SESSION_CACHE.get(db, {}).get(cache_key)
        transaction = db.get_transaction()
        if cached is not None and transaction is not None and cached[0]() is transaction:
            return cached[1]
        snapshot = _build_storefront_config_snapshot(db, store_code=store_code, channel_code=channel_code)
        transaction = db.get_transaction()
        if transaction is not None:
            _SESSION_CACHE.setdefault(db, {})[cache_key] = (ref(transaction), snapshot)
        return snapshot

    shared_key = None
    try:
        # Only writers advance the generation. A cold reader must never
        # overwrite an invalidation that happens while it is loading data.
        generation = redis_client.get(_redis_generation_key(store_code)) or b"initial"
        shared_key = _redis_cache_key(store_code=store_code, channel_code=channel_code) + ":" + generation.decode()
        cached_bytes = redis_client.get(shared_key)
        if isinstance(cached_bytes, bytes):
            try:
                restored = pickle.loads(cached_bytes)
                if isinstance(restored, StorefrontConfigSnapshot) and restored.store_code == store_code and restored.channel_code == channel_code:
                    return restored
            except (pickle.PickleError, EOFError, AttributeError, ImportError, TypeError):
                logger.warning("Discarding an unreadable storefront configuration cache entry")
    except RedisError:
        # Checkout can still use authoritative data while Redis is unavailable.
        shared_key = None
        logger.warning("Storefront configuration cache unavailable; reading the database")

    snapshot = _build_storefront_config_snapshot(db, store_code=store_code, channel_code=channel_code)
    if shared_key is not None:
        try:
            redis_client.set(shared_key, pickle.dumps(snapshot), ex=get_settings().cache_redis_ttl_seconds)
        except RedisError:
            logger.warning("Could not cache storefront configuration; returning the database result")
    return snapshot


def invalidate_storefront_config_cache(*, store_code: str, channel_code: str | None) -> None:
    # Shared rules and channel-less diagnostic reads overlap channel-specific
    # snapshots, so invalidate this store's whole generation, not other stores.
    for cache in list(_SESSION_CACHE.values()):
        for key in [key for key in cache if key == store_code or key.startswith(f"{store_code}:")]:
            cache.pop(key, None)
    redis_client = _get_redis_client()
    if redis_client is not None:
        try:
            # An in-flight reader may finish after this call. It can only fill
            # its old generation; subsequent requests read the new generation.
            redis_client.set(_redis_generation_key(store_code), uuid4().hex.encode())
            redis_keys = redis_client.keys(_redis_store_pattern(store_code))
            redis_client.delete(_redis_cache_key(store_code=store_code, channel_code=None), *redis_keys)
        except RedisError as exc:
            # Writers commit before invalidating. Do not report a fully applied
            # change when other processes could still read a previous quote.
            raise HTTPException(status_code=503, detail="The setting was saved, but checkout quotes could not be refreshed. Retry saving when the cache connection is restored.") from exc


def clear_storefront_config_cache() -> None:
    _SESSION_CACHE.clear()
    get_settings.cache_clear()
    _get_redis_client.cache_clear()
    redis_client = _get_redis_client()
    if redis_client is not None:
        redis_keys = redis_client.keys(_redis_store_pattern("*")) + redis_client.keys("storefront_config_version:*")
        if redis_keys:
            redis_client.delete(*redis_keys)
    _get_redis_client.cache_clear()


def clear_in_process_storefront_config_cache() -> None:
    _SESSION_CACHE.clear()


def _build_storefront_config_snapshot(db: Session, *, store_code: str, channel_code: str | None) -> StorefrontConfigSnapshot:
    return StorefrontConfigSnapshot(
        store_code=store_code,
        channel_code=channel_code,
        delivery_areas=tuple(
            area for area in list_delivery_areas(db) if area.store_code == store_code and area.is_active
        ),
        delivery_area_aliases=tuple(
            alias for alias in list_delivery_area_aliases(db) if alias.store_code == store_code and alias.is_active
        ),
        delivery_area_coverage_rows=tuple(
            row for row in list_delivery_area_coverage_rows(db) if row.store_code == store_code
        ),
        reference_states=tuple(list_reference_states(db)),
        reference_lgas=tuple(list_reference_lgas(db)),
        delivery_price_rules=tuple(
            rule
            for rule in list_delivery_price_rules(db)
            if _is_live_storefront_rule(rule.store_code, rule.channel_code, "approved", rule.is_active, store_code, channel_code)
        ),
        delivery_route_eligibility_rules=tuple(
            rule
            for rule in list_delivery_route_eligibility_rules(db)
            if _is_live_storefront_rule(rule.store_code, rule.channel_code, "approved", rule.is_active, store_code, channel_code)
        ),
        delivery_fallback_rules=tuple(
            rule
            for rule in list_delivery_fallback_rules(db)
            if _is_live_storefront_rule(rule.store_code, rule.channel_code, "approved", rule.is_active, store_code, channel_code)
        ),
        same_day_eligibility_policies=tuple(
            policy
            for policy in list_same_day_eligibility_policies(db)
            if _is_live_storefront_rule(policy.store_code, policy.channel_code, "approved", policy.is_active, store_code, channel_code)
        ),
        free_delivery_policies=tuple(
            policy
            for policy in list_free_delivery_policies(db)
            if _matches_storefront_scope(policy.store_code, policy.channel_code, store_code, channel_code)
        ),
        fulfillment_rules=tuple(
            rule
            for rule in list_fulfillment_rules(db)
            if _is_live_storefront_rule(rule.store_code, rule.channel_code, rule.approval_status, rule.is_active, store_code, channel_code)
        ),
        pricing_rules=tuple(
            rule
            for rule in list_pricing_rules(db)
            if _is_live_storefront_rule(rule.store_code, rule.channel_code, rule.approval_status, rule.is_active, store_code, channel_code)
        ),
    )


@lru_cache(maxsize=1)
def _get_redis_client():
    settings = get_settings()
    if not settings.cache_redis_url:
        return None
    return _build_redis_client(settings)


def _build_redis_client(settings):
    import redis

    return redis.Redis.from_url(settings.cache_redis_url, socket_connect_timeout=1, socket_timeout=1)


def _redis_generation_key(store_code: str) -> str:
    return f"storefront_config_version:{store_code}"


def _redis_cache_key(*, store_code: str, channel_code: str | None) -> str:
    if not channel_code:
        return f"storefront_config:{store_code}:delivery-offers-v1"
    return f"storefront_config:{store_code}:{channel_code}:delivery-offers-v1"


def _redis_store_pattern(store_code: str) -> str:
    if store_code == "*":
        return "storefront_config:*"
    return f"storefront_config:{store_code}:*"


def _in_process_cache_key(*, store_code: str, channel_code: str | None) -> str:
    return store_code if not channel_code else f"{store_code}:{channel_code}"


def _is_live_storefront_rule(
    rule_store_code: str,
    rule_channel_code: str | None,
    approval_status: str,
    is_active: bool,
    requested_store_code: str,
    requested_channel_code: str | None,
) -> bool:
    if rule_store_code != requested_store_code:
        return False
    if requested_channel_code and rule_channel_code not in (None, requested_channel_code):
        return False
    if approval_status != "approved" or not is_active:
        return False
    return True


def _matches_storefront_scope(
    rule_store_code: str,
    rule_channel_code: str | None,
    requested_store_code: str,
    requested_channel_code: str | None,
) -> bool:
    if rule_store_code != requested_store_code:
        return False
    if requested_channel_code and rule_channel_code not in (None, requested_channel_code):
        return False
    return True
