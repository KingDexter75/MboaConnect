"""Petite file d'attente de jobs pour les tâches lentes.

Utilise Redis lorsque ``REDIS_URL`` est défini (mode distribué, partagé entre
plusieurs conteneurs), sinon retombe sur une file en mémoire protégée par un
pool de threads. Les endpoints HTTP ne font donc jamais attendre le client pour
les notifications, recalculs ou envois d'emails.
"""

import json
import logging
import os
import queue as queue_module
import threading
import time
import uuid
from typing import Any, Callable

logger = logging.getLogger("mboa.jobs")

Handler = Callable[[dict[str, Any]], None]


class JobQueue:
    def __init__(self) -> None:
        self.name = os.getenv("JOB_QUEUE_NAME", "mboa:jobs")
        self._local: queue_module.Queue[str] = queue_module.Queue(
            maxsize=int(os.getenv("JOB_QUEUE_MAXSIZE", "1000"))
        )
        self._handlers: dict[str, Handler] = {}
        self._workers: list[threading.Thread] = []
        self._stop = threading.Event()
        self._started = False
        self.processed = 0
        self.failed = 0
        self._lock = threading.Lock()
        self._redis = self._connect_redis()

    def _connect_redis(self):
        url = os.getenv("REDIS_URL")
        if not url:
            return None
        try:
            import redis  # importé seulement si Redis est configuré

            client = redis.Redis.from_url(url, decode_responses=True, socket_timeout=5)
            client.ping()
            logger.info("File de jobs adossée à Redis (%s)", url)
            return client
        except Exception as exc:  # pragma: no cover - dépend de l'infra
            logger.warning("Redis indisponible, file de jobs en mémoire: %s", exc)
            return None

    def register(self, task: str, handler: Handler) -> None:
        self._handlers[task] = handler

    def enqueue(self, task: str, payload: dict[str, Any] | None = None) -> str:
        job = {
            "id": uuid.uuid4().hex,
            "task": task,
            "payload": payload or {},
            "enqueued_at": time.time(),
        }
        raw = json.dumps(job)
        if self._redis is not None:
            try:
                self._redis.rpush(self.name, raw)
                return job["id"]
            except Exception as exc:  # pragma: no cover
                logger.warning("Échec Redis, bascule sur la file locale: %s", exc)
        try:
            self._local.put_nowait(raw)
        except queue_module.Full:
            logger.error("File de jobs pleine, tâche '%s' abandonnée", task)
        return job["id"]

    def start(self, workers: int = 2) -> None:
        if self._started:
            return
        self._started = True
        self._stop.clear()
        for index in range(max(1, workers)):
            thread = threading.Thread(
                target=self._run,
                name=f"mboa-job-worker-{index}",
                daemon=True,
            )
            thread.start()
            self._workers.append(thread)
        logger.info("%s worker(s) de jobs démarré(s)", len(self._workers))

    def stop(self) -> None:
        self._stop.set()
        for thread in self._workers:
            thread.join(timeout=2)
        self._workers.clear()
        self._started = False

    def _next_job(self) -> str | None:
        if self._redis is not None:
            try:
                item = self._redis.blpop(self.name, timeout=1)
                if item:
                    return item[1]
                return None
            except Exception as exc:  # pragma: no cover
                logger.warning("Erreur de lecture Redis: %s", exc)
                time.sleep(1)
                return None
        try:
            return self._local.get(timeout=1)
        except queue_module.Empty:
            return None

    def _run(self) -> None:
        while not self._stop.is_set():
            raw = self._next_job()
            if raw is None:
                continue
            try:
                job = json.loads(raw)
                handler = self._handlers.get(job.get("task", ""))
                if handler is None:
                    raise KeyError(f"Aucun handler pour la tâche '{job.get('task')}'")
                handler(job.get("payload") or {})
                with self._lock:
                    self.processed += 1
            except Exception:  # pragma: no cover - worker resilience
                with self._lock:
                    self.failed += 1
                logger.exception("Échec d'exécution d'un job")

    def stats(self) -> dict[str, Any]:
        backend = "redis" if self._redis is not None else "memory"
        pending = None
        if self._redis is not None:
            try:
                pending = int(self._redis.llen(self.name))
            except Exception:  # pragma: no cover
                pending = None
        else:
            pending = self._local.qsize()
        return {
            "backend": backend,
            "queue": self.name,
            "workers": len(self._workers),
            "pending": pending,
            "processed": self.processed,
            "failed": self.failed,
            "registered_tasks": sorted(self._handlers),
        }


job_queue = JobQueue()
