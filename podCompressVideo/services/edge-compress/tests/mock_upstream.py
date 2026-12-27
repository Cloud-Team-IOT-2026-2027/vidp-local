"""Mock AMONT : simule le bloc Ingestion/Détection en publiant un CompressionJob dans Redis."""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import redis

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.models import CompressionJob, CompressionProfile, Policy, Segment  # noqa: E402


def main() -> None:
    """Publie un job de test dans la file Redis `jobs.to_compress`.

    TODO (Étape 6.2) :
    1. Lire BROKER_URL (défaut 'redis://localhost:6379/0') et INPUT_QUEUE (défaut 'jobs.to_compress').
    2. Construire un CompressionJob avec :
       - job_id = f"redis-test-{uuid.uuid4().hex[:8]}"
       - event_created_at = datetime.now(timezone.utc)
       - input_uri = "/data/raw/sample.mp4"
       - policy = Policy.HYBRID_ADAPTIVE
       - profile = CompressionProfile(name="auto")
       - segments = [Segment(start_sec=0.5, end_sec=3.5)]
       - metadata = {"animals": ["cat"], "language": "fr"}
    3. Se connecter à Redis (`redis.Redis.from_url(broker_url, decode_responses=True)`).
    4. Publier avec `client.xadd(input_queue, {"payload": job.model_dump_json()})`.
    5. Afficher l'ID du job et l'ID du message Redis.
    """
    raise NotImplementedError("À implémenter : Étape 6.2")


if __name__ == "__main__":
    main()

