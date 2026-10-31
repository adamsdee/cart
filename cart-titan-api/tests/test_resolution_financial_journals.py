from uuid import UUID

from sqlalchemy import select

from app.models import ResolutionCase, ResolutionFinancialReceipt
from app.services import resolution_gateway as gateway
from test_api_workflow import _login
from test_stock_resolutions import stock_order
from test_resolution_refund_receipts import prepare, upload


def available(monkeypatch):
    journal = {"id": 7, "name": "Business Bank", "company_id": 3, "currency": "NGN", "purpose": "refund"}
    monkeypatch.setattr(gateway, "financial_journals", lambda *_: {
        "items": [journal], "company_id": 3, "currency": "NGN", "purpose": "refund", "test_adapter": False})
    return journal


def test_finance_binds_the_chosen_native_account_and_cannot_move_a_confirmed_transfer(stock_order, monkeypatch):
    db, order, client, case, data = prepare(stock_order, monkeypatch)
    journal = available(monkeypatch)
    data["journal_id"] = "7"
    result = upload(client, order, data)
    assert result.status_code == 200, result.text
    assert result.json()["refund_confirmation"]["odoo_journal"] == journal
    assert upload(client, order, data).json()["refund_confirmation"] == result.json()["refund_confirmation"]
    row = db.scalar(select(ResolutionFinancialReceipt))
    assert row.odoo_journal_json == journal
    different = {**journal, "id": 8}
    monkeypatch.setattr(gateway, "financial_journals", lambda *_: {"items": [different], "company_id": 3, "test_adapter": False})
    assert upload(client, order, {**data, "journal_id": "8"}).status_code == 409
    db.refresh(row)
    assert row.odoo_journal_json == journal


def test_native_receipt_requires_an_available_account_for_its_company_currency_and_direction(stock_order, monkeypatch):
    db, order, client, case, data = prepare(stock_order, monkeypatch)
    existing = db.get(ResolutionCase, UUID(case["id"]))
    existing.decision_json = {**existing.decision_json,
                              "native_preview": {**existing.decision_json["native_preview"], "test_adapter": False}}
    db.commit()
    assert upload(client, order, data).status_code == 409
    available(monkeypatch)
    for identity in ["8", "-1", "0"]:
        assert upload(client, order, {**data, "journal_id": identity}).status_code in {409, 422}
    assert db.scalar(select(ResolutionFinancialReceipt)) is None


def test_journal_choices_are_restricted_to_finance_and_existing_order_cases(stock_order, monkeypatch):
    _, order, client, _, _ = prepare(stock_order, monkeypatch)
    journal = available(monkeypatch)
    path = f"/orders/{order.id}/stock-resolutions/financial-journals?purpose=refund"
    assert client.get(path).json()["items"] == [journal]
    _login(client, "cs@buybetter.ng")
    assert client.get(path).status_code == 403


def test_old_receipt_can_gain_an_explicit_account_without_replacing_its_transfer_history(stock_order, monkeypatch):
    db, order, client, _, data = prepare(stock_order, monkeypatch)
    first = upload(client, order, data).json()["refund_confirmation"]
    row = db.scalar(select(ResolutionFinancialReceipt))
    original = (row.confirmed_by, row.created_at, row.paid_at, row.file_sha256, row.file_payload)
    journal = available(monkeypatch)
    path = f"/orders/{order.id}/stock-resolutions/financial-receipts/{first['id']}/journal"
    selected = client.post(path, json={"journal_id": 7, "decision_hash": first["decision_hash"]})
    assert selected.status_code == 200, selected.text
    assert selected.json()["refund_confirmation"]["odoo_journal"] == journal
    assert client.post(path, json={"journal_id": 7, "decision_hash": first["decision_hash"]}).status_code == 200
    db.refresh(row)
    assert (row.confirmed_by, row.created_at, row.paid_at, row.file_sha256, row.file_payload) == original
    assert client.post(path, json={"journal_id": 7, "decision_hash": "b" * 64}).status_code == 409
    _login(client, "cs@buybetter.ng")
    assert client.post(path, json={"journal_id": 7, "decision_hash": first["decision_hash"]}).status_code == 403
