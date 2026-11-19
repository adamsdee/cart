from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from app.models import FulfillmentEvent, OrderOperation, ProviderAssignment, ProviderStatusUpdate
from app.services import logistics_reporting as reports
from test_delivery_intake import workspace, SALE, PAYLOAD


def order(workspace, monkeypatch, number=41):
    db, client = workspace
    sale = {**deepcopy(SALE), "source_ref": f"pos_order:{number}"}
    monkeypatch.setattr("app.services.delivery_intake.fetch_sale", lambda _: sale)
    result = client.post("/delivery-intake", json={**PAYLOAD, "source_ref": sale["source_ref"]})
    assert result.status_code == 200, result.text
    return db.scalar(select(OrderOperation).where(OrderOperation.external_order_ref == sale["source_ref"]))


def assignment(db, row, at):
    value = ProviderAssignment(order_operation_id=row.id, provider_code="fez", provider_mode="manual_update", assignment_status="assigned", assigned_by="fixture@example.invalid", assigned_at=at, provider_reference="=FORMULA()")
    db.add(value); db.flush(); return value


def test_current_receipt_is_separate_from_hold_and_old_provider_stays_in_history(workspace, monkeypatch):
    db, _ = workspace; row = order(workspace, monkeypatch)
    now = datetime(2026, 11, 19, 12, tzinfo=UTC)
    row.current_status = "needs_resolution"
    assignment(db, row, now - timedelta(days=2))
    db.add(FulfillmentEvent(order_operation_id=row.id, event_type="returned_parcel_received", actor_type="user", actor_ref="fixture", occurred_at=now - timedelta(days=1)))
    db.commit()
    report = reports.report(db, date(2026, 11, 19), date(2026, 11, 19))
    assert report["current_by_provider"] == [dict(provider="Unassigned", preparing=1, in_progress=0, held=0, received_back=0), dict(provider="fez", preparing=0, in_progress=0, held=0, received_back=1)]
    assert report["current_total"] == 2
    assert report["recorded_outcomes"]["physical_receipts"] == 0
    csv = reports.exceptions_csv(db)
    assert "needs_resolution" in csv and "Confirm custody" in csv and "'=FORMULA()" in csv
    row.attempt_number = 2; row.attempt_started_at = now; row.current_status = "ready_to_pack"; db.commit()
    report = reports.report(db, date(2026, 11, 19), date(2026, 11, 19))
    assert report["current_by_provider"] == [dict(provider="Unassigned", preparing=2, in_progress=0, held=0, received_back=0)]


def test_delivered_reports_use_exact_provider_assignment_and_lagos_midnight_without_proof(workspace, monkeypatch):
    db, _ = workspace; row = order(workspace, monkeypatch)
    lower = datetime(2026, 11, 18, 23, tzinfo=UTC)
    partner = assignment(db, row, lower - timedelta(hours=1))
    for at in [lower - timedelta(seconds=1), lower, lower + timedelta(hours=1), lower + timedelta(days=1)]:
        db.add(ProviderStatusUpdate(order_operation_id=row.id, provider_assignment_id=partner.id, provider_code="fez", update_source_type="internal_manual", provider_status_code="delivered", mapped_internal_status="delivered", submitted_at=at))
    for kind, at in [("pickup_completed", lower), ("pickup_completed", lower + timedelta(hours=1)), ("returned_parcel_received", lower), ("returned_parcel_received", lower + timedelta(days=1))]:
        db.add(FulfillmentEvent(order_operation_id=row.id, event_type=kind, actor_type="user", actor_ref="fixture", occurred_at=at))
    db.commit()
    value = reports.report(db, date(2026, 11, 19), date(2026, 11, 19))
    outcomes = value["recorded_outcomes"]
    assert outcomes["delivered_provider_assignments"] == 1
    assert outcomes["delivered_by_provider"] == [dict(provider="fez", delivered_assignments=1)]
    assert outcomes["collected_orders"] == 1 and outcomes["physical_receipts"] == 1
    assert value["window_start"] == lower and value["window_end_exclusive"] == lower + timedelta(days=1)


def test_period_only_counts_recorded_actions_and_export_does_not_claim_delivery_from_stage(workspace, monkeypatch):
    db, client = workspace; row = order(workspace, monkeypatch)
    row.current_status = "in_progress"; db.commit()
    value = client.get("/logistics-report?start=2026-11-19&through=2026-11-19")
    assert value.status_code == 200, value.text
    assert value.json()["recorded_outcomes"]["delivered_provider_assignments"] == 0
    assert value.json()["current_by_provider"][0]["in_progress"] == 1
    assert client.get("/logistics-report/exceptions.csv").text.count("pos_order:41") == 0
    assert client.get("/logistics-report?start=2026-11-20&through=2026-11-19").status_code == 422
    assert client.get("/logistics-report?start=2026-01-01&through=2026-11-19").status_code == 422


def test_exception_download_is_authenticated_and_excludes_customer_contacts(workspace, monkeypatch):
    db, client = workspace; row = order(workspace, monkeypatch)
    row.current_status = "needs_resolution"; db.commit()
    response = client.get("/logistics-report/exceptions.csv")
    assert response.status_code == 200
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert 'current-delivery-exceptions.csv' in response.headers['content-disposition']
    assert row.external_order_ref in response.text
    assert '08000000000' not in response.text and 'Fixture address' not in response.text
    client.cookies.clear()
    assert client.get("/logistics-report/exceptions.csv").status_code == 401
    assert client.get("/logistics-report?start=2026-11-19&through=2026-11-19").status_code == 401
