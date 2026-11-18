from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_any_permission, require_permission
from app.services.staff_access import AccessChange, StaffCreate, access_history, change_access, create_zoho_staff
from app.services.auth_admin import create_auth_user, generate_password_draft, get_auth_user_directory, get_auth_user_role_options
from app.services.provider_directory import (
    approve_provider,
    attach_provider_contract_metadata,
    create_provider_draft,
    ensure_seeded_provider_directory,
    get_provider_form_meta,
    get_provider_directory_detail,
    list_provider_directory,
    remove_provider_contract_metadata,
    reject_provider,
    submit_provider_for_approval,
    upload_provider_contract,
    update_provider_draft,
)
from app.services.delivery_rules_workspace import (
    ensure_seeded_delivery_rules_workspace,
    get_delivery_rule_detail,
    get_delivery_rule_meta,
    list_delivery_rule_directory,
    update_delivery_rule,
)
from app.services.coverage_workspace import get_coverage_meta, list_coverage_directory, update_coverage_row
from app.services.fallback_rules_workspace import (
    create_fallback_rule,
    ensure_seeded_fallback_rules_workspace,
    get_fallback_rule_detail,
    get_fallback_rule_meta,
    list_fallback_rule_directory,
    update_fallback_rule,
)
from app.services.free_delivery_policy import (
    get_free_delivery_policy_meta,
    list_free_delivery_policy_directory,
    upsert_free_delivery_policy,
)
from app.services.reference_geography import ensure_seeded_reference_states, import_reference_geography
from app.services.same_day_policy_workspace import (
    ensure_seeded_same_day_policy_workspace,
    get_same_day_policy_detail,
    get_same_day_policy_meta,
    list_same_day_policy_directory,
    update_same_day_policy,
)
from app.services.settings_workspace import (
    approve_fulfillment_rule,
    approve_integration_setting,
    approve_pricing_rule,
    create_fulfillment_rule_draft,
    create_integration_draft,
    create_pricing_rule_draft,
    create_interstate_option,
    get_interstate_option_meta,
    ensure_seeded_settings_workspace,
    get_fulfillment_rule_detail,
    get_fulfillment_rule_meta,
    get_integration_detail,
    get_integration_meta,
    get_pricing_rule_detail,
    get_pricing_rule_meta,
    list_fulfillment_rule_directory,
    list_integration_directory,
    list_pricing_rule_directory,
    reject_fulfillment_rule,
    reject_integration_setting,
    reject_pricing_rule,
    submit_fulfillment_rule,
    submit_integration_setting,
    submit_pricing_rule,
    update_fulfillment_rule_draft,
    update_integration_draft,
    update_pricing_rule_draft,
)
from app.services.settings_counts import settings_directory_counts
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/settings", tags=["settings"])

require_provider_settings_read = require_any_permission("admin.settings", "provider.settings.approve")
require_provider_settings_approval = require_any_permission("admin.settings", "provider.settings.approve")


def _ensure_seeded(db: Session) -> None:
    created = ensure_seeded_provider_directory(db)
    created += ensure_seeded_settings_workspace(db)
    created += ensure_seeded_delivery_rules_workspace(db)
    created += ensure_seeded_fallback_rules_workspace(db)
    created += ensure_seeded_same_day_policy_workspace(db)
    if created:
        db.commit()


@router.get("/counts")
def settings_counts(
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_any_permission("admin.settings", "provider.settings.approve", "staff.manage")),
) -> dict:
    _ensure_seeded(db)
    return settings_directory_counts(db, auth)


@router.get("/providers")
def settings_list_providers(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_provider_settings_read),
) -> dict:
    _ensure_seeded(db)
    return {"items": list_provider_directory(db)}


@router.get("/providers/meta")
def settings_provider_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_provider_settings_read),
) -> dict:
    _ensure_seeded(db)
    return get_provider_form_meta()


@router.get("/users/meta")
def settings_user_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("staff.manage")),
) -> dict:
    _ensure_seeded(db)
    return get_auth_user_role_options()


@router.get("/users")
def settings_list_users(
    search: str | None = Query(default=None),
    role_code: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("staff.manage")),
) -> dict:
    _ensure_seeded(db)
    return get_auth_user_directory(db, search=search, role_code=role_code, status_filter=status_filter, limit=limit, offset=offset)


@router.post("/users")
def settings_create_user(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("staff.manage")),
) -> dict:
    _ensure_seeded(db)
    return create_auth_user(db, auth=auth, payload=payload)


@router.post("/users/password-draft")
def settings_generate_user_password_draft(
    payload: dict,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("staff.manage")),
) -> dict:
    _ensure_seeded(db)
    return generate_password_draft(payload)


@router.get("/providers/{provider_code}")
def settings_get_provider(
    provider_code: str,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_provider_settings_read),
) -> dict:
    _ensure_seeded(db)
    return get_provider_directory_detail(db, provider_code)


@router.post("/providers")
def settings_create_provider(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return create_provider_draft(db, auth=auth, payload=payload)


@router.patch("/providers/{provider_code}")
def settings_update_provider(
    provider_code: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return update_provider_draft(db, auth=auth, provider_code=provider_code, payload=payload)


@router.post("/providers/{provider_code}/contracts")
def settings_attach_provider_contract(
    provider_code: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return attach_provider_contract_metadata(db, auth=auth, provider_code=provider_code, payload=payload)


@router.post("/providers/{provider_code}/contracts/upload")
async def settings_upload_provider_contract(
    provider_code: str,
    document_file: UploadFile = File(...),
    note: str = Form(default=""),
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    payload = await document_file.read()
    return upload_provider_contract(
        db,
        auth=auth,
        provider_code=provider_code,
        file_name=document_file.filename or "provider-contract",
        content_type=document_file.content_type,
        payload=payload,
        note=note,
    )


@router.delete("/providers/{provider_code}/contracts/{contract_id}")
def settings_remove_provider_contract(
    provider_code: str,
    contract_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return remove_provider_contract_metadata(db, auth=auth, provider_code=provider_code, contract_id=contract_id)


@router.post("/providers/{provider_code}/submit")
def settings_submit_provider(
    provider_code: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return submit_provider_for_approval(db, auth=auth, provider_code=provider_code)


@router.post("/providers/{provider_code}/approve")
def settings_approve_provider(
    provider_code: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_provider_settings_approval),
) -> dict:
    _ensure_seeded(db)
    return approve_provider(db, auth=auth, provider_code=provider_code)


@router.post("/providers/{provider_code}/reject")
def settings_reject_provider(
    provider_code: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_provider_settings_approval),
) -> dict:
    _ensure_seeded(db)
    return reject_provider(db, auth=auth, provider_code=provider_code, reason=str(payload.get("reason", "")).strip() or None)


@router.get("/fulfillment-rules")
def settings_list_fulfillment_rules(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return {"items": list_fulfillment_rule_directory(db)}


@router.get("/fulfillment-rules/meta")
def settings_fulfillment_rule_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_fulfillment_rule_meta(db)


@router.get("/fulfillment-rules/{rule_id}")
def settings_get_fulfillment_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_fulfillment_rule_detail(db, rule_id)


@router.post("/fulfillment-rules")
def settings_create_fulfillment_rule(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return create_fulfillment_rule_draft(db, auth=auth, payload=payload)


@router.patch("/fulfillment-rules/{rule_id}")
def settings_update_fulfillment_rule(
    rule_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return update_fulfillment_rule_draft(db, auth=auth, rule_id=rule_id, payload=payload)


@router.post("/fulfillment-rules/{rule_id}/submit")
def settings_submit_fulfillment_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return submit_fulfillment_rule(db, auth=auth, rule_id=rule_id)


@router.post("/fulfillment-rules/{rule_id}/approve")
def settings_approve_fulfillment_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return approve_fulfillment_rule(db, auth=auth, rule_id=rule_id)


@router.post("/fulfillment-rules/{rule_id}/reject")
def settings_reject_fulfillment_rule(
    rule_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return reject_fulfillment_rule(db, auth=auth, rule_id=rule_id, reason=str(payload.get("reason", "")).strip() or None)


@router.get("/pricing-rules")
def settings_list_pricing_rules(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return {"items": list_pricing_rule_directory(db)}


@router.get("/delivery-rules")
def settings_list_delivery_rules(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return {"items": list_delivery_rule_directory(db)}


@router.get("/free-delivery-policy")
def settings_list_free_delivery_policy(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return list_free_delivery_policy_directory(db)


@router.get("/free-delivery-policy/meta")
def settings_free_delivery_policy_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_free_delivery_policy_meta()


@router.patch("/free-delivery-policy")
def settings_update_free_delivery_policy(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return upsert_free_delivery_policy(db, auth=auth, payload=payload)


@router.get("/delivery-rules/meta")
def settings_delivery_rule_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_delivery_rule_meta()


@router.get("/delivery-rules/{rule_id}")
def settings_get_delivery_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_delivery_rule_detail(db, rule_id)


@router.patch("/delivery-rules/{rule_id}")
def settings_update_delivery_rule(
    rule_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return update_delivery_rule(db, auth=auth, rule_id=rule_id, payload=payload)


@router.get("/fallback-rules")
def settings_list_fallback_rules(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return {"items": list_fallback_rule_directory(db)}


@router.get("/fallback-rules/meta")
def settings_fallback_rule_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_fallback_rule_meta()


@router.post("/fallback-rules")
def settings_create_fallback_rule(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return create_fallback_rule(db, auth=auth, payload=payload)


@router.get("/fallback-rules/{rule_id}")
def settings_get_fallback_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_fallback_rule_detail(db, rule_id)


@router.patch("/fallback-rules/{rule_id}")
def settings_update_fallback_rule(
    rule_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return update_fallback_rule(db, auth=auth, rule_id=rule_id, payload=payload)


@router.get("/same-day-policies")
def settings_list_same_day_policies(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return {"items": list_same_day_policy_directory(db)}


@router.get("/same-day-policies/meta")
def settings_same_day_policy_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_same_day_policy_meta()


@router.get("/same-day-policies/{policy_id}")
def settings_get_same_day_policy(
    policy_id: str,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_same_day_policy_detail(db, policy_id)


@router.patch("/same-day-policies/{policy_id}")
def settings_update_same_day_policy(
    policy_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return update_same_day_policy(db, auth=auth, policy_id=policy_id, payload=payload)


@router.get("/coverage")
def settings_list_coverage(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return list_coverage_directory(db)


@router.get("/coverage/meta")
def settings_coverage_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_coverage_meta(db)


@router.patch("/coverage")
def settings_update_coverage(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return update_coverage_row(db, auth=auth, payload=payload)


@router.post("/coverage/reference-states/bootstrap")
def settings_bootstrap_reference_states(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    created = ensure_seeded_reference_states(db)
    return {"created": created}


@router.post("/coverage/reference-geography/import")
def settings_import_reference_geography(
    payload: dict,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return import_reference_geography(
        db,
        states=payload.get("states"),
        lgas=payload.get("lgas"),
    )


@router.get("/interstate-options/meta")
def settings_interstate_option_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_interstate_option_meta(db)


@router.post("/interstate-options")
def settings_create_interstate_option(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return create_interstate_option(db, auth=auth, payload=payload)


@router.get("/pricing-rules/meta")
def settings_pricing_rule_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_pricing_rule_meta()


@router.get("/pricing-rules/{rule_id}")
def settings_get_pricing_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_pricing_rule_detail(db, rule_id)


@router.post("/pricing-rules")
def settings_create_pricing_rule(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return create_pricing_rule_draft(db, auth=auth, payload=payload)


@router.patch("/pricing-rules/{rule_id}")
def settings_update_pricing_rule(
    rule_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return update_pricing_rule_draft(db, auth=auth, rule_id=rule_id, payload=payload)


@router.post("/pricing-rules/{rule_id}/submit")
def settings_submit_pricing_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return submit_pricing_rule(db, auth=auth, rule_id=rule_id)


@router.post("/pricing-rules/{rule_id}/approve")
def settings_approve_pricing_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return approve_pricing_rule(db, auth=auth, rule_id=rule_id)


@router.post("/pricing-rules/{rule_id}/reject")
def settings_reject_pricing_rule(
    rule_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return reject_pricing_rule(db, auth=auth, rule_id=rule_id, reason=str(payload.get("reason", "")).strip() or None)


@router.get("/integrations")
def settings_list_integrations(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return {"items": list_integration_directory(db)}


@router.get("/integrations/meta")
def settings_integrations_meta(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_integration_meta(db)


@router.get("/integrations/{integration_id}")
def settings_get_integration(
    integration_id: str,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return get_integration_detail(db, integration_id)


@router.post("/integrations")
def settings_create_integration(
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return create_integration_draft(db, auth=auth, payload=payload)


@router.patch("/integrations/{integration_id}")
def settings_update_integration(
    integration_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return update_integration_draft(db, auth=auth, integration_id=integration_id, payload=payload)


@router.post("/integrations/{integration_id}/submit")
def settings_submit_integration(
    integration_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return submit_integration_setting(db, auth=auth, integration_id=integration_id)


@router.post("/integrations/{integration_id}/approve")
def settings_approve_integration(
    integration_id: str,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return approve_integration_setting(db, auth=auth, integration_id=integration_id)


@router.post("/integrations/{integration_id}/reject")
def settings_reject_integration(
    integration_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    _ensure_seeded(db)
    return reject_integration_setting(db, auth=auth, integration_id=integration_id, reason=str(payload.get("reason", "")).strip() or None)



@router.patch('/users/{user_id}/access')
def settings_change_user_access(user_id: int, payload: AccessChange, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('staff.manage'))) -> dict:
    return change_access(db, auth, user_id, payload)


@router.get('/users/{user_id}/access-history')
def settings_user_access_history(user_id: int, db: Session = Depends(get_db), _: AuthContext = Depends(require_permission('staff.manage'))) -> dict:
    return access_history(db, user_id)



@router.post('/users/zoho')
def settings_create_zoho_staff(payload: StaffCreate, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('staff.manage'))) -> dict:
    return create_zoho_staff(db, auth, payload)
