"""Commercial evidence for the existing audited free-goods exception."""
from decimal import Decimal, InvalidOperation


def normalize_charges(value):
    if not isinstance(value, dict) or set(value) != {"shipping", "fees", "tax"}:
        return None
    try:
        amounts = {key: Decimal(str(amount)) for key, amount in value.items()}
        if any(not amount.is_finite() or amount < 0 for amount in amounts.values()):
            return None
        return {key: str(amount.quantize(Decimal("0.01"))) for key, amount in amounts.items()}
    except (InvalidOperation, ValueError, TypeError):
        return None


def approval_snapshot(operation, lines):
    money = lambda value: str(Decimal(value or 0).quantize(Decimal("0.01")))
    return {
        "total": money(operation.order_total_amount), "currency": operation.currency_code,
        "charges": normalize_charges(operation.source_charge_breakdown),
        "route": operation.route_code, "location": operation.pickup_location_code,
        "items": sorted([[str(line.external_line_ref or ""), str(line.product_ref or ""), line.sku,
                          line.quantity_ordered, money(line.unit_price_amount), money(line.line_total_amount)] for line in lines]),
    }


def paid_free_goods_error(operation, lines):
    if operation.payment_state != "cleared":
        return "delivery and fees must be paid before approving free merchandise"
    if not lines or any(line.quantity_ordered <= 0 for line in lines):
        return "positive quantities on every real item are required"
    if any(line.unit_price_amount != 0 or line.line_total_amount != 0 for line in lines):
        return "this exception requires zero-priced merchandise"
    charges = normalize_charges(operation.source_charge_breakdown)
    if charges is None or sum((Decimal(value) for value in charges.values()), Decimal("0")) != operation.order_total_amount:
        return "verified shipping, fees and tax must explain the entire paid total; refresh the source charges"
    return None


def has_approved_exception(operation):
    if not operation.approved_zero_value_exception:
        return False
    if operation.order_total_amount == 0:
        return True  # Preserve the existing fully waived replacement/correction path.
    snapshot = operation.zero_value_exception_snapshot or {}
    return bool(operation.order_total_amount > 0 and operation.payment_state == "cleared"
                and snapshot.get("total") == str(Decimal(str(operation.order_total_amount)).quantize(Decimal("0.01")))
                and snapshot.get("currency") == operation.currency_code
                and snapshot.get("charges") == normalize_charges(operation.source_charge_breakdown))
