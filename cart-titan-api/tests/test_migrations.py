from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_alembic_upgrade_head_creates_phase1_schema(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "cart_titan.db"
    monkeypatch.setenv("CART_TITAN_DATABASE_URL", f"sqlite:///{db_path}")
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{db_path}")
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    assert "auth_user" in table_names
    assert "order_operation" in table_names
    assert "provider_contract_document" in table_names
    assert "provider_assignment" in table_names
    assert "print_batch" in table_names
    assert "resolution_case" in table_names
    assert "payment_transaction_snapshot" in table_names
    assert "delivery_area" in table_names
    assert "delivery_area_alias" in table_names
    assert "delivery_area_coverage" in table_names
    assert "delivery_route_eligibility" in table_names
    assert "delivery_fallback_rule" in table_names
    assert "same_day_eligibility_policy" in table_names
    assert "delivery_price_rule" in table_names
    assert "delivery_quote_audit" in table_names
    assert "reference_state" in table_names
    assert "reference_lga" in table_names
    assert "productivity_kpi" in table_names
    assert "order_feedback_request" in table_names
    assert "order_feedback_response" in table_names
    assert "order_feedback_media" in table_names

    provider_columns = {column["name"] for column in inspector.get_columns("provider")}
    order_operation_columns = {column["name"] for column in inspector.get_columns("order_operation")}
    fallback_columns = {column["name"] for column in inspector.get_columns("delivery_fallback_rule")}
    assert "service_codes" in provider_columns
    assert "coverage_codes" in provider_columns
    assert "fulfillment_method_codes" in provider_columns
    assert "approval_status" in provider_columns
    assert "service_level_code" in order_operation_columns
    assert "coverage_code" in order_operation_columns
    assert "delivery_area_code" in order_operation_columns
    assert "state_code" in order_operation_columns
    assert "same_day_policy_version_used" in order_operation_columns
    assert "geopolitical_zone_code" in fallback_columns

    with engine.connect() as conn:
        okota_prices = conn.execute(
            text(
                """
                SELECT service_level_code, customer_charge_amount
                  FROM delivery_price_rule
                 WHERE store_code = 'trr'
                   AND delivery_area_code = 'okota'
                   AND is_active = 1
                 ORDER BY service_level_code
                """
            )
        ).all()
        aliases = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT alias_text
                      FROM delivery_area_alias
                     WHERE store_code = 'trr'
                       AND delivery_area_code IN ('ikeja', 'okota', 'surulere')
                       AND is_active = 1
                    """
                )
            )
        }

    assert [(row[0], float(row[1])) for row in okota_prices] == [
        ("same_day", 4500.0),
        ("standard", 4000.0),
    ]
    assert {"Ikeja GRA", "Ago Palace", "Ojuelegba"}.issubset(aliases)

    productivity_columns = {column["name"] for column in inspector.get_columns("productivity_kpi")}
    assert "team_code" in productivity_columns
    assert "metric_code" in productivity_columns
    assert "target_value" in productivity_columns


def test_alembic_upgrade_renames_extreme_service_levels_to_extended(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "cart_titan_rename.db"
    monkeypatch.setenv("CART_TITAN_DATABASE_URL", f"sqlite:///{db_path}")
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    command.upgrade(config, "20260717_0006")

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO fulfillment_logic_rule (
                    id, created_at, updated_at, rule_name, store_code, channel_code, scope_type, area_code, area_label,
                    alias_texts, fulfillment_method_code, service_level_codes, available_day_codes, same_day_cutoff_time,
                    use_lagos_fallback, pickup_location_code, pickup_location_label, provider_code, review_required,
                    approval_status, submitted_for_approval_at, submitted_for_approval_by, approved_at, approved_by,
                    rejected_at, rejected_by, rejection_reason, last_updated_by, is_active, notes
                ) VALUES (
                    '00000000-0000-0000-0000-000000000101', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'Legacy fallback', 'trr', 'woocommerce', 'lagos_fallback', 'lagos_fallback', 'Lagos fallback',
                    '[]', 'delivery', '[\"same_day\",\"extreme\"]', '[\"mon\"]', NULL, 1, NULL, NULL, NULL, 0,
                    'approved', NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'system', 1, NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_pricing_rule (
                    id, created_at, updated_at, rule_name, store_code, channel_code, scope_type, area_code, area_label,
                    fulfillment_method_code, service_level_code, customer_charge_amount, currency_code, priority,
                    effective_from, effective_to, free_delivery_threshold_amount, approval_status,
                    submitted_for_approval_at, submitted_for_approval_by, approved_at, approved_by,
                    rejected_at, rejected_by, rejection_reason, last_updated_by, is_active, notes
                ) VALUES (
                    '00000000-0000-0000-0000-000000000102', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'Legacy extended price', 'trr', 'woocommerce', 'delivery_area', 'agungi', 'Agungi',
                    'delivery', 'extreme', 4500.00, 'NGN', 30, NULL, NULL, NULL, 'approved',
                    NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'system', 1, NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_route_eligibility (
                    id, created_at, updated_at, store_code, channel_code, delivery_area_code, fulfillment_method_code,
                    service_level_code, is_allowed, is_active, retired_at, retired_by, supersedes_rule_id, source_note
                ) VALUES (
                    '00000000-0000-0000-0000-000000000103', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'trr', 'woocommerce', 'agungi', 'delivery', 'extreme', 1, 1, NULL, NULL, NULL, 'legacy'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_fallback_rule (
                    id, created_at, updated_at, store_code, channel_code, state_code, fulfillment_method_code,
                    service_level_code, customer_charge_amount, currency_code, requires_unresolved_area, is_active,
                    retired_at, retired_by, supersedes_rule_id, source_note
                ) VALUES (
                    '00000000-0000-0000-0000-000000000104', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'trr', 'woocommerce', 'LA', 'delivery', 'extreme', 4500.00, 'NGN', 1, 1, NULL, NULL, NULL, 'legacy'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_price_rule (
                    id, created_at, updated_at, store_code, channel_code, delivery_area_code, fulfillment_method_code,
                    service_level_code, customer_charge_amount, currency_code, priority, effective_from, effective_to,
                    is_active, retired_at, retired_by, supersedes_rule_id, source_note
                ) VALUES (
                    '00000000-0000-0000-0000-000000000105', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'trr', 'woocommerce', 'agungi', 'delivery', 'extreme', 4500.00, 'NGN', 30, NULL, NULL, 1, NULL, NULL, NULL, 'legacy'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_quote_audit (
                    id, created_at, updated_at, store_code, channel_code, delivery_area_code, state_code, fulfillment_method_code,
                    service_level_code, requested_at, normalized_status, normalized_customer_charge_amount,
                    normalized_matched_source, normalized_reason_code, legacy_status, legacy_customer_charge_amount,
                    legacy_matched_source, legacy_reason_code, mismatch_detected, mismatch_fields
                ) VALUES (
                    '00000000-0000-0000-0000-000000000106', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'trr', 'woocommerce', 'agungi', 'LA', 'delivery', 'extreme', '2026-07-17T12:00:00+00:00',
                    'priced', 4500.00, 'explicit_area', NULL, 'priced', 4500.00, 'explicit_area', NULL, 0, '[]'
                )
                """
            )
        )

    command.upgrade(config, "head")

    with engine.connect() as conn:
        fulfillment_codes = conn.execute(text("SELECT service_level_codes FROM fulfillment_logic_rule")).scalar_one()
        pricing_code = conn.execute(
            text("SELECT service_level_code FROM delivery_pricing_rule WHERE id = '00000000-0000-0000-0000-000000000102'")
        ).scalar_one()
        eligibility_code = conn.execute(
            text("SELECT service_level_code FROM delivery_route_eligibility WHERE id = '00000000-0000-0000-0000-000000000103'")
        ).scalar_one()
        fallback_code = conn.execute(
            text("SELECT service_level_code FROM delivery_fallback_rule WHERE id = '00000000-0000-0000-0000-000000000104'")
        ).scalar_one()
        price_rule_code = conn.execute(
            text("SELECT service_level_code FROM delivery_price_rule WHERE id = '00000000-0000-0000-0000-000000000105'")
        ).scalar_one()
        audit_code = conn.execute(text("SELECT service_level_code FROM delivery_quote_audit")).scalar_one()

    assert '"extended"' in fulfillment_codes
    assert '"extreme"' not in fulfillment_codes
    assert pricing_code == "extended"
    assert eligibility_code == "extended"
    assert fallback_code == "extended"
    assert price_rule_code == "extended"
    assert audit_code == "extended"


def test_alembic_upgrade_canonicalizes_store_scope_and_clears_rule_table_channel_codes(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "cart_titan_store_scope.db"
    monkeypatch.setenv("CART_TITAN_DATABASE_URL", f"sqlite:///{db_path}")
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    command.upgrade(config, "20260717_0007")

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO fulfillment_logic_rule (
                    id, created_at, updated_at, rule_name, store_code, channel_code, scope_type, area_code, area_label,
                    alias_texts, fulfillment_method_code, service_level_codes, available_day_codes, same_day_cutoff_time,
                    use_lagos_fallback, pickup_location_code, pickup_location_label, provider_code, review_required,
                    approval_status, submitted_for_approval_at, submitted_for_approval_by, approved_at, approved_by,
                    rejected_at, rejected_by, rejection_reason, last_updated_by, is_active, notes
                ) VALUES (
                    '00000000-0000-0000-0000-000000000201', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'Legacy Shopify pickup', 'uby', 'shopify', 'pickup_point', 'shopify_pickup', 'Shopify pickup',
                    '[]', 'store_pickup', '[]', '[\"mon\"]', NULL, 0, 'shopify_pickup', 'Shopify pickup', NULL, 0,
                    'approved', NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'system', 1, NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_pricing_rule (
                    id, created_at, updated_at, rule_name, store_code, channel_code, scope_type, area_code, area_label,
                    fulfillment_method_code, service_level_code, customer_charge_amount, currency_code, priority,
                    effective_from, effective_to, free_delivery_threshold_amount, approval_status,
                    submitted_for_approval_at, submitted_for_approval_by, approved_at, approved_by,
                    rejected_at, rejected_by, rejection_reason, last_updated_by, is_active, notes
                ) VALUES (
                    '00000000-0000-0000-0000-000000000202', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'Legacy Shopify price', 'uby', 'shopify', 'pickup_point', 'shopify_pickup', 'Shopify pickup',
                    'store_pickup', NULL, 500.00, 'NGN', 10, NULL, NULL, NULL, 'approved',
                    NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'system', 1, NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_route_eligibility (
                    id, created_at, updated_at, store_code, channel_code, delivery_area_code, fulfillment_method_code,
                    service_level_code, is_allowed, is_active, retired_at, retired_by, supersedes_rule_id, source_note
                ) VALUES (
                    '00000000-0000-0000-0000-000000000203', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'uby', 'shopify', 'agungi', 'delivery', 'standard', 1, 1, NULL, NULL, NULL, 'legacy'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_fallback_rule (
                    id, created_at, updated_at, store_code, channel_code, state_code, fulfillment_method_code,
                    service_level_code, customer_charge_amount, currency_code, requires_unresolved_area, is_active,
                    retired_at, retired_by, supersedes_rule_id, source_note
                ) VALUES (
                    '00000000-0000-0000-0000-000000000204', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'uby', 'shopify', 'LA', 'delivery', 'standard', 3500.00, 'NGN', 1, 1, NULL, NULL, NULL, 'legacy'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO same_day_eligibility_policy (
                    id, created_at, updated_at, store_code, channel_code, service_level_code, timezone_name, weekday_numbers,
                    cutoff_time_local, effective_from, effective_to, is_active, retired_at, retired_by, supersedes_rule_id, source_note
                ) VALUES (
                    '00000000-0000-0000-0000-000000000205', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'uby', 'shopify', 'same_day', 'Africa/Lagos', '[1,2,3,4,5,6]', '11:00', NULL, NULL, 1, NULL, NULL, NULL, 'legacy'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_price_rule (
                    id, created_at, updated_at, store_code, channel_code, delivery_area_code, fulfillment_method_code,
                    service_level_code, customer_charge_amount, currency_code, priority, effective_from, effective_to,
                    is_active, retired_at, retired_by, supersedes_rule_id, source_note
                ) VALUES (
                    '00000000-0000-0000-0000-000000000206', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'uby', 'shopify', 'agungi', 'delivery', 'standard', 2500.00, 'NGN', 30, NULL, NULL, 1, NULL, NULL, NULL, 'legacy'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_quote_audit (
                    id, created_at, updated_at, store_code, channel_code, delivery_area_code, state_code, fulfillment_method_code,
                    service_level_code, requested_at, normalized_status, normalized_customer_charge_amount,
                    normalized_matched_source, normalized_reason_code, legacy_status, legacy_customer_charge_amount,
                    legacy_matched_source, legacy_reason_code, mismatch_detected, mismatch_fields
                ) VALUES (
                    '00000000-0000-0000-0000-000000000207', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'uby', 'shopify', 'agungi', 'LA', 'delivery', 'standard', '2026-07-17T12:00:00+00:00',
                    'priced', 2500.00, 'explicit_area', NULL, 'priced', 2500.00, 'explicit_area', NULL, 0, '[]'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO delivery_price_rule (
                    id, created_at, updated_at, store_code, channel_code, delivery_area_code, fulfillment_method_code,
                    service_level_code, customer_charge_amount, currency_code, priority, effective_from, effective_to,
                    is_active, retired_at, retired_by, supersedes_rule_id, source_note
                ) VALUES (
                    '00000000-0000-0000-0000-000000000208', '2026-07-17T12:00:00+00:00', '2026-07-17T12:00:00+00:00',
                    'trr', 'woocommerce', 'agungi', 'delivery', 'standard', 3000.00, 'NGN', 20, NULL, NULL, 1, NULL, NULL, NULL, 'legacy'
                )
                """
            )
        )

    command.upgrade(config, "head")

    with engine.connect() as conn:
        fulfillment_row = conn.execute(text("SELECT store_code, channel_code FROM fulfillment_logic_rule WHERE id = '00000000-0000-0000-0000-000000000201'")).one()
        pricing_row = conn.execute(text("SELECT store_code, channel_code FROM delivery_pricing_rule WHERE id = '00000000-0000-0000-0000-000000000202'")).one()
        eligibility_row = conn.execute(text("SELECT store_code, channel_code FROM delivery_route_eligibility WHERE id = '00000000-0000-0000-0000-000000000203'")).one()
        fallback_row = conn.execute(text("SELECT store_code, channel_code FROM delivery_fallback_rule WHERE id = '00000000-0000-0000-0000-000000000204'")).one()
        policy_row = conn.execute(text("SELECT store_code, channel_code FROM same_day_eligibility_policy WHERE id = '00000000-0000-0000-0000-000000000205'")).one()
        price_rule_row = conn.execute(text("SELECT store_code, channel_code FROM delivery_price_rule WHERE id = '00000000-0000-0000-0000-000000000206'")).one()
        audit_row = conn.execute(text("SELECT store_code, channel_code FROM delivery_quote_audit WHERE id = '00000000-0000-0000-0000-000000000207'")).one()
        trr_row = conn.execute(text("SELECT store_code, channel_code FROM delivery_price_rule WHERE id = '00000000-0000-0000-0000-000000000208'")).one()

    assert fulfillment_row == ("buybetter_shopify", None)
    assert pricing_row == ("buybetter_shopify", None)
    assert eligibility_row == ("buybetter_shopify", None)
    assert fallback_row == ("buybetter_shopify", None)
    assert policy_row == ("buybetter_shopify", None)
    assert price_rule_row == ("buybetter_shopify", None)
    assert audit_row == ("buybetter_shopify", "shopify")
    assert trr_row == ("trr", None)


def test_alembic_upgrade_marks_legacy_free_delivery_policy_done_and_creates_october_campaign(
    tmp_path: Path,
    monkeypatch,
) -> None:
    db_path = tmp_path / "cart_titan_free_delivery.db"
    monkeypatch.setenv("CART_TITAN_DATABASE_URL", f"sqlite:///{db_path}")
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    command.upgrade(config, "20260827_0020")

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO free_delivery_policy (
                    id, created_at, updated_at, store_code, channel_code, policy_name, is_enabled,
                    threshold_amount, currency_code, effective_from, effective_to, updated_by, notes
                ) VALUES (
                    '00000000-0000-0000-0000-000000000301',
                    '2026-08-27T12:00:00+00:00',
                    '2026-08-27T12:00:00+00:00',
                    'trr',
                    'woocommerce',
                    'Legacy 120k free delivery',
                    1,
                    120000.00,
                    'NGN',
                    NULL,
                    NULL,
                    'ops',
                    NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO free_delivery_policy (
                    id, created_at, updated_at, store_code, channel_code, policy_name, is_enabled,
                    threshold_amount, currency_code, effective_from, effective_to, updated_by, notes
                ) VALUES (
                    '00000000-0000-0000-0000-000000000302',
                    '2026-08-27T12:00:00+00:00',
                    '2026-08-27T12:00:00+00:00',
                    'uby',
                    'woocommerce',
                    'Disabled UBY 120k free delivery',
                    0,
                    120000.00,
                    'NGN',
                    NULL,
                    NULL,
                    'ops',
                    NULL
                )
                """
            )
        )

    command.upgrade(config, "head")

    inspector = inspect(engine)
    assert "uq_free_delivery_policy_store_channel" not in {
        constraint["name"] for constraint in inspector.get_unique_constraints("free_delivery_policy")
    }
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT policy_name, is_enabled, threshold_amount, effective_from, effective_to
                  FROM free_delivery_policy
                 WHERE store_code = 'trr'
                   AND channel_code = 'woocommerce'
                 ORDER BY threshold_amount
                """
            )
        ).all()
        uby_rows = conn.execute(
            text(
                """
                SELECT policy_name, is_enabled, threshold_amount, effective_from, effective_to
                  FROM free_delivery_policy
                 WHERE store_code = 'uby'
                   AND channel_code = 'woocommerce'
                 ORDER BY threshold_amount
                """
            )
        ).all()

    assert rows == [
        (
            "Lagos free delivery Oct 5-10",
            1,
            100000,
            "2026-10-05 00:00:00.000000",
            "2026-10-10 23:59:59.000000",
        ),
        (
            "Legacy 120k free delivery",
            0,
            120000,
            None,
            "2026-10-05 00:00:00.000000",
        ),
    ]
    assert uby_rows == [
        (
            "Lagos free delivery Oct 5-10",
            1,
            100000,
            "2026-10-05 00:00:00.000000",
            "2026-10-10 23:59:59.000000",
        ),
        (
            "Disabled UBY 120k free delivery",
            0,
            120000,
            "2026-08-31T23:00:00+00:00",
            "2026-10-05 00:00:00.000000",
        ),
    ]


def test_fez_price_restore_preserves_custom_disabled_and_unrelated_rates(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "fez_migration.db"
    monkeypatch.setenv("CART_TITAN_DATABASE_URL", f"sqlite:///{db_path}")
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    command.upgrade(config, "20261005_0029")
    engine = create_engine(f"sqlite:///{db_path}")
    from sqlalchemy.orm import Session
    from app.services.settings_workspace import ensure_seeded_settings_workspace
    with Session(engine) as db:
        ensure_seeded_settings_workspace(db)
        db.commit()
    with engine.begin() as conn:
        conn.execute(text("UPDATE delivery_pricing_rule SET customer_charge_amount=2500 WHERE area_code IN ('abuja_apo_ap_locker','abuja_maitama_ap_locker')"))
        conn.execute(text("UPDATE delivery_pricing_rule SET customer_charge_amount=4200 WHERE store_code='trr' AND area_code='abuja_apo_ap_locker'"))
        conn.execute(text("UPDATE delivery_pricing_rule SET is_active=false WHERE store_code='trr' AND area_code='abuja_maitama_ap_locker'"))
        before = {str(r['id']): dict(r) for r in conn.execute(text("SELECT * FROM delivery_pricing_rule")).mappings()}
    command.upgrade(config, "head")
    with engine.begin() as conn:
        after = {str(r['id']): dict(r) for r in conn.execute(text("SELECT * FROM delivery_pricing_rule")).mappings()}
        changed = []
        for rid, row in before.items():
            if row['store_code'] == 'uby' and row['area_code'] in {'abuja_apo_ap_locker', 'abuja_maitama_ap_locker'}:
                assert after[rid]['customer_charge_amount'] == 3500
                changed.append(rid)
            else:
                assert after[rid] == row
        assert len(changed) == 2
        conn.execute(text("UPDATE delivery_pricing_rule SET customer_charge_amount=3900, last_updated_by='ops@example.com' WHERE id=:id"), {'id': before[changed[0]]['id']})
    command.downgrade(config, "20261005_0029")
    with engine.connect() as conn:
        amounts = {str(r[0]): r[1] for r in conn.execute(text("SELECT id, customer_charge_amount FROM delivery_pricing_rule"))}
        assert amounts[changed[0]] == 3900
        assert amounts[changed[1]] == 2500
