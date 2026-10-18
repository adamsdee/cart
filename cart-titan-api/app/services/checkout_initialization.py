"""Create missing checkout defaults during deployment, before serving quotes."""
from sqlalchemy.orm import Session

from app.services.settings_workspace import ensure_seeded_settings_workspace
from app.services.fallback_rules_workspace import ensure_seeded_fallback_rules_workspace
from app.services.same_day_policy_workspace import ensure_seeded_same_day_policy_workspace


def initialize_checkout_configuration(db: Session) -> int:
    created = ensure_seeded_settings_workspace(db)
    created += ensure_seeded_fallback_rules_workspace(db)
    created += ensure_seeded_same_day_policy_workspace(db)
    db.commit()
    return created
