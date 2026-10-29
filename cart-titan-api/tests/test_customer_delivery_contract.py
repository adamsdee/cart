from types import SimpleNamespace
from uuid import uuid4
from datetime import datetime, UTC
from app.config import RuntimeSettings
from app.services.order_customer_comms import fetch_order_customer_comms
from app.services.token_auth import AuthContext


def test_native_ymir_delivery_metadata_survives_cart_bridge_without_new_retry_permission(monkeypatch):
    order_id=uuid4();notification_id=uuid4();now=datetime.now(UTC).isoformat()
    payload={'source_ref':'woo_order:TEST-123','customer_email':'buyer@example.test','items':[{
        'notification_id':str(notification_id),'event_type':'pickup_ready','event_label':'Pickup ready',
        'status':'sent','created_at':now,'attempt_count':1,'max_attempts':3,'can_retry':False,
        'delivery_status':'delayed','delivery_status_label':'Delivery delayed',
        'delivery_reason':'Mailbox full','delivery_at':now}],
        'summary':{'total_notifications':1,'sent':1,'delivered':0,'delayed':1,'bounced':0,'pending':0,
            'processing':0,'failed':0,'suppressed':0,'retryable':0,'sending_paused':True}}
    class Response:
        def raise_for_status(self):pass
        def json(self):return payload
    monkeypatch.setattr('app.services.order_customer_comms.get_settings',lambda:RuntimeSettings(ymir_admin_base_url='https://ymir.example.test',ymir_api_token='test-token'))
    monkeypatch.setattr('app.services.order_customer_comms.httpx.get',lambda *a,**k:Response())
    operation=SimpleNamespace(id=order_id,external_order_ref='TEST-123',storefront_code='woocommerce',customer_name_snapshot='Ada')
    auth=AuthContext(user_id=1,email='ops@example.test',name='Ops',provider_code=None,role_codes=(),permissions=frozenset())
    result=fetch_order_customer_comms(operation=operation,auth=auth)
    assert result.items[0].delivery_status=='delayed'
    assert result.items[0].delivery_reason=='Mailbox full'
    assert result.items[0].delivery_at is not None
    assert not result.items[0].can_retry
    assert result.summary.delivered==0 and result.summary.sent==1
    assert result.summary.delayed==1 and result.summary.sending_paused
