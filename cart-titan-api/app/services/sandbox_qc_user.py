"""Create the sandbox QC user once without changing existing accounts."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.auth import AuthRole, AuthUser
from app.repositories.auth import get_user_by_email
from app.services.passwords import hash_password


def ensure_sandbox_qc_user(db: Session, password: str) -> bool:
    if get_user_by_email(db, "test2") is not None:
        return False
    role = db.scalar(select(AuthRole).where(AuthRole.code == "qc_operator"))
    if role is None:
        raise RuntimeError("QC role is missing")
    user = AuthUser(email="test2", first_name="Test", name="Test QC", password_hash=hash_password(password),
                    is_active=True, created_by="sandbox_bootstrap", invite_status="invited")
    user.roles.append(role)
    db.add(user)
    db.flush()
    return True
