"""Ingestion worker: `python -m app.worker`. Safe to run several at once."""

import logging
import signal
import threading
from types import FrameType

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_sessionmaker
from app.modules.ingestion.service import process_next
from app.storage.backends import build_storage

logger = logging.getLogger("campusaid.worker")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    storage = build_storage(settings)
    sessions = get_sessionmaker()
    stop = threading.Event()

    def _stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()  # finish the current document, then exit

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    logger.info("Ingestion worker started")
    while not stop.is_set():
        try:
            worked = process_next(sessions, settings=settings, storage=storage)
        except Exception:
            # Typically the database is briefly unreachable; the job's lease covers the rest.
            logger.exception("Worker loop error")
            worked = False
        if not worked:
            stop.wait(settings.worker_poll_seconds)
    logger.info("Ingestion worker stopped")


if __name__ == "__main__":
    main()
