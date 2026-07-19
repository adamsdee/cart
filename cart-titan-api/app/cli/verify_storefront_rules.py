from __future__ import annotations

import argparse
import json
from datetime import datetime

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.services.storefront_rule_verification import build_storefront_rule_verification_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize imported storefront delivery rules and sample quote behavior.")
    parser.add_argument("--store-code", required=True, help="Canonical store_code to verify, for example: uby.")
    parser.add_argument(
        "--requested-at",
        default="2026-07-17T10:00:00+01:00",
        help="ISO datetime used for sample quote resolution.",
    )
    parser.add_argument(
        "--state-code",
        default="LA",
        help="State code used for fallback/sample quote verification.",
    )
    parser.add_argument(
        "--sample-area-code",
        action="append",
        dest="sample_area_codes",
        default=None,
        help="Optional delivery area code to verify. Pass multiple times for multiple areas.",
    )
    args = parser.parse_args()

    try:
        requested_at = datetime.fromisoformat(args.requested_at)
    except ValueError as exc:
        raise SystemExit("--requested-at must be an ISO datetime") from exc

    settings = get_settings()
    engine = build_engine(settings.database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        report = build_storefront_rule_verification_report(
            session,
            store_code=args.store_code,
            requested_at=requested_at,
            sample_area_codes=args.sample_area_codes,
            state_code=args.state_code,
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
