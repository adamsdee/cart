"""Forward committed intents only; customer delivery remains a Ymir concern."""
import logging
from pathlib import Path
import time

from app.db.session import SessionLocal
from app.services.notification_handoff import deliver_pending_notifications
from app.services.woo_fulfillment_sync import deliver_pending_milestones
from app.services.shopify_fulfillment_sync import deliver_pending_milestones as deliver_shopify_milestones


def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        accepted = 0
        try:
            with SessionLocal() as db:
                # Heartbeat between requests, including during a large backlog.
                accepted = deliver_pending_notifications(db, limit=1)
            if accepted:
                logging.info("Ymir accepted %s notification handoffs", accepted)
            with SessionLocal() as db:
                accepted += deliver_pending_milestones(db, limit=1)
            with SessionLocal() as db:
                accepted += deliver_shopify_milestones(db, limit=1)
            Path("/tmp/notification-handoff-heartbeat").touch()
        except Exception:
            logging.exception("Notification handoff pass failed; committed work remains available")
        time.sleep(0 if accepted else 5)


if __name__ == "__main__":
    main()
