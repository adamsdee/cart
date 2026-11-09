from __future__ import annotations

import argparse
from dataclasses import asdict

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.services.order_mapping_backfill import backfill_order_delivery_mappings


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill missing delivery mapping fields on printable order operations.")
    parser.add_argument("--apply", action="store_true", help="Persist the backfill. Defaults to dry-run.")
    parser.add_argument("--repair-lagos", action="store_true", help="Repair only verified Lagos/interstate mappings on un-dispatched delivery orders instead of filling missing mappings.")
    args = parser.parse_args()

    engine = build_engine(get_settings().database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        result = backfill_order_delivery_mappings(session, apply=args.apply, repair_lagos=args.repair_lagos)
    print(asdict(result))


if __name__ == "__main__":
    main()
