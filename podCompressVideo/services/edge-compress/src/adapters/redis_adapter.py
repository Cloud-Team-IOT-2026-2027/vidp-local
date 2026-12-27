"""Adaptateur Redis Streams : consomme INPUT_QUEUE et publie sur OUTPUT_QUEUE."""

from __future__ import annotations

import logging
import threading
import time
from typing import Optional

import redis

from ..compressor import VideoCompressor
from ..metrics import ACTIVE_JOBS, record_result
from ..models import CompressionJob

logger = logging.getLogger(__name__)


class RedisStreamWorker:
    """Worker résilient sur Redis Streams (Consumer Group + XACK)."""

    def __init__(
        self,
        compressor: VideoCompressor,
        broker_url: str,
        input_stream: str = "jobs.to_compress",
        output_stream: str = "jobs.ready_to_sync",
        group_name: str = "edge-compress-group",
        consumer_name: str = "worker-1",
    ) -> None:
        self.compressor = compressor
        self.broker_url = broker_url
        self.input_stream = input_stream
        self.output_stream = output_stream
        self.group_name = group_name
        self.consumer_name = consumer_name
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._client: Optional[redis.Redis] = None

    def _ensure_group(self, client: redis.Redis) -> None:
        """Crée le Consumer Group sur `self.input_stream` s'il n'existe pas encore.

        TODO (Étape 4.2) :
        Appeler `client.xgroup_create(self.input_stream, self.group_name, id="0", mkstream=True)`.
        Ignorer `redis.ResponseError` si le message contient "BUSYGROUP" (le groupe existe déjà).
        """
        try:
            client.xgroup_create(self.input_stream, self.group_name, id="0", mkstream=True)
        except redis.ResponseError as e:
            if "BUSYGROUP" in str(e):
                pass  # Le groupe existe déjà, on continue
            else:
                raise  # Autre erreur, on la propage

    def _handle_message(self, client: redis.Redis, message_id: str, fields: dict[str, str]) -> None:
        """Traite un message Redis, publie le résultat sur `output_stream` et fait XACK."""
        try:
            payload = fields.get("payload")
            if not payload:
                client.xack(self.input_stream, self.group_name, message_id)
                logger.error("Message sans payload reçu")
                return

            try:
                job = CompressionJob.model_validate_json(payload)
            except ValueError:
                client.xack(self.input_stream, self.group_name, message_id)
                logger.error("Message invalide reçu")
                return
            ACTIVE_JOBS.inc()
            try:
                result = self.compressor.process(job)
                record_result(result)
            finally:
                ACTIVE_JOBS.dec()
            client.xadd(self.output_stream, {"payload": result.model_dump_json()})
            client.xack(self.input_stream, self.group_name, message_id)
        except redis.ResponseError as e:
            logger.error(f"Erreur lors du traitement du message : {e}")

    def _run_loop(self) -> None:
        """Boucle principale du worker tant que `_stop_event` n'est pas levé."""
        try:
            self._client = redis.Redis.from_url(self.broker_url, decode_responses=True)
            while not self._stop_event.is_set():
                try:
                    self._ensure_group(self._client)
                    response = self._client.xreadgroup(
                        self.group_name,
                        self.consumer_name,
                        {self.input_stream: ">"},
                        count=1,
                        block=2000,
                    )
                    if response:
                        for stream_name, messages in response:
                            for message_id, fields in messages:
                                self._handle_message(self._client, message_id, fields)
                except redis.RedisError as e:
                    logger.error(f"Erreur Redis : {e}")
                    time.sleep(2)
        except Exception as e:
            logger.error(f"Erreur critique du worker : {e}")
            raise
    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="redis-compress-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        if self._client:
            self._client.close()

