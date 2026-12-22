"""Run the persistent analysis and SLA worker alongside FastAPI."""

import logging
import time

from sqlalchemy.orm import Session

from app.database import get_engine
from app.jobs import escalate_overdue, process_analysis

logger = logging.getLogger("smartcity.worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logger.info("Background worker started")
    while True:
        try:
            with Session(get_engine()) as session, session.begin():
                escalated = escalate_overdue(session)
            with Session(get_engine()) as session, session.begin():
                processed = process_analysis(session)
            if escalated:
                logger.info("Escalated %d overdue reports", escalated)
            if not processed:
                time.sleep(5)
        except Exception as error:
            logger.error("Worker iteration failed (%s); retrying", type(error).__name__)
            time.sleep(10)


if __name__ == "__main__":
    main()
