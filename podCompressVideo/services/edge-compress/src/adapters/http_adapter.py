"""Adaptateur HTTP (FastAPI) : endpoints métier + /health, /ready, /metrics."""

from __future__ import annotations

import shutil
from contextlib import AbstractAsyncContextManager
from typing import Callable, Optional

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from ..compressor import VideoCompressor
from ..metrics import ACTIVE_JOBS, record_result
from ..models import CompressionJob, CompressionResult


def create_app(
    compressor: VideoCompressor,
    lifespan: Optional[Callable[[FastAPI], AbstractAsyncContextManager[None]]] = None,
) -> FastAPI:
    """Construit l'application FastAPI reliée à une instance de VideoCompressor."""
    app = FastAPI(title="VidP-Edge Compression Service", version="1.0.0", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness probe : retourne {"status": "ok"}."""
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness probe : vérifie FFmpeg et l'accès au dossier de sortie.""" 
        if shutil.which("ffmpeg") is None:
            raise HTTPException(status_code=503, detail="FFmpeg not found")
        if not compressor.output_dir.is_dir():
            raise HTTPException(status_code=503, detail="Output directory not found")
        return {"status": "ready"}
    
    @app.get("/metrics")
    def metrics() -> Response:
        """Expose les métriques Prometheus."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post("/api/v1/compress", response_model=CompressionResult)
    def compress(job: CompressionJob) -> CompressionResult:
        """Point d'entrée HTTP synchrone (exécuté dans le threadpool FastAPI)."""

        ACTIVE_JOBS.inc()
        try:
            result = compressor.process(job)
            record_result(result)
        finally:
            ACTIVE_JOBS.dec()
        return result
    return app

