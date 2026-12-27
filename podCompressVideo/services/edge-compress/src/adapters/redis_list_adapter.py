"""Adaptateur Redis Lists : branche le pod à la suite de LangIdent et Subtitle.

Ces pods s'échangent un même dictionnaire JSON ({"id", "video", "lang", ...}) avec
BRPOP / LPUSH. On le convertit en CompressionJob, puis on le renvoie enrichi du
résultat, sans perdre les champs ajoutés par les pods précédents.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Optional

import redis

from ..compressor import VideoCompressor
from ..metrics import ACTIVE_JOBS, record_result
from ..models import CompressionJob, CompressionProfile, JobStatus, Policy

logger = logging.getLogger(__name__)


class RedisListWorker:
    """Consomme `input_queue`, publie sur `output_queue` (ou `error_queue`)."""

    def __init__(
        self,
        compressor: VideoCompressor,
        broker_url: str,
        input_queue: str = "downscale",
        output_queue: str = "done",
        error_queue: str = "errors",
        profile_name: str = "low_bw_480p",
        policy: str = "edge_first",
    ) -> None:
        self.compressor = compressor
        self.broker_url = broker_url
        self.input_queue = input_queue
        self.output_queue = output_queue
        self.error_queue = error_queue
        self.profile = CompressionProfile(name=profile_name)
        self.policy = Policy(policy)
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def handle_job(self, job: dict[str, Any]) -> dict[str, Any]:
        """Compresse la vidéo de la tâche et renvoie la tâche enrichie."""
        request = CompressionJob(
            job_id=str(job["id"]),
            event_created_at=datetime.now(timezone.utc),
            input_uri=job["video"],
            policy=self.policy,
            profile=self.profile,
        )
        ACTIVE_JOBS.inc()
        try:
            result = self.compressor.process(request)
            record_result(result)
        finally:
            ACTIVE_JOBS.dec()

        if result.status == JobStatus.FAILED:
            raise RuntimeError(f"{result.error.code} - {result.error.message}")

        job["compressed_video"] = result.output_uri
        job["checksum_sha256"] = result.checksum_sha256
        job["compression"] = result.compression_metrics.model_dump(mode="json")
        return job

    def _handle_message(self, client: redis.Redis, raw: str) -> None:
        job: dict[str, Any] = {"raw": raw}  # remplacé dès que le JSON est lu
        try:
            job = json.loads(raw)
            queue, message = self.output_queue, json.dumps(self.handle_job(job))
            logger.info("%s : compression terminée (%s)", job["id"], job["compression"])
        except Exception as e:  # une vidéo cassée ne doit pas tuer le pod
            logger.error("Échec de la tâche %s : %s", raw, e)
            if not isinstance(job, dict):  # JSON valide mais pas un objet
                job = {"raw": raw}
            queue, message = self.error_queue, json.dumps({**job, "error": f"downscale: {e}"})
        client.lpush(queue, message)

    def _run_loop(self) -> None:
        client = redis.Redis.from_url(self.broker_url, decode_responses=True)
        logger.info("Prêt, j'écoute la file '%s'", self.input_queue)
        while not self._stop_event.is_set():
            try:
                # timeout court : permet de s'arrêter proprement
                item = client.brpop(self.input_queue, timeout=2)
                if item:
                    self._handle_message(client, item[1])
            except redis.RedisError as e:
                logger.error("Erreur Redis : %s", e)
                time.sleep(2)
        client.close()

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="redis-list-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
