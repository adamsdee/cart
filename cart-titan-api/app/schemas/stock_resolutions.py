from typing import Literal
from uuid import UUID, uuid4
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class MissingItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_line_id: UUID
    missing_quantity: int = Field(gt=0)


class MarkPendingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Literal["product_unavailable"] = "product_unavailable"
    items: list[MissingItem] = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=2000)
    request_id: UUID = Field(default_factory=uuid4)


class RecoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(min_length=3, max_length=2000)


class AbandonDecisionRequest(RecoveryRequest):
    request_id: UUID
    decision_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class FinancialJournalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    journal_id: int = Field(gt=0)
    decision_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class WarehouseQuantity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_ref: str = Field(min_length=1, max_length=255)
    quantity_present: int = Field(ge=0)


class WarehouseCancellationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: Literal[True]
    note: str = Field(min_length=3, max_length=2000)
    items: list[WarehouseQuantity] = Field(min_length=1, max_length=100)


class ItemDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution_item_id: UUID
    outcome: Literal["refund", "swap"]
    replacement_product_ref: str | None = Field(default=None, max_length=255)
    replacement_price_version: str | None = Field(default=None, max_length=128)
    replacement_unit_price: str | None = Field(default=None, max_length=32)


class CustomerDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["cancel_order", "resolve_items"]
    customer_confirmed: Literal[True]
    money_review_version: str | None = Field(default=None, max_length=128)
    contact_channel: Literal["phone", "whatsapp", "email", "in_person"]
    note: str = Field(min_length=3, max_length=2000)
    items: list[ItemDecision] = Field(default_factory=list, max_length=100)


class StockAlertItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=1, max_length=255)
    missing_quantity: int = Field(gt=0)
    external_line_ref: str | None = None


class StockAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_system: str = Field(default="woocommerce", max_length=80)
    items: list[StockAlertItem] = Field(min_length=1, max_length=100)
    note: str = Field(default="Odoo cannot supply this order", max_length=2000)
    event_id: UUID
    expected_order_version: str | None = Field(default=None, max_length=512)
