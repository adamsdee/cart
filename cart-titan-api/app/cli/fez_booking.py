"""Execute committed FEZ booking intents; uncertain attempts require review."""
import logging
import os
from pathlib import Path
import time

from app.db.session import SessionLocal
from app.services.fez_locker import deliver_pending_fez_bookings


def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        processed = 0
        try:
            if os.environ.get("CART_TITAN_FEZ_BOOKING_WORKER_ENABLED", "false").lower() == "true":
                with SessionLocal() as db:
                    processed = deliver_pending_fez_bookings(db, limit=1)
            Path("/tmp/fez-booking-heartbeat").touch()
        except Exception:
            logging.exception("FEZ booking pass failed; interrupted submissions require review")
        time.sleep(0 if processed else 5)


if __name__ == "__main__":
    main()
