from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime
from pprint import pprint

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.services.woo_print_queue_sync import sync_woo_needs_printing_statuses, write_woo_print_queue_sync_csv


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync Cart needs-printing orders against live Woo source status.")
    parser.add_argument("--apply", action="store_true", help="Persist safe corrections. Defaults to dry-run.")
    parser.add_argument("--limit", type=int, default=500, help="Maximum needs-printing orders to scan.")
    parser.add_argument("--offset", type=int, default=0, help="Number of matching needs-printing orders to skip.")
    parser.add_argument("--placed-from", help="Only scan orders placed on/after this ISO datetime.")
    parser.add_argument("--placed-to", help="Only scan orders placed before this ISO datetime.")
    parser.add_argument("--csv", help="Optional CSV audit output path.")
    args = parser.parse_args()

    engine = build_engine(get_settings().database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        result = sync_woo_needs_printing_statuses(
            session,
            apply=args.apply,
            limit=args.limit,
            offset=args.offset,
            placed_from=_parse_datetime(args.placed_from),
            placed_to=_parse_datetime(args.placed_to),
        )
        if args.csv:
            write_woo_print_queue_sync_csv(result, args.csv)

    summary = asdict(result)
    summary["rows"] = len(result.rows)
    pprint(summary)


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


if __name__ == "__main__":
    main()
