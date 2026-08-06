from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.services.reference_geography import import_reference_geography
from app.services.standard_delivery_seed import ensure_standard_delivery_seed


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed standard delivery coverage for selected Nigerian states.")
    parser.add_argument("payload_path", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.payload_path.read_text())
    engine = build_engine(get_settings().database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        geography = import_reference_geography(session, states=payload.get("states"), lgas=payload.get("lgas"))
        delivery = ensure_standard_delivery_seed(session)
    print({"geography": geography, "delivery": delivery})


if __name__ == "__main__":
    main()
