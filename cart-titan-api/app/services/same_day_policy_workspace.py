from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.operations import SameDayEligibilityPolicy
from app.repositories.delivery_rules import (
    create_same_day_eligibility_policy,
    list_same_day_eligibility_policies,
    retire_same_day_eligibility_policy_with_successor,
)
from app.services.storefront_config_cache import invalidate_storefront_config_cache
from app.services.storefront_scope import UBY_STORE_CODE
from app.services.token_auth import AuthContext

SERVICE_LEVEL_OPTIONS: tuple[dict[str, str], ...] = ({"value": "same_day", "label": "Same-day"},)
WEEKDAY_OPTIONS: tuple[dict[str, int | str], ...] = (
    {"value": 1, "label": "Monday"},
    {"value": 2, "label": "Tuesday"},
    {"value": 3, "label": "Wednesday"},
    {"value": 4, "label": "Thursday"},
    {"value": 5, "label": "Friday"},
    {"value": 6, "label": "Saturday"},
    {"value": 7, "label": "Sunday"},
)

SEEDED_POLICIES: tuple[dict[str, object], ...] = (
    {
        "store_code": UBY_STORE_CODE,
        "service_level_code": "same_day",
        "timezone_name": "Africa/Lagos",
        "weekday_numbers": [1, 2, 3, 4, 5, 6],
        "cutoff_time_local": "11:00",
        "source_note": "Seeded from legacy same-day cutoff policy.",
    },
)


def ensure_seeded_same_day_policy_workspace(db: Session) -> int:
    if list_same_day_eligibility_policies(db):
        return 0
    for spec in SEEDED_POLICIES:
        create_same_day_eligibility_policy(db, SameDayEligibilityPolicy(is_active=True, **spec))
    db.commit()
    return len(SEEDED_POLICIES)


def get_same_day_policy_meta() -> dict:
    return {
        "service_level_options": list(SERVICE_LEVEL_OPTIONS),
        "weekday_options": list(WEEKDAY_OPTIONS),
    }


def list_same_day_policy_directory(db: Session) -> list[dict]:
    active_policies = list_same_day_eligibility_policies(db)
    all_policies = list_same_day_eligibility_policies(db, include_inactive=True)
    policies_by_id = {policy.id: policy for policy in all_policies}
    history_counts = _history_counts(all_policies)
    items = [
        _serialize_policy(policy, history_count=history_counts.get(_lineage_root_id(policy, policies_by_id), 1))
        for policy in active_policies
    ]
    return sorted(items, key=lambda item: (item["store_code"], item["service_level_code"]))


def get_same_day_policy_detail(db: Session, policy_id: str) -> dict:
    policy = _require_policy(db, policy_id)
    all_policies = list_same_day_eligibility_policies(db, include_inactive=True)
    policies_by_id = {candidate.id: candidate for candidate in all_policies}
    lineage_root_id = _lineage_root_id(policy, policies_by_id)
    history = [candidate for candidate in all_policies if _lineage_root_id(candidate, policies_by_id) == lineage_root_id]
    history.sort(key=lambda candidate: (candidate.created_at, candidate.id.hex), reverse=True)
    return {
        **_serialize_policy(policy, history_count=len(history)),
        "history": [_serialize_history_row(candidate) for candidate in history],
    }


def update_same_day_policy(db: Session, *, auth: AuthContext, policy_id: str, payload: dict) -> dict:
    policy = _require_active_policy(db, policy_id)
    previous_store_code = policy.store_code
    previous_channel_code = policy.channel_code
    updated_cutoff = _clean_time(payload.get("cutoff_time_local"), fallback=policy.cutoff_time_local)
    updated_weekdays = _clean_weekdays(payload.get("weekday_numbers"), fallback=policy.weekday_numbers)
    updated_source_note = _clean_text(payload.get("source_note"), fallback=policy.source_note)
    updated_timezone = _clean_text(payload.get("timezone_name"), fallback=policy.timezone_name) or policy.timezone_name

    if (
        updated_cutoff == policy.cutoff_time_local
        and updated_weekdays == policy.weekday_numbers
        and updated_source_note == policy.source_note
        and updated_timezone == policy.timezone_name
    ):
        return get_same_day_policy_detail(db, policy_id)

    successor = retire_same_day_eligibility_policy_with_successor(
        db,
        original_policy_id=policy.id,
        retired_by=auth.email,
        successor=SameDayEligibilityPolicy(
            store_code=policy.store_code,
            channel_code=policy.channel_code,
            service_level_code=policy.service_level_code,
            timezone_name=updated_timezone,
            weekday_numbers=updated_weekdays,
            cutoff_time_local=updated_cutoff,
            effective_from=policy.effective_from,
            effective_to=policy.effective_to,
            source_note=updated_source_note,
            is_active=True,
        ),
    )
    db.commit()
    invalidate_storefront_config_cache(store_code=previous_store_code, channel_code=previous_channel_code)
    return get_same_day_policy_detail(db, str(successor.id))


def _require_policy(db: Session, policy_id: str) -> SameDayEligibilityPolicy:
    try:
        parsed = UUID(policy_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="same-day policy not found") from exc
    policy = db.get(SameDayEligibilityPolicy, parsed)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="same-day policy not found")
    return policy


def _require_active_policy(db: Session, policy_id: str) -> SameDayEligibilityPolicy:
    policy = _require_policy(db, policy_id)
    if not policy.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="same-day policy is retired")
    return policy


def _history_counts(policies: list[SameDayEligibilityPolicy]) -> dict[UUID, int]:
    policies_by_id = {policy.id: policy for policy in policies}
    counts: dict[UUID, int] = defaultdict(int)
    for policy in policies:
        counts[_lineage_root_id(policy, policies_by_id)] += 1
    return counts


def _lineage_root_id(policy: SameDayEligibilityPolicy, policies_by_id: dict[UUID, SameDayEligibilityPolicy]) -> UUID:
    current = policy
    while current.supersedes_rule_id is not None and current.supersedes_rule_id in policies_by_id:
        current = policies_by_id[current.supersedes_rule_id]
    return current.id


def _serialize_policy(policy: SameDayEligibilityPolicy, *, history_count: int) -> dict:
    return {
        "id": str(policy.id),
        "store_code": policy.store_code,
        "service_level_code": policy.service_level_code,
        "timezone_name": policy.timezone_name,
        "weekday_numbers": policy.weekday_numbers,
        "cutoff_time_local": policy.cutoff_time_local,
        "effective_from": policy.effective_from.isoformat() if policy.effective_from else None,
        "effective_to": policy.effective_to.isoformat() if policy.effective_to else None,
        "source_note": policy.source_note,
        "history_count": history_count,
    }


def _serialize_history_row(policy: SameDayEligibilityPolicy) -> dict:
    return {
        "id": str(policy.id),
        "timezone_name": policy.timezone_name,
        "weekday_numbers": policy.weekday_numbers,
        "cutoff_time_local": policy.cutoff_time_local,
        "is_active": policy.is_active,
        "retired_at": policy.retired_at.isoformat() if policy.retired_at else None,
        "retired_by": policy.retired_by,
        "source_note": policy.source_note,
        "created_at": policy.created_at.isoformat() if policy.created_at else None,
    }


def _clean_time(value, *, fallback: str) -> str:
    if value in (None, ""):
        return fallback
    text = str(value).strip()
    try:
        datetime.strptime(text, "%H:%M")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="cutoff_time_local must use HH:MM",
        ) from exc
    return text


def _clean_weekdays(value, *, fallback: list[int]) -> list[int]:
    if value is None:
        return list(fallback)
    if not isinstance(value, list) or not value:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="weekday_numbers must be a non-empty list of weekday numbers",
        )
    parsed: list[int] = []
    for item in value:
        try:
            day = int(item)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="weekday_numbers must contain integers from 1 to 7",
            ) from exc
        if day < 1 or day > 7:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="weekday_numbers must contain integers from 1 to 7",
            )
        parsed.append(day)
    return parsed


def _clean_text(value, *, fallback: str | None) -> str | None:
    if value is None:
        return fallback
    text = str(value).strip()
    return text or None
