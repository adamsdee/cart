from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.models.auth import AuthPermission, AuthRole, AuthUser, Base
from app.services.auth_bootstrap import bootstrap_auth, permission_check
from app.services.passwords import verify_password


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def test_bootstrap_auth_is_idempotent_for_roles_permissions_and_users() -> None:
    settings = RuntimeSettings(
        bootstrap_users_json="""
        [
          {
            "email": "processor@buybetter.ng",
            "name": "Processor One",
            "password": "secret-1",
            "role_codes": ["order_processor"]
          },
          {
            "email": "lead@buybetter.ng",
            "name": "Lead One",
            "password": "secret-2",
            "role_codes": ["logistics_lead"]
          }
        ]
        """
    )
    with _build_session() as session:
        first = bootstrap_auth(session, settings=settings)
        session.commit()
        second = bootstrap_auth(session, settings=settings)
        session.commit()

        assert first["created_permission_keys"]
        assert first["created_role_codes"]
        assert first["created_user_emails"] == ["processor@buybetter.ng", "lead@buybetter.ng"]
        assert second["created_permission_keys"] == []
        assert second["created_role_codes"] == []
        assert second["created_user_emails"] == []

        assert session.query(AuthRole).count() == 11
        assert session.query(AuthUser).count() == 2


def test_bootstrap_auth_adds_missing_role_assignment_without_duplicate_user() -> None:
    first_settings = RuntimeSettings(
        bootstrap_users_json="""
        [
          {
            "email": "shared@buybetter.ng",
            "name": "Shared User",
            "password": "secret-1",
            "role_codes": ["order_processor"]
          }
        ]
        """
    )
    second_settings = RuntimeSettings(
        bootstrap_users_json="""
        [
          {
            "email": "shared@buybetter.ng",
            "name": "Shared User",
            "password": "secret-1",
            "role_codes": ["order_processor", "qc_operator"]
          }
        ]
        """
    )
    with _build_session() as session:
        bootstrap_auth(session, settings=first_settings)
        session.commit()
        second = bootstrap_auth(session, settings=second_settings)
        session.commit()

        user = session.query(AuthUser).filter(AuthUser.email == "shared@buybetter.ng").one()
        assert second["created_user_emails"] == []
        assert second["updated_user_emails"] == ["shared@buybetter.ng"]
        assert session.query(AuthUser).count() == 1
        assert sorted(role.code for role in user.roles) == ["order_processor", "qc_operator"]


def test_permission_check_allows_expected_actions_and_blocks_forbidden_ones() -> None:
    settings = RuntimeSettings(
        bootstrap_users_json="""
        [
          {
            "email": "tracker@buybetter.ng",
            "name": "Tracker One",
            "password": "secret-1",
            "role_codes": ["logistics_tracker"]
          },
              {
                "email": "processor@buybetter.ng",
                "name": "Processor One",
                "password": "secret-2",
                "role_codes": ["order_processor"]
              },
              {
                "email": "lead@buybetter.ng",
                "name": "Lead One",
                "password": "secret-3",
                "role_codes": ["order_processing_lead"]
              }
            ]
            """
        )
    with _build_session() as session:
        bootstrap_auth(session, settings=settings)
        session.commit()

        tracker = session.query(AuthUser).filter(AuthUser.email == "tracker@buybetter.ng").one()
        processor = session.query(AuthUser).filter(AuthUser.email == "processor@buybetter.ng").one()
        lead = session.query(AuthUser).filter(AuthUser.email == "lead@buybetter.ng").one()
        finance_lead = session.query(AuthRole).filter(AuthRole.code == "finance_lead").one()

        assert permission_check(tracker, "provider_status.update") is True
        assert permission_check(tracker, "delivery_cost.record") is True
        assert permission_check(tracker, "provider.settings.approve") is False
        assert permission_check(tracker, "order.reconciliation.retry") is False
        assert permission_check(tracker, "provider.assign") is False
        assert permission_check(processor, "order.pack.mark") is True
        assert permission_check(processor, "order.reconciliation.retry") is False
        assert permission_check(processor, "qc.perform") is True
        assert permission_check(lead, "qc.perform") is True
        assert "zero_value_exception.approve" in sorted(permission.key for permission in finance_lead.permissions)
        logistics_lead = session.query(AuthRole).filter(AuthRole.code == "logistics_lead").one()
        assert "provider.settings.approve" in sorted(permission.key for permission in logistics_lead.permissions)


def test_bootstrap_hashes_password_for_new_user() -> None:
    settings = RuntimeSettings(
        bootstrap_users_json="""
        [
          {
            "email": "headops@buybetter.ng",
            "name": "Head Ops",
            "password": "VerySecretPassword1!",
            "role_codes": ["head_ops"]
          }
        ]
        """
    )
    with _build_session() as session:
        bootstrap_auth(session, settings=settings)
        session.commit()

        user = session.query(AuthUser).filter(AuthUser.email == "headops@buybetter.ng").one()
        assert user.password_hash != "VerySecretPassword1!"
        assert verify_password("VerySecretPassword1!", user.password_hash) is True


def test_bootstrap_auth_restores_missing_permission_and_role_mapping() -> None:
    settings = RuntimeSettings(
        bootstrap_users_json="""
        [
          {
            "email": "headops@buybetter.ng",
            "name": "Head Ops",
            "password": "VerySecretPassword1!",
            "role_codes": ["head_ops"]
          }
        ]
        """
    )
    with _build_session() as session:
        bootstrap_auth(session, settings=settings)
        session.commit()

        diagnostics_permission = session.query(AuthPermission).filter(AuthPermission.key == "view_cart_titan_diagnostics").one()
        head_ops = session.query(AuthRole).filter(AuthRole.code == "head_ops").one()
        head_ops.permissions = [permission for permission in head_ops.permissions if permission.key != "view_cart_titan_diagnostics"]
        session.delete(diagnostics_permission)
        session.commit()

        bootstrap_auth(session, settings=settings)
        session.commit()

        head_ops = session.query(AuthRole).filter(AuthRole.code == "head_ops").one()
        assert "view_cart_titan_diagnostics" in sorted(permission.key for permission in head_ops.permissions)


def test_bootstrap_limits_recovery_to_order_processing_and_admins():
    with _build_session() as session:
        settings = RuntimeSettings(bootstrap_users_json="[]")
        bootstrap_auth(session, settings=settings)
        permission = session.query(AuthPermission).filter_by(key="stock_resolution.recover").one()
        cs = session.query(AuthRole).filter_by(code="customer_service").one()
        cs.permissions.append(permission)  # Simulate the older installed permission map.
        session.commit()
        bootstrap_auth(session, settings=settings)
        session.commit()
        holders = {role.code for role in session.query(AuthRole).all() if permission in role.permissions}
        assert holders == {"order_processor", "order_processing_lead", "head_ops"}
