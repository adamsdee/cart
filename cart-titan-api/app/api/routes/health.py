from __future__ import annotations

from fastapi import APIRouter

from app.build_meta import SERVICE_NAME, package_version
from app.config import get_settings

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/build-info")
def build_info() -> dict[str, str]:
    settings = get_settings()
    return {
        "service": SERVICE_NAME,
        "package_version": package_version(),
        "git_sha": settings.build_git_sha,
        "build_timestamp_utc": settings.build_timestamp_utc,
        "api_contract_version": settings.api_contract_version,
    }
