from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import require_permission
from app.services.operations import can_access_exports_workspace
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/exports", tags=["exports"])


@router.get("/manifest")
def exports_manifest(auth: AuthContext = Depends(require_permission("queue.read"))) -> dict:
    if not can_access_exports_workspace(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    return {
        "workspace": "exports",
        "access_rule": "queue.read",
        "items": [],
        "message": "No exports yet. New downloads will appear here when they are generated.",
    }
