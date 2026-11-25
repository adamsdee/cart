from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.build_meta import DEFAULT_API_CONTRACT_VERSION


class RuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CART_TITAN_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///./sandbox.db"
    auth_jwt_secret: str = "cart-titan-change-me"
    auth_token_ttl_minutes: int = 720
    auth_session_idle_minutes: int = 60
    zoho_enabled: bool = False
    zoho_client_id: str | None = None
    zoho_client_secret: str | None = None
    zoho_server_metadata_url: str | None = None
    zoho_allowed_emails: str = ""
    zoho_redirect_uri: str | None = None
    auth_cookie_name: str = "cart_titan_session"
    auth_csrf_cookie_name: str = "cart_titan_csrf"
    auth_cookie_secure: bool = False
    auth_cookie_samesite: str = "lax"
    auth_cookie_domain: str | None = None
    cors_allowed_origins: str = "http://localhost:3000,http://localhost:5173"
    ymir_ingest_secret: str | None = None
    warehouse_export_token: str | None = None
    ymir_admin_base_url: str | None = None
    ymir_api_token: str | None = None
    settlement_workspace_retired: bool = False
    settlement_odoo_url: str = ""
    ymir_request_timeout_seconds: int = 10
    resolution_test_adapter_allowed: bool = False
    woo_fulfillment_sync_enabled: bool = False
    shopify_fulfillment_sync_enabled: bool = False
    storefront_shared_secret: str | None = None
    interstate_provider_rate_card_enabled: bool = True
    provider_auto_approval_enabled: bool = False
    cache_redis_url: str | None = None
    cache_redis_ttl_seconds: int = 900
    packing_slip_max_batch_size: int = 100
    auth_seed_admin_email: str | None = None
    auth_seed_admin_name: str = "Cart Titan Head Ops"
    auth_seed_admin_password: str | None = None
    bootstrap_users_json: str | None = None
    bootstrap_users_file: str | None = None
    mail_smtp_host: str | None = None
    mail_smtp_port: int = 587
    mail_smtp_username: str | None = None
    mail_smtp_password: str | None = None
    mail_smtp_use_tls: bool = True
    mail_from_email: str | None = None
    mail_from_name: str = "BuyBetter Cart Titan"
    app_base_url: str = "http://localhost:5173"
    order_feedback_public_base_url: str = "http://localhost:5173"
    order_feedback_token_ttl_days: int = 14
    object_storage_endpoint: str | None = Field(default=None, validation_alias="OBJECT_STORAGE_ENDPOINT")
    object_storage_bucket: str | None = Field(default=None, validation_alias="OBJECT_STORAGE_BUCKET")
    object_storage_prefix: str = Field(default="cart-titan", validation_alias="OBJECT_STORAGE_PREFIX")
    object_storage_region: str | None = Field(default=None, validation_alias="OBJECT_STORAGE_REGION")
    object_storage_access_key_id: str | None = Field(default=None, validation_alias="OBJECT_STORAGE_ACCESS_KEY_ID")
    object_storage_secret_access_key: str | None = Field(default=None, validation_alias="OBJECT_STORAGE_SECRET_ACCESS_KEY")
    object_storage_public_base_url: str | None = Field(default=None, validation_alias="OBJECT_STORAGE_PUBLIC_BASE_URL")
    object_storage_use_path_style: bool = Field(default=False, validation_alias="OBJECT_STORAGE_USE_PATH_STYLE")
    delivery_rules_workbook_path: str | None = None
    fez_api_base_url: str | None = None
    fez_user_id: str | None = None
    fez_password: str | None = None
    fez_secret_key: str | None = None
    fez_sender_name: str | None = None
    fez_sender_phone: str | None = None
    fez_sender_state: str = "Lagos"
    fez_sender_address: str | None = None
    fez_default_weight: int = 1
    fez_request_timeout_seconds: int = 30
    fez_auto_submit_enabled: bool = False
    fez_webhook_secret: str | None = None
    build_git_sha: str = "unknown"
    build_timestamp_utc: str = "unknown"
    api_contract_version: str = DEFAULT_API_CONTRACT_VERSION

    @model_validator(mode="after")
    def isolate_external_services(self) -> "RuntimeSettings":
        # This checkout is a standalone sandbox. Do not enable integrations by
        # accidentally importing configuration from another deployment.
        self.zoho_enabled = False
        self.woo_fulfillment_sync_enabled = False
        self.shopify_fulfillment_sync_enabled = False
        self.fez_auto_submit_enabled = False
        for name in ("ymir_admin_base_url", "ymir_api_token", "ymir_ingest_secret",
                     "fez_api_base_url", "fez_user_id", "fez_password", "fez_secret_key",
                     "fez_webhook_secret", "mail_smtp_host", "storefront_shared_secret",
                     "object_storage_endpoint", "object_storage_access_key_id",
                     "object_storage_secret_access_key"):
            setattr(self, name, None)
        return self

    def bootstrap_users_payload(self) -> list[dict]:
        if self.bootstrap_users_json:
            parsed = json.loads(self.bootstrap_users_json)
            if not isinstance(parsed, list):
                raise ValueError("CART_TITAN_BOOTSTRAP_USERS_JSON must decode to a list")
            return parsed
        if self.bootstrap_users_file:
            parsed = json.loads(Path(self.bootstrap_users_file).read_text())
            if not isinstance(parsed, list):
                raise ValueError("CART_TITAN_BOOTSTRAP_USERS_FILE must contain a JSON list")
            return parsed
        payload: list[dict] = []
        if self.auth_seed_admin_email and self.auth_seed_admin_password:
            payload.append(
                {
                    "email": self.auth_seed_admin_email,
                    "name": self.auth_seed_admin_name,
                    "password": self.auth_seed_admin_password,
                    "role_codes": ["head_ops"],
                }
            )
        return payload

    def cors_allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> RuntimeSettings:
    return RuntimeSettings()
