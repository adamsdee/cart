from __future__ import annotations

import argparse
import json

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.services.delivery_quote_parity import (
    build_operational_truth_fixtures,
    build_workbook_active_price_fixtures,
    run_quote_parity_check,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run delivery quote parity checks against normalized rules.")
    parser.add_argument(
        "--workbook-path",
        default=None,
        help="Path to the workbook used as explicit area pricing truth. Defaults to CART_TITAN_DELIVERY_RULES_WORKBOOK_PATH.",
    )
    args = parser.parse_args()

    settings = get_settings()
    workbook_path = args.workbook_path or settings.delivery_rules_workbook_path
    if not workbook_path:
        raise SystemExit("A workbook path is required via --workbook-path or CART_TITAN_DELIVERY_RULES_WORKBOOK_PATH.")

    engine = build_engine(settings.database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        fixtures = build_workbook_active_price_fixtures(workbook_path)
        fixtures.extend(build_operational_truth_fixtures())
        report = run_quote_parity_check(session, fixtures=fixtures)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
