from copy import deepcopy
from decimal import Decimal
import pytest
from sqlalchemy import func, select
from app.main import app
from app.models import FulfillmentEvent, OrderOperation, OrderOperationLine
from test_notification_handoff import engine
from test_api_workflow import (
    _build_session,
    _seed_foundation,
    _client_with_seed,
    _login,
)

SALE = {
    "source_ref": "pos_order:41",
    "revision": "a" * 64,
    "receipt_number": "Lekki 0041",
    "branch": "Lekki",
    "placed_at": "2026-10-17T23:30:00Z",
    "currency": "NGN",
    "total": "11000",
    "payment_state": "cleared",
    "customer": {"name": "Fixture", "phone": "08000000000", "email": ""},
    "address": {"address_1": "1 Test Street", "address_2": "", "city": "Lagos"},
    "lines": [
        {
            "source_line_id": "8",
            "sku": "SKU012",
            "name": "Product",
            "quantity": "2",
            "line_total": "11000",
        }
    ],
}
PAYLOAD = {
    "source_ref": "pos_order:41",
    "revision": "a" * 64,
    "origin": "walk-in",
    "goods_at_buybetter": True,
    "area_code": "yaba",
    "address_1": "1 Delivery Street",
}


@pytest.fixture
def workspace(monkeypatch):
    monkeypatch.setattr(
        "app.services.delivery_intake.fetch_sale", lambda _: deepcopy(SALE)
    )
    monkeypatch.setattr(
        "app.api.routes.delivery_intake.fetch_sale", lambda _: deepcopy(SALE)
    )
    monkeypatch.setattr(
        "httpx.post",
        lambda *a, **k: pytest.fail(
            "Intake must not write to a source, provider or notification system"
        ),
    )
    with _build_session() as db:
        _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, "ops@buybetter.ng")
        yield db, client
    app.dependency_overrides.clear()


def test_lookup_and_repeat_create_link_one_sale_and_use_ordinary_floor_workflow(
    workspace,
):
    db, client = workspace
    lookup = client.get("/delivery-intake/sale?reference=Lekki%200041")
    assert lookup.status_code == 200 and lookup.json()["existing_order_id"] is None
    assert client.get("/delivery-intake/areas").json()["items"][0]["code"] == "yaba"
    first = client.post("/delivery-intake", json=PAYLOAD)
    assert first.status_code == 200, first.text
    assert client.post("/delivery-intake", json=PAYLOAD).json() == first.json()
    oid = first.json()["order_operation_id"]
    assert (
        client.get("/delivery-intake/sale?reference=Lekki%200041").json()[
            "existing_order_id"
        ]
        == oid
    )
    order = client.get("/orders/" + oid).json()
    assert (
        order["current_status"] == "needs_printing"
        and order["payment_state"] == "cleared"
    )
    assert Decimal(order["order_total_amount"]) == 11000 and order[
        "placed_at"
    ].startswith("2026-10-17T23:30")
    assert (
        order["customer_name_snapshot"] == "Fixture"
        and order["delivery_address_line_1"] == "1 Delivery Street"
    )
    assert (
        len(order["lines"]) == 1
        and Decimal(order["lines"][0]["line_total_amount"]) == 11000
        and order["lines"][0]["quantity_ordered"] == 2
    )
    assert (
        db.scalar(
            select(func.count())
            .select_from(FulfillmentEvent)
            .where(FulfillmentEvent.event_type == "existing_sale_delivery_created")
        )
        == 1
    )
    assert (
        client.post(
            "/orders/print-batches", json={"order_operation_ids": [oid]}
        ).status_code
        == 200
    )
    assert client.post("/orders/" + oid + "/mark-picked", json={}).status_code == 200
    _login(client, "qc@buybetter.ng")
    assert client.post("/orders/" + oid + "/mark-ready", json={}).status_code == 200


def test_intake_rejects_stale_sale_missing_physical_confirmation_invalid_area_and_unauthorized(
    workspace,
):
    db, client = workspace
    for changes, status in [
        ({"revision": "b" * 64}, 409),
        ({"goods_at_buybetter": False}, 422),
        ({"area_code": "unknown"}, 422),
        ({"address_1": "   "}, 422),
    ]:
        assert (
            client.post("/delivery-intake", json={**PAYLOAD, **changes}).status_code
            == status
        )
    _login(client, "processor@buybetter.ng")
    assert client.get("/delivery-intake/sale?reference=Lekki%200041").status_code == 403
    assert client.post("/delivery-intake", json=PAYLOAD).status_code == 403
    assert (
        db.scalar(
            select(func.count())
            .select_from(OrderOperation)
            .where(OrderOperation.storefront_code == "odoo_pos")
        )
        == 0
    )


def test_competing_intake_during_source_lookup_keeps_first_destination_and_one_audit(
    workspace, monkeypatch
):
    db, client = workspace

    def lookup(_):
        monkeypatch.setattr(
            "app.services.delivery_intake.fetch_sale", lambda _: deepcopy(SALE)
        )
        first = client.post("/delivery-intake", json=PAYLOAD)
        assert first.status_code == 200
        return deepcopy(SALE)

    monkeypatch.setattr("app.services.delivery_intake.fetch_sale", lookup)
    second = client.post(
        "/delivery-intake", json={**PAYLOAD, "address_1": "Second request destination"}
    )
    assert second.status_code == 200
    order = client.get("/orders/" + second.json()["order_operation_id"]).json()
    assert order["delivery_address_line_1"] == PAYLOAD["address_1"]
    assert (
        db.scalar(
            select(func.count())
            .select_from(FulfillmentEvent)
            .where(FulfillmentEvent.event_type == "existing_sale_delivery_created")
        )
        == 1
    )


def test_intake_does_not_offer_international_addresses_as_nigerian(workspace):
    from app.models import DeliveryArea

    db, client = workspace
    area = db.scalar(
        select(DeliveryArea).where(DeliveryArea.delivery_area_code == "yaba")
    )
    area.zone_group_code = "international"
    db.commit()
    assert client.get("/delivery-intake/areas").json()["items"] == []
    assert client.post("/delivery-intake", json=PAYLOAD).status_code == 422


def test_parallel_creations_keep_one_destination_and_creation_event(
    engine, monkeypatch
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy.orm import Session
    from app.api.routes.delivery_intake import DeliveryIntakeRequest
    from app.services.delivery_intake import create_delivery
    from app.services.token_auth import AuthContext

    with Session(engine) as db:
        _seed_foundation(db)
    gate = Barrier(2)

    def lookup(_):
        gate.wait(timeout=10)
        return deepcopy(SALE)

    monkeypatch.setattr("app.services.delivery_intake.fetch_sale", lookup)
    auth = AuthContext(
        user_id=0,
        email="fixture@example.invalid",
        name="Fixture",
        provider_code=None,
        role_codes=(),
        permissions=frozenset({"provider.assign"}),
    )

    def create(address):
        with Session(engine) as db:
            return create_delivery(
                db,
                auth=auth,
                payload=DeliveryIntakeRequest(**{**PAYLOAD, "address_1": address}),
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(create, "First submitted destination")
        second = pool.submit(create, "Second submitted destination")
        assert first.result(timeout=15) == second.result(timeout=15)
    with Session(engine) as db:
        orders = list(
            db.scalars(
                select(OrderOperation).where(
                    OrderOperation.storefront_code == "odoo_pos"
                )
            )
        )
        assert len(orders) == 1
        assert orders[0].delivery_address_line_1 in {
            "First submitted destination",
            "Second submitted destination",
        }
        assert (
            db.scalar(
                select(func.count())
                .select_from(FulfillmentEvent)
                .where(FulfillmentEvent.event_type == "existing_sale_delivery_created")
            )
            == 1
        )
