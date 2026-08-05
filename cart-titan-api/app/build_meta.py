from __future__ import annotations

from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version

SERVICE_NAME = "cart-titan-api"
DEFAULT_API_CONTRACT_VERSION = "cart-titan-2026-08-04.1"


@lru_cache(maxsize=1)
def package_version() -> str:
    try:
        return version(SERVICE_NAME)
    except PackageNotFoundError:
        return "0.1.0"
