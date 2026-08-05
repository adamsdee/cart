from __future__ import annotations

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.models.auth import Base
from app.services.auth_bootstrap import bootstrap_auth


def main() -> None:
    settings = get_settings()
    engine = build_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        result = bootstrap_auth(session, settings=settings)
        session.commit()
    print(result)
