"""Initialize only the isolated Render sandbox and start its web service."""
import json
import os
from datetime import datetime
from decimal import Decimal
from pathlib import Path

url = os.environ.get("CART_TITAN_DATABASE_URL", "")
if url.startswith("postgres://"):
    url = "postgresql+psycopg://" + url[len("postgres://"):]
elif url.startswith("postgresql://"):
    url = "postgresql+psycopg://" + url[len("postgresql://"):]
if not url.startswith("postgresql+psycopg://"):
    raise SystemExit("A separate PostgreSQL sandbox database is required")
if not all(os.environ.get(k) for k in ("CART_TITAN_AUTH_JWT_SECRET", "CART_TITAN_AUTH_SEED_ADMIN_EMAIL", "CART_TITAN_AUTH_SEED_ADMIN_PASSWORD")):
    raise SystemExit("Sandbox authentication environment variables are required")
os.environ["CART_TITAN_DATABASE_URL"] = url

from sqlalchemy import select
from app.cli.migrate import main as migrate
from app.cli.bootstrap_auth import main as bootstrap
from app.db.session import SessionLocal
from app.models.operations import FulfillmentRoute, OrderOperation, OrderOperationLine
from app.services.sandbox_orders import map_unassigned_sandbox_orders
from app.services.sandbox_qc_user import ensure_sandbox_qc_user
from app.services.sandbox_fixtures import seed_sandbox_fixtures

migrate()
bootstrap()
with SessionLocal() as db:
    ensure_sandbox_qc_user(db, os.environ["CART_TITAN_AUTH_SEED_ADMIN_PASSWORD"])
    if db.get(FulfillmentRoute, "sandbox_delivery") is None:
        db.add(FulfillmentRoute(route_code="sandbox_delivery", route_name="Sandbox delivery", handover_mode="manual"))
        db.flush()
    new_rows = json.loads(Path("data/sandbox_orders_20261130.json").read_text(encoding="utf-8"))
    print(f"Added {seed_sandbox_fixtures(db, new_rows)} anonymized test orders")
    for row in json.loads(Path("data/sandbox_orders.json").read_text(encoding="utf-8")):
        ref = row["external_order_ref"]
        if db.scalar(select(OrderOperation.id).where(OrderOperation.storefront_code == "sandbox_import", OrderOperation.external_order_ref == ref)):
            continue
        order = OrderOperation(external_order_ref=ref, storefront_code="sandbox_import", channel_code="ECOM",
            route_code="sandbox_delivery", current_status="needs_printing", payment_state=row["payment_state"],
            is_actionable=row["payment_state"] == "cleared", customer_name_snapshot=row["customer_name_snapshot"],
            currency_code=row["currency_code"], order_total_amount=Decimal(str(row["order_total_amount"])),
            checkout_delivery_charge_amount=Decimal(str(row["checkout_delivery_charge_amount"])),
            placed_at=datetime.fromisoformat(row["placed_at"]) if row["placed_at"] else None,
            active_attempt_key=f"sandbox_import:{ref}:1")
        db.add(order)
        db.flush()
        for n, item in enumerate(row["items"], 1):
            db.add(OrderOperationLine(order_operation_id=order.id, external_line_ref=f"item-{n}",
                sku=item["sku"], product_name_snapshot=item["product_name_snapshot"], quantity_ordered=item["quantity_ordered"],
                unit_price_amount=Decimal(str(item["unit_price_amount"])), line_total_amount=Decimal(str(item["line_total_amount"]))))
    db.flush()
    print(f"Prepared {map_unassigned_sandbox_orders(db)} sandbox orders for printing")
    db.commit()

import uvicorn
uvicorn.run("app.sandbox_web:app", host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
