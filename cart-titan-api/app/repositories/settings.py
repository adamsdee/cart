from __future__ import annotations

from typing import TypeVar
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.operations import DeliveryPricingRule, FreeDeliveryPolicy, FulfillmentLogicRule, IntegrationSetting

T = TypeVar("T", FulfillmentLogicRule, DeliveryPricingRule, IntegrationSetting)


def list_fulfillment_rules(db: Session) -> list[FulfillmentLogicRule]:
    stmt: Select[tuple[FulfillmentLogicRule]] = select(FulfillmentLogicRule).order_by(FulfillmentLogicRule.rule_name.asc())
    return list(db.scalars(stmt))


def get_fulfillment_rule(db: Session, rule_id: UUID) -> FulfillmentLogicRule | None:
    return db.get(FulfillmentLogicRule, rule_id)


def create_fulfillment_rule(db: Session, rule: FulfillmentLogicRule) -> FulfillmentLogicRule:
    db.add(rule)
    db.flush()
    return rule


def list_pricing_rules(db: Session) -> list[DeliveryPricingRule]:
    stmt: Select[tuple[DeliveryPricingRule]] = select(DeliveryPricingRule).order_by(DeliveryPricingRule.rule_name.asc())
    return list(db.scalars(stmt))


def get_pricing_rule(db: Session, rule_id: UUID) -> DeliveryPricingRule | None:
    return db.get(DeliveryPricingRule, rule_id)


def create_pricing_rule(db: Session, rule: DeliveryPricingRule) -> DeliveryPricingRule:
    db.add(rule)
    db.flush()
    return rule


def list_free_delivery_policies(db: Session) -> list[FreeDeliveryPolicy]:
    stmt: Select[tuple[FreeDeliveryPolicy]] = select(FreeDeliveryPolicy).order_by(
        FreeDeliveryPolicy.store_code.asc(),
        FreeDeliveryPolicy.channel_code.asc().nulls_first(),
        FreeDeliveryPolicy.effective_from.desc().nulls_last(),
        FreeDeliveryPolicy.created_at.desc(),
    )
    return list(db.scalars(stmt))


def get_free_delivery_policy_by_id(db: Session, policy_id: UUID) -> FreeDeliveryPolicy | None:
    return db.get(FreeDeliveryPolicy, policy_id)


def get_free_delivery_policy(db: Session, *, store_code: str, channel_code: str | None) -> FreeDeliveryPolicy | None:
    stmt: Select[tuple[FreeDeliveryPolicy]] = select(FreeDeliveryPolicy).where(
        FreeDeliveryPolicy.store_code == store_code,
        FreeDeliveryPolicy.channel_code.is_(None) if channel_code is None else FreeDeliveryPolicy.channel_code == channel_code,
    ).order_by(FreeDeliveryPolicy.effective_from.desc().nulls_last(), FreeDeliveryPolicy.created_at.desc())
    return db.scalar(stmt)


def create_free_delivery_policy(db: Session, policy: FreeDeliveryPolicy) -> FreeDeliveryPolicy:
    db.add(policy)
    db.flush()
    return policy


def list_integration_settings(db: Session) -> list[IntegrationSetting]:
    stmt: Select[tuple[IntegrationSetting]] = select(IntegrationSetting).order_by(IntegrationSetting.connection_name.asc())
    return list(db.scalars(stmt))


def get_integration_setting(db: Session, integration_id: UUID) -> IntegrationSetting | None:
    return db.get(IntegrationSetting, integration_id)


def get_integration_setting_by_code(db: Session, connection_code: str) -> IntegrationSetting | None:
    stmt: Select[tuple[IntegrationSetting]] = select(IntegrationSetting).where(IntegrationSetting.connection_code == connection_code)
    return db.scalar(stmt)


def create_integration_setting(db: Session, setting: IntegrationSetting) -> IntegrationSetting:
    db.add(setting)
    db.flush()
    return setting
