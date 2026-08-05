from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.services.reference_geography import ensure_seeded_reference_states, import_reference_geography


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Cart Titan reference geography from a JSON file.")
    parser.add_argument("payload_path", help="Path to JSON with optional 'states' and 'lgas' arrays.")
    parser.add_argument(
        "--bootstrap-states",
        action="store_true",
        help="Seed canonical Nigerian state -> geopolitical-zone rows before importing payload LGAs.",
    )
    args = parser.parse_args()

    payload = json.loads(Path(args.payload_path).read_text())
    settings = get_settings()
    engine = build_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        if args.bootstrap_states:
            ensure_seeded_reference_states(session)
        summary = import_reference_geography(
            session,
            states=payload.get("states"),
            lgas=payload.get("lgas"),
        )
    print(summary)
