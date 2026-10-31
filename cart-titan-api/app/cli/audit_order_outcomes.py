"""Read-only legacy-outcome audit, with an explicit loopback-local apply option."""
import argparse
import json

from sqlalchemy.engine import make_url

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.services.order_financials import review_legacy_outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply-local", action="store_true")
    options = parser.parse_args()
    url = make_url(get_settings().database_url)
    if options.apply_local and (url.host not in {"127.0.0.1", "localhost", "::1"} or url.database != "cart_titan_local"):
        parser.error("Writes are restricted to the dedicated loopback cart_titan_local database")
    with build_session_factory(build_engine(str(url.render_as_string(hide_password=False))))() as db:
        report = review_legacy_outcomes(db, apply=options.apply_local)
        if options.apply_local:
            db.commit()
        else:
            db.rollback()
        print(json.dumps({"mode": "local-apply" if options.apply_local else "read-only", "records": report}, indent=2))


if __name__ == "__main__":
    main()
