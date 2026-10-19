import pytest
from app.main import app
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login
from test_bulk_workflow import _act, _eligibility


@pytest.mark.parametrize("bulk", [False, True])
def test_printer_can_check_another_persons_picking_but_picker_cannot(bulk):
    with _build_session() as db:
        order = _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        assert client.post('/orders/print-batches', json={'order_operation_ids':[str(order.id)]}).status_code == 200
        _login(client, "lead@buybetter.ng")
        assert client.post(f'/orders/{order.id}/mark-picked',json={}).status_code == 200
        assert _eligibility(client,order)['actions']['ready'] == 'QC must be completed by someone who did not pick this order'
        assert client.post(f'/orders/{order.id}/mark-ready',json={}).status_code == 409
        _login(client, "processor@buybetter.ng")
        assert _eligibility(client,order)['actions']['ready'] is None
        response = _act(client,order,'ready') if bulk else client.post(f'/orders/{order.id}/mark-ready',json={})
        assert response.status_code == 200, response.text
        db.refresh(order)
        assert order.current_status == 'ready'
    app.dependency_overrides.clear()


def test_reprint_does_not_make_an_independent_checker_ineligible():
    with _build_session() as db:
        order=_seed_foundation(db)
        client=_client_with_seed(db)
        _login(client,'processor@buybetter.ng')
        assert client.post('/orders/print-batches',json={'order_operation_ids':[str(order.id)]}).status_code==200
        assert client.post(f'/orders/{order.id}/mark-picked',json={}).status_code==200
        _login(client,'lead@buybetter.ng')
        assert client.post('/orders/print-batches',json={'order_operation_ids':[str(order.id)]}).status_code==200
        assert _eligibility(client,order)['actions']['ready'] is None
        assert client.post(f'/orders/{order.id}/mark-ready',json={}).status_code==200
    app.dependency_overrides.clear()


def test_rework_does_not_allow_either_picker_to_check_their_own_work():
    with _build_session() as db:
        order = _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        assert client.post('/orders/print-batches', json={'order_operation_ids':[str(order.id)]}).status_code == 200
        assert client.post(f'/orders/{order.id}/mark-picked', json={}).status_code == 200
        _login(client, "qc@buybetter.ng")
        assert client.post(f'/orders/{order.id}/return-for-rework', json={"qc_reason_code":"missing_item", "qc_note":"Missing item"}).status_code == 200
        _login(client, "lead@buybetter.ng")
        assert client.post(f'/orders/{order.id}/mark-picked', json={}).status_code == 200
        for actor in ("processor@buybetter.ng", "lead@buybetter.ng"):
            _login(client, actor)
            assert _eligibility(client, order)['actions']['ready'] is not None
            assert client.post(f'/orders/{order.id}/mark-ready', json={}).status_code == 409
        _login(client, "qc@buybetter.ng")
        assert client.post(f'/orders/{order.id}/mark-ready', json={}).status_code == 200
    app.dependency_overrides.clear()
