from __future__ import annotations

from types import SimpleNamespace

from app.services import coverage_workspace


def test_coverage_directory_tolerates_legacy_area_without_state(monkeypatch) -> None:
    legacy_area = SimpleNamespace(
        store_code="trr",
        delivery_area_code="legacy_area",
        state_code=None,
        city_label="Legacy Area",
        is_active=True,
    )

    monkeypatch.setattr(coverage_workspace, "list_delivery_areas", lambda db: [legacy_area])
    monkeypatch.setattr(coverage_workspace, "list_delivery_area_coverage_rows", lambda db: [])
    monkeypatch.setattr(coverage_workspace, "list_reference_lgas", lambda db: [])
    monkeypatch.setattr(coverage_workspace, "list_reference_states", lambda db: [])
    monkeypatch.setattr(coverage_workspace, "_coverage_resolution_posture", lambda *args, **kwargs: "ready")

    directory = coverage_workspace.list_coverage_directory(db=object())

    assert directory["items"][0]["state_code"] is None
    assert directory["items"][0]["delivery_area_code"] == "legacy_area"
