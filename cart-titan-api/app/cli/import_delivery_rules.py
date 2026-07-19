from __future__ import annotations

import argparse

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.services.delivery_rule_seed import import_delivery_rules_workbook


def main() -> None:
    parser = argparse.ArgumentParser(description="Import normalized delivery rules from an xlsx workbook.")
    parser.add_argument("workbook_path", help="Path to the delivery pricing workbook (.xlsx).")
    parser.add_argument(
        "--store-code",
        default=None,
        help="Override every workbook row into one canonical store_code such as uby.",
    )
    parser.add_argument(
        "--imported-by",
        default="system_seed",
        help="Actor label recorded on retired historical rows.",
    )
    args = parser.parse_args()

    settings = get_settings()
    engine = build_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        summary = import_delivery_rules_workbook(
            session,
            workbook_path=args.workbook_path,
            imported_by=args.imported_by,
            store_code_override=args.store_code,
        )
        session.commit()
    print(summary)


if __name__ == "__main__":
    main()
