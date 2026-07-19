from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import pickle

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import (
    DeliveryArea,
    DeliveryAreaAlias,
    DeliveryFallbackRule,
    DeliveryPriceRule,
    DeliveryPricingRule,
    DeliveryRouteEligibility,
    FulfillmentLogicRule,
    SameDayEligibilityPolicy,
)
from app.repositories.delivery_rules import (
    list_delivery_area_aliases,
    list_delivery_areas,
    list_delivery_fallback_rules,
    list_delivery_price_rules,
    list_delivery_route_eligibility_rules,
    list_same_day_eligibility_policies,
)
from app.repositories.settings import list_fulfillment_rules, list_pricing_rules


@dataclass(frozen=True)
class StorefrontConfigSnapshot:
    store_code: str
    delivery_areas: tuple[DeliveryArea, ...]
    delivery_area_aliases: tuple[DeliveryAreaAlias, ...]
    delivery_price_rules: tuple[DeliveryPriceRule, ...]
    delivery_route_eligibility_rules: tuple[DeliveryRouteEligibility, ...]
    delivery_fallback_rules: tuple[DeliveryFallbackRule, ...]
    same_day_eligibility_policies: tuple[SameDayEligibilityPolicy, ...]
    fulfillment_rules: tuple[FulfillmentLogicRule, ...]
    pricing_rules: tuple[DeliveryPricingRule, ...]


_CACHE: dict[str, StorefrontConfigSnapshot] = {}


def get_storefront_config_snapshot(
    db: Session,
    *,
    store_code: str,
    channel_code: str | None = None,
) -> StorefrontConfigSnapshot:
    cache_key = store_code
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached

    redis_client = _get_redis_client()
    if redis_client is not None:
        cached_bytes = redis_client.get(_redis_cache_key(store_code=store_code))
        if isinstance(cached_bytes, bytes):
            restored = pickle.loads(cached_bytes)
            _CACHE[cache_key] = restored
            return restored

    snapshot = _build_storefront_config_snapshot(db, store_code=store_code)
    _CACHE[cache_key] = snapshot
    if redis_client is not None:
        redis_client.set(
            _redis_cache_key(store_code=store_code),
            pickle.dumps(snapshot),
            ex=get_settings().cache_redis_ttl_seconds,
        )
    return snapshot


def invalidate_storefront_config_cache(*, store_code: str, channel_code: str | None) -> None:
    _CACHE.pop(store_code, None)
    redis_client = _get_redis_client()
    if redis_client is not None:
        redis_client.delete(_redis_cache_key(store_code=store_code))


def clear_storefront_config_cache() -> None:
    _CACHE.clear()
    get_settings.cache_clear()
    _get_redis_client.cache_clear()
    redis_client = _get_redis_client()
    if redis_client is not None:
        redis_keys = redis_client.keys(_redis_store_pattern("*"))
        if redis_keys:
            redis_client.delete(*redis_keys)
    _get_redis_client.cache_clear()


def clear_in_process_storefront_config_cache() -> None:
    _CACHE.clear()


def _build_storefront_config_snapshot(db: Session, *, store_code: str) -> StorefrontConfigSnapshot:
    return StorefrontConfigSnapshot(
        store_code=store_code,
        delivery_areas=tuple(
            area for area in list_delivery_areas(db) if area.store_code == store_code and area.is_active
        ),
        delivery_area_aliases=tuple(
            alias for alias in list_delivery_area_aliases(db) if alias.store_code == store_code and alias.is_active
        ),
        delivery_price_rules=tuple(
            rule
            for rule in list_delivery_price_rules(db)
            if _is_live_storefront_rule(rule.store_code, "approved", rule.is_active, store_code)
        ),
        delivery_route_eligibility_rules=tuple(
            rule
            for rule in list_delivery_route_eligibility_rules(db)
            if _is_live_storefront_rule(rule.store_code, "approved", rule.is_active, store_code)
        ),
        delivery_fallback_rules=tuple(
            rule
            for rule in list_delivery_fallback_rules(db)
            if _is_live_storefront_rule(rule.store_code, "approved", rule.is_active, store_code)
        ),
        same_day_eligibility_policies=tuple(
            policy
            for policy in list_same_day_eligibility_policies(db)
            if _is_live_storefront_rule(policy.store_code, "approved", policy.is_active, store_code)
        ),
        fulfillment_rules=tuple(
            rule
            for rule in list_fulfillment_rules(db)
            if _is_live_storefront_rule(rule.store_code, rule.approval_status, rule.is_active, store_code)
        ),
        pricing_rules=tuple(
            rule
            for rule in list_pricing_rules(db)
            if _is_live_storefront_rule(rule.store_code, rule.approval_status, rule.is_active, store_code)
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

    return redis.Redis.from_url(settings.cache_redis_url)


def _redis_cache_key(*, store_code: str) -> str:
    return f"storefront_config:{store_code}"


def _redis_store_pattern(store_code: str) -> str:
    if store_code == "*":
        return "storefront_config:*"
    return f"storefront_config:{store_code}*"


def _is_live_storefront_rule(
    rule_store_code: str,
    approval_status: str,
    is_active: bool,
    requested_store_code: str,
) -> bool:
    if rule_store_code != requested_store_code:
        return False
    if approval_status != "approved" or not is_active:
        return False
    return True
