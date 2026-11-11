"""Single cutover boundary; unrelated Cart Finance functions retain their access."""
from fastapi import HTTPException
from app.config import get_settings


def settlement_workspace_metadata():
    settings = get_settings()
    if not settings.settlement_workspace_retired:
        return {}
    return {"settlement_workspace_retired": True, "settlement_odoo_url": settings.settlement_odoo_url}


def require_settlement_workspace():
    metadata = settlement_workspace_metadata()
    if metadata:
        raise HTTPException(410, {"code": "settlements_managed_in_odoo", "odoo_url": metadata["settlement_odoo_url"]})
