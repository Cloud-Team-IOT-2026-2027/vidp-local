"""Point d'entrée du microservice edge-compress (configuration par variables d'env)."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI

from .adapters.http_adapter import create_app
from .adapters.redis_adapter import RedisStreamWorker
from .adapters.redis_list_adapter import RedisListWorker
from .compressor import VideoCompressor

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def build_app() -> FastAPI:
    """Assemble la configuration, le moteur et les adaptateurs (HTTP + optionnel Redis)."""
    OUTPUT_DIR = os.getenv("OUTPUT_DIR", "/data/compressed")
    FFMPEG_MAX_THREADS = int(os.getenv("FFMPEG_MAX_THREADS", "2"))
    TRANSPORT_MODE = os.getenv("TRANSPORT_MODE", "http")
    BROKER_URL = os.getenv("BROKER_URL", "redis://localhost:6379/0")
    INPUT_QUEUE = os.getenv("INPUT_QUEUE", "jobs.to_compress")
    OUTPUT_QUEUE = os.getenv("OUTPUT_QUEUE", "jobs.ready_to_sync")

    compressor = VideoCompressor(output_dir=Path(OUTPUT_DIR), default_threads=FFMPEG_MAX_THREADS)

    worker = None
    if TRANSPORT_MODE == "redis":
        worker = RedisStreamWorker(
            broker_url=BROKER_URL,
            input_stream=INPUT_QUEUE,
            output_stream=OUTPUT_QUEUE,
            compressor=compressor,
        )
    elif TRANSPORT_MODE == "redis-list":  # pipeline VidP (à la suite de Subtitle)
        worker = RedisListWorker(
            compressor=compressor,
            broker_url=BROKER_URL,
            input_queue=os.getenv("INPUT_QUEUE", "downscale"),
            output_queue=os.getenv("OUTPUT_QUEUE", "done"),
            profile_name=os.getenv("COMPRESSION_PROFILE", "low_bw_480p"),
            policy=os.getenv("COMPRESSION_POLICY", "edge_first"),
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if worker:
            worker.start()
        yield
        if worker:
            worker.stop()

    return create_app(compressor=compressor, lifespan=lifespan)

app = build_app()

