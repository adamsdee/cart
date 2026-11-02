from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.auth import AuthUser
from app.models.operations import (
    DeliveryFallbackRule, DeliveryPriceRule, DeliveryPricingRule, FreeDeliveryPolicy,
    IntegrationSetting, Provider, SameDayEligibilityPolicy,
)
from app.services.coverage_workspace import list_coverage_directory
from app.services.token_auth import AuthContext


def settings_directory_counts(db: Session, auth: AuthContext) -> dict[str, int]:
    counts: dict[str, int] = {}
    if "admin.settings" in auth.permissions:
        counts.update({
            "pricingRules": db.scalar(select(func.count()).select_from(DeliveryPricingRule).where(
                DeliveryPricingRule.fulfillment_method_code.in_(("store_pickup", "locker_pickup"))
            )),
            "interstatePrices": db.scalar(select(func.count()).select_from(DeliveryPricingRule).where(
                DeliveryPricingRule.scope_type == "interstate_rate"
            )),
            # Reuse the directory's mapped/default/unmapped row selection without quoting prices.
            "coverage": len(list_coverage_directory(db, include_resolution_posture=False)["items"]),
            "deliveryRules": db.scalar(select(func.count()).select_from(DeliveryPriceRule).where(DeliveryPriceRule.is_active.is_(True))),
            "freeDelivery": db.scalar(select(func.count()).select_from(FreeDeliveryPolicy)),
            "fallbackRules": db.scalar(select(func.count()).select_from(DeliveryFallbackRule).where(DeliveryFallbackRule.is_active.is_(True))),
            "sameDayPolicies": db.scalar(select(func.count()).select_from(SameDayEligibilityPolicy).where(SameDayEligibilityPolicy.is_active.is_(True))),
            "integrations": db.scalar(select(func.count()).select_from(IntegrationSetting)),
        })
    if auth.permissions.intersection({"admin.settings", "provider.settings.approve"}):
        counts["providers"] = db.scalar(select(func.count()).select_from(Provider))
    if "staff.manage" in auth.permissions:
        counts["users"] = db.scalar(select(func.count()).select_from(AuthUser))
    return counts
