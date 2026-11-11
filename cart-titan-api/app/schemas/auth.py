from __future__ import annotations

from pydantic import BaseModel


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthUserResponse(BaseModel):
    id: int
    email: str
    name: str
    provider_code: str | None = None
    role_codes: list[str]
    permissions: list[str]
    settlement_workspace_retired: bool = False
    settlement_odoo_url: str | None = None
