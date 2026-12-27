"""Mock AVAL : simule le Buffer Edge en consommant CompressionResult depuis Redis."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import redis

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.compressor import VideoCompressor  # noqa: E402
from src.models import CompressionResult  # noqa: E402


def main() -> None:
    """Écoute `jobs.ready_to_sync`, valide le contrat et vérifie le SHA-256 du fichier produit.

    TODO (Étape 6.2) :
    1. Lire BROKER_URL (défaut 'redis://localhost:6379/0'), OUTPUT_QUEUE (défaut 'jobs.ready_to_sync')
       et LOCAL_DATA_DIR (défaut ../../data par rapport à ce script, pour mapper '/data/...' en local).
    2. Boucler avec `client.xread({output_queue: last_id}, block=5000)` (en partant de last_id="$").
    3. Pour chaque message reçu :
       - Valider `result = CompressionResult.model_validate_json(fields["payload"])`.
       - Afficher job_id, status, compression_ratio, bytes_saved, processing_duration_ms.
       - Si `result.output_uri` existe : convertir `/data/...` vers le chemin local dans `LOCAL_DATA_DIR`,
         recalculer `VideoCompressor.compute_sha256(local_path)` et vérifier qu'il == `result.checksum_sha256` !
    """
    raise NotImplementedError("À implémenter : Étape 6.2")


if __name__ == "__main__":
    main()

