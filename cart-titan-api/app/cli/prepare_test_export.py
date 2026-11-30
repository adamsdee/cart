"""Prepare an anonymized, repeatable set of sandbox orders from a CSV export."""
import argparse
import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path


def prepare(source: Path, destination: Path) -> None:
    with source.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result = []
    for index, row in enumerate(rows, 1):
        source_id = row["order_id"].strip()
        if not source_id:
            raise ValueError("An order is missing its ID")
        method = row.get("shipping_method", "").strip().lower()
        route = "sandbox_surulere_pickup" if "surulere store pickup" in method else "sandbox_lekki_pickup" if "lekki store pickup" in method else "sandbox_locker_pickup" if "lekki smart locker" in method else "sandbox_delivery"
        items = []
        for number in range(1, 209):
            prefix = f"Product Item {number} "
            name = row.get(prefix + "Name", "").strip()
            if not name:
                continue
            quantity = int(Decimal(row.get(prefix + "Quantity") or "0"))
            if quantity <= 0:
                raise ValueError("Order item quantity must be positive")
            total = Decimal(row.get(prefix + "Total") or "0")
            items.append({"sku": (row.get(prefix + "SKU") or f"SANDBOX-{number}")[:255], "product_name_snapshot": name[:255], "quantity_ordered": quantity, "unit_price_amount": str(total / quantity), "line_total_amount": str(total)})
        result.append({"external_order_ref": "TEST-NOV30-" + hashlib.sha256(source_id.encode()).hexdigest()[:12].upper(),
            "customer_name_snapshot": f"Test customer Nov30-{index:02}", "currency_code": row.get("order_currency", "NGN").strip() or "NGN",
            "order_total_amount": row.get("order_total") or "0", "checkout_delivery_charge_amount": row.get("shipping_total") or "0",
            "placed_at": row.get("order_date") or None, "payment_state": "cleared" if row.get("paid_date", "").strip() else "pending",
            "route_code": route, "items": items})
    if len({row["external_order_ref"] for row in result}) != len(result):
        raise ValueError("Duplicate order IDs in export")
    destination.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Prepared {len(result)} anonymized orders")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    prepare(args.source, args.destination)
