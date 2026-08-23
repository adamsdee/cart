from __future__ import annotations

import argparse
from dataclasses import asdict

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.services.payment_evidence_backfill import backfill_payment_evidence_from_ymir


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill missing payment evidence snapshots from Ymir source truth.")
    parser.add_argument("--apply", action="store_true", help="Persist the backfill. Defaults to dry-run.")
    parser.add_argument("--limit", type=int, default=200, help="Maximum number of candidate orders to scan.")
    parser.add_argument("--external-order-ref", help="Restrict backfill to one Woo external order id.")
    args = parser.parse_args()

    engine = build_engine(get_settings().database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        result = backfill_payment_evidence_from_ymir(
            session,
            apply=args.apply,
            limit=args.limit,
            external_order_ref=args.external_order_ref,
        )
    print(asdict(result))


if __name__ == "__main__":
    main()
