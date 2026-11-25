"""Import an anonymized WooCommerce CSV into the local sandbox only."""
from __future__ import annotations

import argparse
import csv
import hashlib
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.db.session import build_engine, build_session_factory
from app.models.operations import FulfillmentRoute, OrderOperation, OrderOperationLine


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file", type=Path)
    args = parser.parse_args()
    # Never accept a database URL or use deployment environment configuration.
    database = Path(__file__).resolve().parents[2] / "sandbox.db"
    if not database.is_file():
        raise SystemExit("Local sandbox.db does not exist; initialize it first.")
    engine = build_engine(f"sqlite:///{database.as_posix()}")
    with args.csv_file.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    imported = skipped = lines = 0
    with build_session_factory(engine)() as db:
        if db.get(FulfillmentRoute, "sandbox_delivery") is None:
            db.add(FulfillmentRoute(route_code="sandbox_delivery", route_name="Sandbox delivery", handover_mode="manual"))
            db.flush()
        for row in rows:
            source_id = row.get("order_id", "").strip()
            if not source_id:
                raise ValueError("An order is missing its source ID")
            # Hash only for deduplication; never save the original order number.
            ref = "TEST-" + hashlib.sha256(source_id.encode()).hexdigest()[:16].upper()
            if db.scalar(select(OrderOperation.id).where(OrderOperation.storefront_code == "sandbox_import", OrderOperation.external_order_ref == ref)):
                skipped += 1
                continue
            placed = datetime.fromisoformat(row["order_date"].strip()) if row.get("order_date", "").strip() else None
            order = OrderOperation(external_order_ref=ref, storefront_code="sandbox_import", channel_code="ECOM",
                route_code="sandbox_delivery", current_status="needs_printing", payment_state="cleared" if row.get("paid_date", "").strip() else "pending",
                is_actionable=bool(row.get("paid_date", "").strip()), customer_name_snapshot=f"Test customer {imported + 1}",
                currency_code=row.get("order_currency", "NGN").strip() or "NGN", order_total_amount=Decimal(row.get("order_total") or "0"),
                checkout_delivery_charge_amount=Decimal(row.get("shipping_total") or "0"), placed_at=placed,
                active_attempt_key=f"sandbox_import:{ref}:1")
            db.add(order)
            db.flush()
            for n in range(1, 209):
                prefix = f"Product Item {n} "
                name = row.get(prefix + "Name", "").strip()
                if not name:
                    continue
                quantity = int(Decimal(row.get(prefix + "Quantity") or "0"))
                if quantity <= 0:
                    raise ValueError(f"Invalid quantity on imported order item {n}")
                total = Decimal(row.get(prefix + "Total") or "0")
                db.add(OrderOperationLine(order_operation_id=order.id, external_line_ref=f"item-{n}",
                    sku=(row.get(prefix + "SKU") or f"SANDBOX-{n}")[:255], product_name_snapshot=name[:255],
                    quantity_ordered=quantity, unit_price_amount=total / quantity, line_total_amount=total))
                lines += 1
            imported += 1
        db.commit()
    print(f"Imported {imported} orders and {lines} item lines; skipped {skipped} already imported orders.")


if __name__ == "__main__":
    main()
