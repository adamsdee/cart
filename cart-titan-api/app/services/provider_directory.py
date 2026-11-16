from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
import re
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.operations import Provider, ProviderContractDocument
from app.config import get_settings
from app.repositories.providers import (
    create_provider,
    create_provider_contract_document,
    delete_provider_contract_document,
    get_provider,
    get_provider_contract_document,
    list_provider_contract_documents,
    list_providers,
)
from app.services.object_storage import store_provider_contract_file
from app.services.token_auth import AuthContext


SEEDED_PROVIDER_SPECS: tuple[dict, ...] = (
    {"provider_code": "abc", "provider_name": "ABC", "provider_mode": "manual_update", "service_codes": ["standard", "extended"], "coverage_codes": ["interstate"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Interstate-only provider."},
    {"provider_code": "believe", "provider_name": "Believe Logistics", "provider_mode": "sheet_update", "service_codes": ["same_day", "standard", "extended"], "coverage_codes": ["lagos_island", "lagos_mainland"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Island-first lane with mainland support."},
    {"provider_code": "catena", "provider_name": "Catena", "provider_mode": "sheet_update", "service_codes": ["same_day", "standard", "extended"], "coverage_codes": ["lagos_mainland"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Mainland same-day and deferred delivery provider."},
    {"provider_code": "dellyman", "provider_name": "Dellyman", "provider_mode": "sheet_update", "service_codes": ["standard", "extended"], "coverage_codes": ["lagos_mainland", "interstate"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Mainland and interstate deferred delivery provider."},
    {"provider_code": "dle_interstate", "provider_name": "DLE Interstate", "provider_mode": "manual_update", "service_codes": ["standard", "extended"], "coverage_codes": ["interstate"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Interstate-only provider."},
    {"provider_code": "dle_logistics", "provider_name": "DLE Logistics", "provider_mode": "sheet_update", "service_codes": ["standard", "extended"], "coverage_codes": ["lagos_mainland"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Mainland deferred delivery provider."},
    {"provider_code": "fez", "provider_name": "Fez Logistics", "provider_mode": "api", "service_codes": ["standard", "extended"], "coverage_codes": ["lagos_mainland", "lagos_island"], "fulfillment_method_codes": ["provider_delivery", "provider_pickup"], "delivery_integration_mode": "api", "pickup_integration_mode": "api", "delivery_integration_configured": False, "pickup_integration_configured": False, "integration_enabled": False, "supports_api": True, "default_cost_policy": "provider_quote", "notes": "API-capable provider for Lagos dispatch and pickup handover."},
    {"provider_code": "fez_interstate", "provider_name": "Fez Interstate", "provider_mode": "manual_update", "service_codes": ["standard", "extended"], "coverage_codes": ["interstate"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Interstate extension of Fez."},
    {"provider_code": "freightliner", "provider_name": "Freightliner Logistics", "provider_mode": "sheet_update", "service_codes": ["standard", "extended"], "coverage_codes": ["lagos_island"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Island deferred delivery provider."},
    {"provider_code": "gig", "provider_name": "GIG", "provider_mode": "manual_update", "service_codes": ["standard", "extended"], "coverage_codes": ["interstate"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Interstate-only provider."},
    {"provider_code": "jopaz", "provider_name": "Jopaz", "provider_mode": "sheet_update", "service_codes": ["standard", "extended"], "coverage_codes": ["lagos_mainland"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Mainland deferred delivery provider."},
    {"provider_code": "kiakia", "provider_name": "KiaKia", "provider_mode": "sheet_update", "service_codes": ["same_day", "standard", "extended"], "coverage_codes": ["lagos_island"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Island same-day and deferred delivery provider."},
    {"provider_code": "mr_joe", "provider_name": "Mr Joe", "provider_mode": "sheet_update", "service_codes": ["same_day", "standard", "extended"], "coverage_codes": ["lagos_mainland"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Mainland same-day and deferred delivery provider."},
    {"provider_code": "sendbox", "provider_name": "Sendbox", "provider_mode": "manual_update", "service_codes": ["standard", "extended"], "coverage_codes": ["international"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "International transfer provider."},
    {"provider_code": "trips", "provider_name": "Trips Logistics", "provider_mode": "sheet_update", "service_codes": ["standard", "extended"], "coverage_codes": ["lagos_mainland", "lagos_island"], "fulfillment_method_codes": ["provider_delivery"], "default_cost_policy": "provider_quote", "requires_manual_update": True, "notes": "Lagos mainland and island deferred delivery provider."},
)

PROVIDER_MODE_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "manual_update", "label": "Manual update"},
    {"value": "sheet_update", "label": "Sheet-assisted"},
    {"value": "provider_form", "label": "Provider form"},
    {"value": "api", "label": "API integration"},
    {"value": "in_house", "label": "In-house"},
)

SERVICE_CODE_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "same_day", "label": "Same day"},
    {"value": "standard", "label": "Standard"},
    {"value": "extended", "label": "Extended"},
)

COVERAGE_CODE_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "lagos_mainland", "label": "Lagos mainland"},
    {"value": "lagos_island", "label": "Lagos island"},
    {"value": "interstate", "label": "Interstate"},
    {"value": "international", "label": "International"},
)

FULFILLMENT_METHOD_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "provider_delivery", "label": "Provider delivery"},
    {"value": "provider_pickup", "label": "Provider pickup"},
)

INTEGRATION_MODE_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "none", "label": "None"},
    {"value": "manual_update", "label": "Manual update"},
    {"value": "sheet_update", "label": "Sheet-assisted"},
    {"value": "provider_form", "label": "Provider form"},
    {"value": "api", "label": "API integration"},
)

DEFAULT_COST_POLICY_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "provider_quote", "label": "Provider quote"},
    {"value": "rate_card", "label": "Rate card"},
    {"value": "customer_checkout", "label": "Customer checkout estimate"},
)

PROVIDER_MODE_VALUES = {item["value"] for item in PROVIDER_MODE_OPTIONS}
SERVICE_CODE_VALUES = {item["value"] for item in SERVICE_CODE_OPTIONS}
COVERAGE_CODE_VALUES = {item["value"] for item in COVERAGE_CODE_OPTIONS}
FULFILLMENT_METHOD_VALUES = {item["value"] for item in FULFILLMENT_METHOD_OPTIONS}
INTEGRATION_MODE_VALUES = {item["value"] for item in INTEGRATION_MODE_OPTIONS}
DEFAULT_COST_POLICY_VALUES = {item["value"] for item in DEFAULT_COST_POLICY_OPTIONS}
LEGACY_PROVIDER_SERVICE_CODE_ALIASES = {"lagos_standard": "standard", "extreme": "extended"}
LEGACY_PROVIDER_COVERAGE_CODE_ALIASES = {"national": "interstate"}


@dataclass(frozen=True)
class ProviderEligibility:
    missing_fields: list[str]
    is_assignable: bool


def ensure_seeded_provider_directory(db: Session) -> int:
    created = 0
    for spec in SEEDED_PROVIDER_SPECS:
        if get_provider(db, spec["provider_code"]) is not None:
            continue
        provider = Provider(
            approval_status="draft",
            approval_required=True,
            is_active=True,
            integration_status_note="Provision backend integration separately where required.",
            **deepcopy(spec),
        )
        _apply_approval_policy(provider)
        create_provider(db, provider)
        created += 1
    return created


def list_provider_directory(db: Session) -> list[dict]:
    return [_serialize_provider_summary(db, provider) for provider in list_providers(db)]


def get_provider_form_meta() -> dict:
    return {
        "approval_required": not get_settings().provider_auto_approval_enabled,
        "provider_mode_options": list(PROVIDER_MODE_OPTIONS),
        "service_code_options": list(SERVICE_CODE_OPTIONS),
        "coverage_code_options": list(COVERAGE_CODE_OPTIONS),
        "fulfillment_method_options": list(FULFILLMENT_METHOD_OPTIONS),
        "integration_mode_options": list(INTEGRATION_MODE_OPTIONS),
        "default_cost_policy_options": list(DEFAULT_COST_POLICY_OPTIONS),
    }


def get_provider_directory_detail(db: Session, provider_code: str) -> dict:
    return _serialize_provider_detail(db, _require_provider(db, provider_code))


def create_provider_draft(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    provider_name = str(payload.get("provider_name", "")).strip()
    provider_mode = _clean_required_mode(payload.get("provider_mode"), allowed_values=PROVIDER_MODE_VALUES, field_name="provider_mode")
    if not provider_name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="provider_name and provider_mode are required")
    requested_code = _clean_optional_text(payload.get("provider_code"))
    provider_code = _generate_provider_code(db, requested_code or provider_name)
    if get_provider(db, provider_code) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="provider already exists")
    provider = create_provider(
        db,
        Provider(
            provider_code=provider_code,
            provider_name=provider_name,
            provider_mode=provider_mode,
            service_codes=_clean_service_codes(payload.get("service_codes")),
            coverage_codes=_clean_coverage_codes(payload.get("coverage_codes")),
            fulfillment_method_codes=_clean_codes(
                payload.get("fulfillment_method_codes"),
                allowed_values=FULFILLMENT_METHOD_VALUES,
                field_name="fulfillment_method_codes",
            ),
            contact_name=_clean_optional_text(payload.get("contact_name")),
            contact_email=_clean_email(payload.get("contact_email")),
            contact_phone=_clean_optional_text(payload.get("contact_phone")),
            office_address=_clean_optional_text(payload.get("office_address")),
            approval_status="draft",
            approval_required=True,
            last_updated_by=auth.email,
            pickup_integration_mode=_clean_mode(
                payload.get("pickup_integration_mode"),
                default="none",
                allowed_values=INTEGRATION_MODE_VALUES,
                field_name="pickup_integration_mode",
            ),
            delivery_integration_mode=_clean_mode(
                payload.get("delivery_integration_mode"),
                default="none",
                allowed_values=INTEGRATION_MODE_VALUES,
                field_name="delivery_integration_mode",
            ),
            pickup_integration_configured=bool(payload.get("pickup_integration_configured", False)),
            delivery_integration_configured=bool(payload.get("delivery_integration_configured", False)),
            integration_enabled=bool(payload.get("integration_enabled", False)),
            integration_status_note=_clean_optional_text(payload.get("integration_status_note")),
            supports_api=bool(payload.get("supports_api", False)),
            requires_manual_update=bool(payload.get("requires_manual_update", False)),
            default_cost_policy=_clean_optional_selection(
                payload.get("default_cost_policy"),
                allowed_values=DEFAULT_COST_POLICY_VALUES,
                field_name="default_cost_policy",
            ),
            notes=_clean_optional_text(payload.get("notes")),
        ),
    )
    _apply_approval_policy(provider)
    db.commit()
    return _serialize_provider_detail(db, provider)


def update_provider_draft(db: Session, *, auth: AuthContext, provider_code: str, payload: dict) -> dict:
    provider = _require_provider(db, provider_code)
    provider.provider_name = str(payload.get("provider_name", provider.provider_name)).strip() or provider.provider_name
    provider.provider_mode = _clean_mode(
        payload.get("provider_mode"),
        default=provider.provider_mode,
        allowed_values=PROVIDER_MODE_VALUES,
        field_name="provider_mode",
    )
    provider.service_codes = _clean_service_codes(payload.get("service_codes"), fallback=provider.service_codes)
    provider.coverage_codes = _clean_coverage_codes(payload.get("coverage_codes"), fallback=provider.coverage_codes)
    provider.fulfillment_method_codes = _clean_codes(
        payload.get("fulfillment_method_codes"),
        fallback=provider.fulfillment_method_codes,
        allowed_values=FULFILLMENT_METHOD_VALUES,
        field_name="fulfillment_method_codes",
    )
    provider.contact_name = _clean_optional_text(payload.get("contact_name"), fallback=provider.contact_name)
    provider.contact_email = _clean_email(payload.get("contact_email"), fallback=provider.contact_email)
    provider.contact_phone = _clean_optional_text(payload.get("contact_phone"), fallback=provider.contact_phone)
    provider.office_address = _clean_optional_text(payload.get("office_address"), fallback=provider.office_address)
    provider.is_active = bool(payload.get("is_active", provider.is_active))
    provider.pickup_integration_mode = _clean_mode(
        payload.get("pickup_integration_mode"),
        default=provider.pickup_integration_mode,
        allowed_values=INTEGRATION_MODE_VALUES,
        field_name="pickup_integration_mode",
    )
    provider.delivery_integration_mode = _clean_mode(
        payload.get("delivery_integration_mode"),
        default=provider.delivery_integration_mode,
        allowed_values=INTEGRATION_MODE_VALUES,
        field_name="delivery_integration_mode",
    )
    provider.pickup_integration_configured = bool(payload.get("pickup_integration_configured", provider.pickup_integration_configured))
    provider.delivery_integration_configured = bool(payload.get("delivery_integration_configured", provider.delivery_integration_configured))
    provider.integration_enabled = bool(payload.get("integration_enabled", provider.integration_enabled))
    provider.integration_status_note = _clean_optional_text(payload.get("integration_status_note"), fallback=provider.integration_status_note)
    provider.supports_api = bool(payload.get("supports_api", provider.supports_api))
    provider.requires_manual_update = bool(payload.get("requires_manual_update", provider.requires_manual_update))
    provider.default_cost_policy = _clean_optional_selection(
        payload.get("default_cost_policy"),
        fallback=provider.default_cost_policy,
        allowed_values=DEFAULT_COST_POLICY_VALUES,
        field_name="default_cost_policy",
    )
    provider.notes = _clean_optional_text(payload.get("notes"), fallback=provider.notes)
    provider.last_updated_by = auth.email
    _apply_approval_policy(provider)
    db.commit()
    return _serialize_provider_detail(db, provider)


def attach_provider_contract_metadata(db: Session, *, auth: AuthContext, provider_code: str, payload: dict) -> dict:
    provider = _require_provider(db, provider_code)
    document_type = str(payload.get("document_type", "provider_contract")).strip() or "provider_contract"
    create_provider_contract_document(
        db,
        ProviderContractDocument(
            provider_code=provider.provider_code,
            document_type=document_type,
            file_name=_clean_optional_text(payload.get("file_name")),
            storage_key=_clean_optional_text(payload.get("storage_key")),
            storage_url=_clean_optional_text(payload.get("storage_url")),
            document_status=str(payload.get("document_status", "draft")).strip() or "draft",
            uploaded_by=auth.email,
            uploaded_at=datetime.now(UTC),
            note=_clean_optional_text(payload.get("note")),
        ),
    )
    provider.last_updated_by = auth.email
    _apply_approval_policy(provider)
    db.commit()
    return _serialize_provider_detail(db, provider)


def upload_provider_contract(
    db: Session,
    *,
    auth: AuthContext,
    provider_code: str,
    file_name: str,
    content_type: str | None,
    payload: bytes,
    note: str | None,
) -> dict:
    provider = _require_provider(db, provider_code)
    stored_object = store_provider_contract_file(
        provider_code=provider.provider_code,
        file_name=file_name,
        content_type=content_type,
        payload=payload,
    )
    create_provider_contract_document(
        db,
        ProviderContractDocument(
            provider_code=provider.provider_code,
            document_type="provider_contract",
            file_name=file_name,
            storage_key=stored_object.storage_key,
            storage_url=stored_object.storage_url,
            document_status="uploaded",
            uploaded_by=auth.email,
            uploaded_at=datetime.now(UTC),
            note=_clean_optional_text(note),
        ),
    )
    provider.last_updated_by = auth.email
    _apply_approval_policy(provider)
    db.commit()
    return _serialize_provider_detail(db, provider)


def remove_provider_contract_metadata(db: Session, *, auth: AuthContext, provider_code: str, contract_id: str) -> dict:
    provider = _require_provider(db, provider_code)
    try:
        contract_uuid = UUID(contract_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="contract document was not found") from exc
    document = get_provider_contract_document(db, contract_uuid)
    if not document or document.provider_code != provider.provider_code:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="contract document was not found")
    delete_provider_contract_document(db, document)
    provider.last_updated_by = auth.email
    _apply_approval_policy(provider)
    db.commit()
    return _serialize_provider_detail(db, provider)


def submit_provider_for_approval(db: Session, *, auth: AuthContext, provider_code: str) -> dict:
    provider = _require_provider(db, provider_code)
    if provider.approval_status == "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="approved providers must be edited before resubmission")
    provider.approval_status = "pending_approval"
    provider.submitted_for_approval_at = datetime.now(UTC)
    provider.submitted_for_approval_by = auth.email
    provider.approved_at = None
    provider.approved_by = None
    provider.rejected_at = None
    provider.rejected_by = None
    provider.rejection_reason = None
    provider.last_updated_by = auth.email
    db.commit()
    return _serialize_provider_detail(db, provider)


def approve_provider(db: Session, *, auth: AuthContext, provider_code: str) -> dict:
    provider = _require_provider(db, provider_code)
    if provider.approval_status != "pending_approval":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="provider is not pending approval")
    if provider.submitted_for_approval_by == auth.email:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="maker-checker requires a different approver")
    provider.approval_status = "approved"
    provider.approved_at = datetime.now(UTC)
    provider.approved_by = auth.email
    provider.rejected_at = None
    provider.rejected_by = None
    provider.rejection_reason = None
    provider.last_updated_by = auth.email
    db.commit()
    return _serialize_provider_detail(db, provider)


def reject_provider(db: Session, *, auth: AuthContext, provider_code: str, reason: str | None) -> dict:
    provider = _require_provider(db, provider_code)
    if provider.approval_status != "pending_approval":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="provider is not pending approval")
    if provider.submitted_for_approval_by == auth.email:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="maker-checker requires a different approver")
    provider.approval_status = "rejected"
    provider.rejected_at = datetime.now(UTC)
    provider.rejected_by = auth.email
    provider.rejection_reason = reason
    provider.last_updated_by = auth.email
    db.commit()
    return _serialize_provider_detail(db, provider)


def compute_provider_eligibility(provider: Provider) -> ProviderEligibility:
    missing_fields: list[str] = []
    if not provider.contact_name:
        missing_fields.append("contact_name")
    if not provider.office_address:
        missing_fields.append("office_address")
    if not provider.contact_email and not provider.contact_phone:
        missing_fields.append("contact_channel")
    if not provider.service_codes:
        missing_fields.append("service_codes")
    if not provider.coverage_codes:
        missing_fields.append("coverage_codes")
    if not provider.fulfillment_method_codes:
        missing_fields.append("fulfillment_method_codes")
    return ProviderEligibility(
        missing_fields=missing_fields,
        is_assignable=provider.is_active and provider.approval_status == "approved" and not missing_fields,
    )


def provider_supports_assignment(
    provider: Provider,
    *,
    required_fulfillment_method_code: str | None,
    required_service_code: str | None = None,
    required_coverage_code: str | None = None,
    matching_only: bool = False,
) -> tuple[bool, str | None]:
    eligibility = compute_provider_eligibility(provider)
    if not provider.is_active:
        return False, "provider is inactive"
    if provider.approval_status != "approved":
        return False, "provider is not approved"
    if eligibility.missing_fields:
        return False, "provider master record is incomplete"
    if required_fulfillment_method_code and required_fulfillment_method_code not in provider.fulfillment_method_codes:
        return False, "provider does not support the required fulfillment method"
    # Delivery lane/service settings narrow the picker only when requested.
    # Pickup integrations retain their existing mandatory capability checks.
    require_match = matching_only or required_fulfillment_method_code != "provider_delivery"
    if require_match and required_service_code and required_service_code not in _canonical_service_codes(provider.service_codes):
        return False, "provider does not support the required service level"
    if require_match and required_coverage_code and required_coverage_code not in _canonical_coverage_codes(provider.coverage_codes):
        return False, "provider does not cover the required lane"
    if required_fulfillment_method_code == "provider_pickup":
        if not provider.pickup_integration_configured or not provider.integration_enabled:
            return False, "provider pickup integration is not configured"
    if required_fulfillment_method_code == "provider_delivery":
        if provider.delivery_integration_mode == "api" and (not provider.delivery_integration_configured or not provider.integration_enabled):
            return False, "provider delivery integration is not configured"
    return True, None


def _serialize_provider_summary(db: Session, provider: Provider) -> dict:
    eligibility = compute_provider_eligibility(provider)
    return {
        "provider_code": provider.provider_code,
        "provider_name": provider.provider_name,
        "provider_mode": provider.provider_mode,
        "service_codes": _canonical_service_codes(provider.service_codes),
        "coverage_codes": _canonical_coverage_codes(provider.coverage_codes),
        "fulfillment_method_codes": provider.fulfillment_method_codes,
        "approval_status": provider.approval_status,
        "is_active": provider.is_active,
        "missing_fields": eligibility.missing_fields,
        "missing_field_count": len(eligibility.missing_fields),
        "is_assignable": eligibility.is_assignable,
        "integration": _integration_payload(provider),
        "contract_document_count": len(list_provider_contract_documents(db, provider.provider_code)),
    }


def _serialize_provider_detail(db: Session, provider: Provider) -> dict:
    payload = _serialize_provider_summary(db, provider)
    payload.update(
        {
            "contact_name": provider.contact_name,
            "contact_email": provider.contact_email,
            "contact_phone": provider.contact_phone,
            "office_address": provider.office_address,
            "approval_required": not get_settings().provider_auto_approval_enabled,
            "submitted_for_approval_at": provider.submitted_for_approval_at,
            "submitted_for_approval_by": provider.submitted_for_approval_by,
            "approved_at": provider.approved_at,
            "approved_by": provider.approved_by,
            "rejected_at": provider.rejected_at,
            "rejected_by": provider.rejected_by,
            "rejection_reason": provider.rejection_reason,
            "last_updated_by": provider.last_updated_by,
            "supports_api": provider.supports_api,
            "requires_manual_update": provider.requires_manual_update,
            "default_cost_policy": provider.default_cost_policy,
            "notes": provider.notes,
            "contracts": [
                {
                    "id": str(document.id),
                    "document_type": document.document_type,
                    "file_name": document.file_name,
                    "storage_key": document.storage_key,
                    "storage_url": document.storage_url,
                    "document_status": document.document_status,
                    "uploaded_by": document.uploaded_by,
                    "uploaded_at": document.uploaded_at,
                    "note": document.note,
                }
                for document in list_provider_contract_documents(db, provider.provider_code)
            ],
        }
    )
    return payload


def _integration_payload(provider: Provider) -> dict:
    return {
        "pickup": {"mode": provider.pickup_integration_mode, "configured": provider.pickup_integration_configured},
        "delivery": {"mode": provider.delivery_integration_mode, "configured": provider.delivery_integration_configured},
        "integration_enabled": provider.integration_enabled,
        "last_checked_at": provider.integration_last_checked_at,
        "status_note": provider.integration_status_note,
    }


def _apply_approval_policy(provider: Provider) -> None:
    automatic = get_settings().provider_auto_approval_enabled
    provider.approval_required = not automatic
    provider.approval_status = "approved" if automatic else "draft"
    provider.submitted_for_approval_at = None
    provider.submitted_for_approval_by = None
    provider.approved_at = datetime.now(UTC) if automatic else None
    provider.approved_by = (provider.last_updated_by or "system:provider_auto_approval") if automatic else None
    provider.rejected_at = None
    provider.rejected_by = None
    provider.rejection_reason = None


def _require_provider(db: Session, provider_code: str) -> Provider:
    provider = get_provider(db, provider_code)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="provider not found")
    return provider


def _generate_provider_code(db: Session, raw_value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", str(raw_value).strip().lower()).strip("_")
    if not base:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="provider_name must contain letters or numbers")
    candidate = base
    suffix = 2
    while get_provider(db, candidate) is not None:
        candidate = f"{base}_{suffix}"
        suffix += 1
    return candidate


def _clean_codes(raw_value, *, fallback: list[str] | None = None, allowed_values: set[str], field_name: str) -> list[str]:
    if raw_value is None:
        return list(fallback or [])
    if not isinstance(raw_value, list):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="coded capability fields must be arrays")
    cleaned = sorted({str(value).strip() for value in raw_value if str(value).strip()})
    invalid = [value for value in cleaned if value not in allowed_values]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field_name} contains unsupported values: {', '.join(invalid)}",
        )
    return cleaned


def _clean_service_codes(raw_value, *, fallback: list[str] | None = None) -> list[str]:
    if raw_value is not None and not isinstance(raw_value, list):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="coded capability fields must be arrays")
    return _clean_codes(
        _canonical_service_codes(raw_value if raw_value is not None else fallback),
        fallback=_canonical_service_codes(fallback),
        allowed_values=SERVICE_CODE_VALUES,
        field_name="service_codes",
    )


def _clean_coverage_codes(raw_value, *, fallback: list[str] | None = None) -> list[str]:
    if raw_value is not None and not isinstance(raw_value, list):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="coded capability fields must be arrays")
    return _clean_codes(
        _canonical_coverage_codes(raw_value if raw_value is not None else fallback),
        fallback=_canonical_coverage_codes(fallback),
        allowed_values=COVERAGE_CODE_VALUES,
        field_name="coverage_codes",
    )


def _canonical_service_codes(values: list[str] | None) -> list[str]:
    if not values:
        return []
    cleaned: list[str] = []
    for value in values:
        normalized = LEGACY_PROVIDER_SERVICE_CODE_ALIASES.get(str(value).strip(), str(value).strip())
        if normalized and normalized not in cleaned:
            cleaned.append(normalized)
    return sorted(cleaned)


def _canonical_coverage_codes(values: list[str] | None) -> list[str]:
    if not values:
        return []
    cleaned: list[str] = []
    for value in values:
        normalized = LEGACY_PROVIDER_COVERAGE_CODE_ALIASES.get(str(value).strip(), str(value).strip())
        if normalized and normalized not in cleaned:
            cleaned.append(normalized)
    return sorted(cleaned)


def _clean_optional_text(raw_value, *, fallback: str | None = None) -> str | None:
    if raw_value is None:
        return fallback
    value = str(raw_value).strip()
    return value or None


def _clean_email(raw_value, *, fallback: str | None = None) -> str | None:
    value = _clean_optional_text(raw_value, fallback=fallback)
    if value and "@" not in value:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="contact_email must be a valid email address")
    return value


def _clean_required_mode(raw_value, *, allowed_values: set[str], field_name: str) -> str:
    value = str(raw_value).strip() if raw_value is not None else ""
    if not value:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} is required")
    if value not in allowed_values:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be one of: {', '.join(sorted(allowed_values))}")
    return value


def _clean_optional_selection(raw_value, *, allowed_values: set[str], field_name: str, fallback: str | None = None) -> str | None:
    if raw_value is None:
        return fallback
    value = str(raw_value).strip()
    if not value:
        return None
    if value not in allowed_values:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be one of: {', '.join(sorted(allowed_values))}")
    return value


def _clean_mode(raw_value, *, default: str, allowed_values: set[str], field_name: str) -> str:
    value = str(raw_value).strip() if raw_value is not None else default
    value = value or default
    if value not in allowed_values:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be one of: {', '.join(sorted(allowed_values))}")
    return value
