"""Authenticated Ymir boundary. Cart never invents execution or payment success."""
import httpx
from urllib.parse import urlparse
from fastapi import HTTPException
from app.config import get_settings


def request(method: str,path: str,payload: dict | None=None,params: dict | None=None) -> dict:
    settings=get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        raise HTTPException(503,"Product resolution is waiting for the Ymir connection")
    try:
        response=httpx.request(method,f'{settings.ymir_admin_base_url.rstrip("/")}/internal/cart-resolutions/{path}',
            json=payload,params=params,headers={'Authorization':f'Bearer {settings.ymir_api_token}'},
            timeout=settings.ymir_request_timeout_seconds)
        if response.status_code in {409,422}:
            detail=response.json().get('detail')
            if isinstance(detail,str) and len(detail)<=500:
                raise HTTPException(response.status_code,detail)
        response.raise_for_status()
        result=response.json()
        if not isinstance(result,dict): raise ValueError('Invalid response')
        if result.get('test_adapter') is True and (not settings.resolution_test_adapter_allowed or
            urlparse(settings.ymir_admin_base_url).hostname not in {'localhost','127.0.0.1','::1'}):
            raise HTTPException(503,'Local test acknowledgements are disabled in this environment')
        return result
    except (httpx.HTTPError,ValueError) as exc:
        raise HTTPException(503,"Ymir has not confirmed the resolution. The order remains paused; check its result before retrying.") from exc


def source(order) -> dict:
    return {'external_order_ref':order.external_order_ref,'source_system':order.storefront_code,
        'channel_code':order.channel_code,'odoo_sale_order_ref':order.odoo_sale_order_ref,'currency':order.currency_code,
        'cart_order_id':str(order.id)}


def products(query: str, *, order, quantity: int = 1) -> dict:
    return request('GET','products',params={**{key:value for key,value in source(order).items() if value is not None},
        'q':query,'quantity':quantity})


def product(reference: str, *, order, quantity: int = 1) -> dict:
    result=request('GET','products',params={**{key:value for key,value in source(order).items() if value is not None},
        'product_ref':reference,'quantity':quantity})
    rows=result.get('items') or []
    if len(rows)!=1 or str(rows[0].get('product_ref'))!=reference:
        raise HTTPException(409,"The selected replacement is no longer available; search again")
    return rows[0]


def preview(order) -> dict:
    return request('POST','preview',source(order))


def financial_journals(order, purpose: str) -> dict:
    return request('GET', 'financial-journals', params={
        **{key: value for key, value in source(order).items() if value is not None}, 'purpose': purpose})


def execute(payload: dict) -> dict:
    return request('POST','execute',payload)


def receipt(execution_id: str) -> dict:
    return request('GET',f'executions/{execution_id}')


def reserve(payload: dict) -> dict:
    return request('POST','reservations',payload)


def release(payload: dict) -> dict:
    return request('POST','reservations/release',payload)
