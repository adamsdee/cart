from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import (
    DeliveryArea,
    DeliveryAreaCoverage,
    DeliveryPriceRule,
    DeliveryRouteEligibility,
    ReferenceLga,
)
from app.repositories.delivery_rules import (
    create_delivery_area,
    create_delivery_area_coverage,
    create_delivery_price_rule,
    create_delivery_route_eligibility,
)
from app.services.reference_geography import NIGERIA_REFERENCE_STATES
from app.services.storefront_scope import UBY_STORE_CODE

STANDARD_DELIVERY_EXCLUDED_STATES = {"LA"}
STANDARD_DELIVERY_PRICE_AMOUNT = Decimal("6500.00")
STANDARD_DELIVERY_SOURCE_NOTE = "Standard delivery coverage seeded at NGN 6,500."
STANDARD_DELIVERY_STATE_NAMES = {row["state_code"]: row["state_name"] for row in NIGERIA_REFERENCE_STATES}
STANDARD_DELIVERY_STATES = tuple(
    row["state_code"] for row in NIGERIA_REFERENCE_STATES if row["state_code"] not in STANDARD_DELIVERY_EXCLUDED_STATES
)


def ensure_standard_delivery_seed(db: Session) -> dict[str, int]:
    created_areas = 0
    created_coverage = 0
    created_eligibility = 0
    created_prices = 0

    for state_code in STANDARD_DELIVERY_STATES:
        area_code = f"{state_code.lower()}_standard_delivery"
        area = db.scalar(
            select(DeliveryArea)
            .where(DeliveryArea.store_code == UBY_STORE_CODE)
            .where(DeliveryArea.delivery_area_code == area_code)
            .limit(1)
        )
        if area is None:
            area = create_delivery_area(
                db,
                DeliveryArea(
                    store_code=UBY_STORE_CODE,
                    delivery_area_code=area_code,
                    state_code=state_code,
                    city_label=f"{STANDARD_DELIVERY_STATE_NAMES.get(state_code, state_code)} standard delivery",
                    zone_group_code="interstate",
                    is_active=True,
                ),
            )
            created_areas += 1
        elif area.zone_group_code != "interstate":
            area.zone_group_code = "interstate"

        lgas = list(
            db.scalars(
                select(ReferenceLga)
                .where(ReferenceLga.state_code == state_code)
                .where(ReferenceLga.is_active.is_(True))
            )
        )
        for lga in lgas:
            coverage = db.scalar(
                select(DeliveryAreaCoverage)
                .where(DeliveryAreaCoverage.store_code == UBY_STORE_CODE)
                .where(DeliveryAreaCoverage.delivery_area_code == area_code)
                .where(DeliveryAreaCoverage.reference_lga_code == lga.lga_code)
                .limit(1)
            )
            if coverage is None:
                create_delivery_area_coverage(
                    db,
                    DeliveryAreaCoverage(
                        store_code=UBY_STORE_CODE,
                        delivery_area_code=area_code,
                        reference_lga_code=lga.lga_code,
                        visible=True,
                        serviceable=True,
                        source_note=STANDARD_DELIVERY_SOURCE_NOTE,
                    ),
                )
                created_coverage += 1

        eligibility = db.scalar(
            select(DeliveryRouteEligibility)
            .where(DeliveryRouteEligibility.store_code == UBY_STORE_CODE)
            .where(DeliveryRouteEligibility.delivery_area_code == area_code)
            .where(DeliveryRouteEligibility.fulfillment_method_code == "delivery")
            .where(DeliveryRouteEligibility.service_level_code == "standard")
            .where(DeliveryRouteEligibility.is_active.is_(True))
            .limit(1)
        )
        if eligibility is None:
            create_delivery_route_eligibility(
                db,
                DeliveryRouteEligibility(
                    store_code=UBY_STORE_CODE,
                    delivery_area_code=area_code,
                    fulfillment_method_code="delivery",
                    service_level_code="standard",
                    is_allowed=True,
                    is_active=True,
                    source_note=STANDARD_DELIVERY_SOURCE_NOTE,
                ),
            )
            created_eligibility += 1

        price = db.scalar(
            select(DeliveryPriceRule)
            .where(DeliveryPriceRule.store_code == UBY_STORE_CODE)
            .where(DeliveryPriceRule.delivery_area_code == area_code)
            .where(DeliveryPriceRule.fulfillment_method_code == "delivery")
            .where(DeliveryPriceRule.service_level_code == "standard")
            .where(DeliveryPriceRule.is_active.is_(True))
            .limit(1)
        )
        if price is None:
            create_delivery_price_rule(
                db,
                DeliveryPriceRule(
                    store_code=UBY_STORE_CODE,
                    delivery_area_code=area_code,
                    fulfillment_method_code="delivery",
                    service_level_code="standard",
                    customer_charge_amount=STANDARD_DELIVERY_PRICE_AMOUNT,
                    currency_code="NGN",
                    priority=100,
                    source_note=STANDARD_DELIVERY_SOURCE_NOTE,
                    is_active=True,
                ),
            )
            created_prices += 1

    db.commit()
    return {
        "areas_created": created_areas,
        "coverage_created": created_coverage,
        "eligibility_created": created_eligibility,
        "prices_created": created_prices,
    }
