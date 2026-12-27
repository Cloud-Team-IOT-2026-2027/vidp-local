"""Contrats d'entrée et de sortie du bloc edge-compress (Projet 1 : VidP-Edge)."""

from __future__ import annotations

import json
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator


class Policy(str, Enum):
    CLOUD_ONLY = "cloud_only"
    EDGE_FIRST = "edge_first"
    HYBRID_ADAPTIVE = "hybrid_adaptive"


class CompressionMode(str, Enum):
    PASSTHROUGH = "passthrough"
    COMPRESS = "compress"
    DROP = "drop"


class JobStatus(str, Enum):
    COMPLETED = "completed"
    PASSTHROUGH = "passthrough"
    DROPPED = "dropped"
    FAILED = "failed"


class Segment(BaseModel):
    """Plage temporelle utile à extraire de la vidéo source."""

    start_sec: float = Field(..., ge=0.0, description="Début du segment en secondes")
    end_sec: float = Field(..., gt=0.0, description="Fin du segment en secondes")

    @model_validator(mode="after")
    def check_order(self) -> "Segment":
        if self.end_sec <= self.start_sec:
            raise ValueError("end_sec doit être strictement supérieur à start_sec")
        return self


class CompressionProfile(BaseModel):
    """Paramètres de compression souhaités (preset nommé + surcharges optionnelles)."""

    mode: CompressionMode = CompressionMode.COMPRESS
    name: Optional[str] = Field(default="standard_720p", description="Preset cible ou 'auto'")
    codec: Optional[str] = None
    preset: Optional[str] = None
    crf: Optional[int] = Field(default=None, ge=0, le=51)
    max_height: Optional[int] = Field(default=None, ge=144, le=2160)
    max_bitrate_kbps: Optional[int] = Field(default=None, gt=0)
    audio_bitrate_kbps: Optional[int] = Field(default=None, gt=0)
    threads: Optional[int] = Field(default=None, ge=1, le=32)


class CompressionJob(BaseModel):
    """Contrat d'ENTRÉE reçu depuis le bloc amont (Ingestion / Détection)."""

    schema_version: str = Field(default="1.0")
    job_id: str = Field(..., min_length=1, description="UUID unique du job")
    event_created_at: datetime = Field(..., description="Timestamp UTC d'origine")
    source_id: Optional[str] = Field(default=None, description="Identifiant caméra/source")
    input_uri: str = Field(..., min_length=1, description="Chemin local ou URI stockage")
    policy: Policy = Policy.EDGE_FIRST
    profile: CompressionProfile = Field(default_factory=CompressionProfile)
    segments: list[Segment] = Field(default_factory=list)
    subtitles_uri: Optional[str] = None
    mux_subtitles: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class CompressionMetrics(BaseModel):
    """Métriques produites par le bloc compression pour Prometheus et le rapport."""

    policy_applied: Policy
    profile_used: str
    codec: Optional[str] = None
    preset: Optional[str] = None
    input_bytes: int = Field(..., ge=0)
    output_bytes: int = Field(..., ge=0)
    bytes_saved: int
    compression_ratio: float = Field(..., ge=0.0)
    video_duration_sec: Optional[float] = Field(default=None, ge=0.0)
    processing_duration_ms: int = Field(..., ge=0)


class JobError(BaseModel):
    code: str
    message: str


class CompressionResult(BaseModel):
    """Contrat de SORTIE envoyé vers le bloc aval (Buffer Edge)."""

    schema_version: str = Field(default="1.0")
    job_id: str
    stage: str = Field(default="compression")
    status: JobStatus
    event_created_at: datetime
    stage_started_at: datetime
    stage_finished_at: datetime
    source_id: Optional[str] = None
    output_uri: Optional[str] = None
    checksum_sha256: Optional[str] = None
    subtitles_uri: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    compression_metrics: Optional[CompressionMetrics] = None
    error: Optional[JobError] = None


def export_json_schemas(contracts_dir: Path) -> None:
    """Exporte les schémas JSON d'entrée et sortie dans le dossier contracts/."""
    contracts_dir.mkdir(parents=True, exist_ok=True)
    schemas = {
        "compression_job.schema.json": CompressionJob.model_json_schema(),
        "compression_result.schema.json": CompressionResult.model_json_schema(),
    }
    for filename, schema in schemas.items():
        (contracts_dir / filename).write_text(
            json.dumps(schema, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    root_contracts = Path(__file__).resolve().parents[3] / "contracts"
    export_json_schemas(root_contracts)
    print(f"Schémas exportés dans {root_contracts}")

