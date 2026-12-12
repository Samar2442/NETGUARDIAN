import json
import logging
import signal
import time
from app.core.config import settings
from app.database.session import SessionLocal
from app.models import BackgroundTaskRecord
from app.services.task_queue import DistributedTaskQueue

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("netguardian.worker")

_running = True


def _handle_signal(signum, frame):
    global _running
    logger.info(f"Worker received signal {signum}; shutting down gracefully...")
    _running = False


signal.signal(signal.SIGINT, _handle_signal)
signal.signal(signal.SIGTERM, _handle_signal)


def run_worker_loop(poll_seconds: float = 2.0) -> None:
    logger.info("NetGuardian background worker started.")
    while _running:
        db = SessionLocal()
        try:
            task_id = None
            r = DistributedTaskQueue._get_redis()
            if r is not None:
                try:
                    item = r.brpop(DistributedTaskQueue.QUEUE_KEY, timeout=int(poll_seconds))
                    if item:
                        task_id = json.loads(item[1]).get("task_id")
                except Exception as exc:
                    logger.warning(f"Redis worker poll fallback to DB: {exc}")

            if not task_id:
                queued = (
                    db.query(BackgroundTaskRecord)
                    .filter(BackgroundTaskRecord.status == "QUEUED")
                    .order_by(BackgroundTaskRecord.created_at.asc())
                    .first()
                )
                if queued:
                    task_id = queued.id

            if task_id:
                DistributedTaskQueue.process_task(db, task_id)
            else:
                time.sleep(poll_seconds)
        except Exception as exc:
            logger.error(f"Worker iteration error: {exc}")
            time.sleep(poll_seconds)
        finally:
            db.close()
    logger.info("NetGuardian background worker stopped.")


if __name__ == "__main__":
    run_worker_loop()
