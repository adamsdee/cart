"""Print the first Woo callback without waiting for a Ymir enrichment message."""
import json
import shutil
import subprocess
from functools import cache
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from app.models.operations import OrderOperation
from app.services.packing_slips import generate_packing_slips_pdf
from app.services.ymir_ingest import ingest_ymir_normalized_order
from test_api_workflow import _build_session


FIXTURE = Path(__file__).resolve().parents[2] / "cart-titan-woo-plugin/tests/order-ingest-address-test.php"


@cache
def first_callback_json(case):
    php = shutil.which("php")
    if php:
        command = [php, str(FIXTURE), case]
    else:
        # Reuse the same PHP image and read-only mount as run_woo_regressions.sh.
        command = ["docker", "run", "--rm", "--network", "none", "-v",
                   f"{FIXTURE.parents[1]}:/plugin:ro", "-w", "/plugin", "php:8.3-cli",
                   "php", "tests/order-ingest-address-test.php", case]
    return subprocess.check_output(command, text=True)


@pytest.mark.parametrize("paper", ["a4", "thermal_4x6"])
@pytest.mark.parametrize("case", ["delivery", "billing_only", "store_pickup", "locker_pickup"])
def test_first_woo_callback_persists_address_and_prints_without_ymir(case, paper):
    envelope = json.loads(first_callback_json(case))
    with _build_session() as db:
        order_id, created = ingest_ymir_normalized_order(db, envelope)
        order = db.get(OrderOperation, order_id)
        assert created
        expected = "5 Billing Road" if case == "billing_only" else "12 Shipping Street"
        assert order.delivery_address_line_1 == expected
        assert order.delivery_postcode == ("010001" if case == "billing_only" else "010012")
        printed = " ".join(page.extract_text() for page in PdfReader(BytesIO(
            generate_packing_slips_pdf(db, [order_id], packing_slip_format=paper)
        )).pages)
        if case == "store_pickup":
            assert "Aliu Animashaun" in printed
            assert "12 Shipping Street" not in printed
        elif case == "locker_pickup":
            assert "Apo" in printed
            assert "12 Shipping Street" not in printed
        else:
            assert expected in printed
            assert ("010001" if case == "billing_only" else "010012") in printed
        assert len(db.query(OrderOperation).all()) == 1


def test_later_sparse_message_does_not_erase_the_immediate_woo_address():
    envelope = json.loads(first_callback_json("delivery"))
    with _build_session() as db:
        order_id, _ = ingest_ymir_normalized_order(db, envelope)
        order = db.get(OrderOperation, order_id)
        original = (order.delivery_address_line_1, order.delivery_address_line_2,
                    order.delivery_city, order.delivery_state, order.delivery_postcode, order.delivery_country)
        assert original[0] == "12 Shipping Street"
        del envelope["payload"]["shipping_address"]
        del envelope["payload"]["billing_address"]
        same_id, created = ingest_ymir_normalized_order(db, envelope)
        db.refresh(order)
        assert not created and same_id == order_id
        assert (order.delivery_address_line_1, order.delivery_address_line_2,
                order.delivery_city, order.delivery_state, order.delivery_postcode, order.delivery_country) == original
