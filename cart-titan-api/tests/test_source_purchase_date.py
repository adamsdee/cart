from copy import deepcopy
from datetime import datetime, UTC
from app.models import OrderOperation
from app.services.ymir_ingest import ingest_ymir_normalized_order
from test_api_workflow import _build_session
from test_fulfillment_choice_recovery import source


def test_delayed_event_uses_original_purchase_date_and_replay_cannot_change_it():
    with _build_session() as db:
        payload = source()
        payload['payload']['occurred_at'] = '2026-10-19T10:00:00Z'
        payload['payload']['placed_at'] = '2026-10-17T23:30:00Z'
        oid,_=ingest_ymir_normalized_order(db,payload)
        op=db.get(OrderOperation,oid)
        assert op.placed_at.replace(tzinfo=UTC)==datetime(2026,10,17,23,30,tzinfo=UTC)
        replay=deepcopy(payload)
        replay['payload']['occurred_at']='2026-10-20T10:00:00Z'
        replay['payload']['placed_at']='2026-10-20T10:00:00Z'
        ingest_ymir_normalized_order(db,replay)
        assert op.placed_at.replace(tzinfo=UTC)==datetime(2026,10,17,23,30,tzinfo=UTC)


def test_legacy_payload_without_purchase_date_retains_timestamp_contract():
    with _build_session() as db:
        payload=source()
        payload['payload']['occurred_at']='2026-10-19T10:00:00Z'
        oid,_=ingest_ymir_normalized_order(db,payload)
        assert db.get(OrderOperation,oid).placed_at.replace(tzinfo=UTC)==datetime(2026,10,19,10,tzinfo=UTC)


import pytest
from io import BytesIO
from pypdf import PdfReader
from app.main import app
from app.services.packing_slips import generate_packing_slips_pdf
from app.services.ymir_ingest import YmirOrderIngestValidationError
from test_api_workflow import _seed_foundation, _client_with_seed, _login


@pytest.mark.parametrize("format_name", ["letter", "thermal_4x6"])
def test_lagos_midnight_purchase_agrees_in_queue_and_print(format_name):
    with _build_session() as db:
        op = _seed_foundation(db)
        op.placed_at = datetime(2026, 10, 17, 23, 30, tzinfo=UTC)
        db.commit()
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        body = client.get("/orders?bucket=needs_printing&date_from=2026-10-18&date_to=2026-10-18").json()
        assert body["total"] == 1
        assert body["items"][0]["placed_at"].startswith("2026-10-17T23:30")
        assert client.get("/orders?bucket=needs_printing&date_to=2026-10-17").json()["total"] == 0
        pdf = generate_packing_slips_pdf(db, [op.id], packing_slip_format=format_name)
        text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
        assert "18/10/2026" in text and "17/10/2026" not in text
    app.dependency_overrides.clear()


def test_missing_source_dates_are_not_invented_and_invalid_purchase_date_is_rejected():
    with _build_session() as db:
        payload = source()
        payload.pop("occurred_at", None)
        payload["payload"].pop("occurred_at", None)
        oid, _ = ingest_ymir_normalized_order(db, payload)
        assert db.get(OrderOperation, oid).placed_at is None
    with _build_session() as db:
        payload = source()
        payload["payload"]["placed_at"] = "not-a-date"
        with pytest.raises(YmirOrderIngestValidationError, match="placed_at"):
            ingest_ymir_normalized_order(db, payload)
