"""Tests unitaires du bloc edge-compress (exécutables sans FFmpeg via pytest)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from src.compressor import VideoCompressor
from src.models import (
    CompressionJob,
    CompressionMode,
    CompressionProfile,
    JobStatus,
    Policy,
    Segment,
)


def _make_job(input_uri: str, **overrides) -> CompressionJob:
    data = {
        "job_id": "job-test-01",
        "event_created_at": datetime.now(timezone.utc),
        "input_uri": input_uri,
        "policy": Policy.EDGE_FIRST,
        "profile": CompressionProfile(),
    }
    data.update(overrides)
    return CompressionJob(**data)


def test_resolve_preset_overrides_and_auto(tmp_path: Path) -> None:
    """TODO (Étape 6.1) :
    1. Instancier VideoCompressor(output_dir=tmp_path).
    2. Vérifier que crf=0 n'est PAS écrasé par le preset par défaut.
    3. Vérifier que profile.name='auto' + Policy.HYBRID_ADAPTIVE renvoie 'low_bw_480p'.
    """
    raise NotImplementedError("À implémenter : Étape 6.1")


def test_build_ffmpeg_cmd_with_segment(tmp_path: Path) -> None:
    """TODO (Étape 6.1) :
    1. Créer un job avec segments=[Segment(start_sec=2.0, end_sec=8.0)].
    2. Appeler build_ffmpeg_cmd(...) et vérifier que :
       - '-ss', '2.0', '-to', '8.0' sont présents
       - '-pix_fmt', 'yuv420p' est présent
       - '-vf' est bien suivi immédiatement par un argument qui commence par 'scale='
       - '-f', 'mp4' est présent
    """
    raise NotImplementedError("À implémenter : Étape 6.1")


def test_process_drop_and_missing_file(tmp_path: Path) -> None:
    """TODO (Étape 6.1) :
    1. Tester mode=CompressionMode.DROP -> status == JobStatus.DROPPED, output_uri is None.
    2. Tester input_uri inexistant -> status == JobStatus.FAILED, error.code == 'INPUT_NOT_FOUND'.
    """
    raise NotImplementedError("À implémenter : Étape 6.1")


def test_process_passthrough_cloud_only(tmp_path: Path) -> None:
    """TODO (Étape 6.1) :
    1. Créer un faux fichier `raw = tmp_path / 'clip.mp4'` avec `raw.write_bytes(b'123456')`.
    2. Appeler process() avec policy=Policy.CLOUD_ONLY.
    3. Vérifier status == JobStatus.PASSTHROUGH, output_uri == str(raw),
       bytes_saved == 0, compression_ratio == 1.0, len(checksum_sha256) == 64.
    """
    raise NotImplementedError("À implémenter : Étape 6.1")


def test_process_idempotence_skips_ffmpeg(tmp_path: Path) -> None:
    """TODO (Étape 6.1) :
    1. Créer un faux fichier brut `raw` ET pré-créer le fichier de sortie attendu
       `tmp_path / 'out' / 'job-idem.mp4'` avec `write_bytes(b'already-compressed')`.
    2. Appeler process() sur un job avec job_id='job-idem' (même sans FFmpeg !).
    3. Vérifier que status == JobStatus.COMPLETED et que checksum_sha256 correspond au fichier pré-existant.
    """
    raise NotImplementedError("À implémenter : Étape 6.1")

