from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel


class WooQuoteCartLine(BaseModel):
    line_ref: str | None = None
    product_ref: str | None = None
    sku: str | None = None
    name: str | None = None
    quantity: Decimal | int | float | None = None
    unit_price_amount: Decimal | int | float | None = None
    weight_grams: int | None = None


class WooQuoteCart(BaseModel):
    subtotal_amount: Decimal | int | float
    discounted_subtotal_amount: Decimal | int | float | None = None
    lines: list[WooQuoteCartLine]


class WooQuoteCustomerContext(BaseModel):
    country_code: str | None = None
    state_code: str | None = None
    state_name: str | None = None
    city_name: str | None = None
    delivery_area_code: str | None = None
    postal_code: str | None = None


class WooQuoteFulfillmentIntent(BaseModel):
    mode: str | None = None
    pickup_location_code: str | None = None
    locker_location_code: str | None = None


class WooQuoteRequest(BaseModel):
    channel: str
    store_code: str
    currency: str = "NGN"
    cart: WooQuoteCart
    customer_context: WooQuoteCustomerContext
    fulfillment_intent: WooQuoteFulfillmentIntent
    requested_at: str | None = None
