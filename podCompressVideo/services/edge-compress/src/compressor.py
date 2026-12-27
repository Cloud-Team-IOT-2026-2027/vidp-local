"""Moteur de compression vidéo FFmpeg (logique métier pure, indépendante du transport)."""

from __future__ import annotations

import hashlib
import time
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import (
    CompressionJob,
    CompressionMetrics,
    CompressionMode,
    CompressionProfile,
    CompressionResult,
    JobError,
    JobStatus,
    Policy,
)


@dataclass(frozen=True)
class PresetConfig:
    name: str
    codec: str
    preset: str
    crf: int
    max_height: int
    max_bitrate_kbps: Optional[int]
    audio_bitrate_kbps: int
    threads: int


# Profils par défaut alignés avec ARCHITECTURE_VIDP_EDGE.md
PRESETS: dict[str, PresetConfig] = {
    "standard_720p": PresetConfig(
        name="standard_720p",
        codec="libx264",
        preset="veryfast",
        crf=26,
        max_height=720,
        max_bitrate_kbps=1500,
        audio_bitrate_kbps=96,
        threads=2,
    ),
    "low_bw_480p": PresetConfig(
        name="low_bw_480p",
        codec="libx264",
        preset="veryfast",
        crf=30,
        max_height=480,
        max_bitrate_kbps=800,
        audio_bitrate_kbps=64,
        threads=2,
    ),
    "eco_low_cpu": PresetConfig(
        name="eco_low_cpu",
        codec="libx264",
        preset="ultrafast",
        crf=28,
        max_height=480,
        max_bitrate_kbps=1000,
        audio_bitrate_kbps=64,
        threads=2,
    ),
}


class VideoCompressor:
    """Exécute un CompressionJob et retourne un CompressionResult."""

    def __init__(self, output_dir: Path, default_threads: int = 2) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.default_threads = default_threads

    # ------------------------------------------------------------------
    # Étape 2.1 : Résolution du profil effectif (preset + surcharges)
    # ------------------------------------------------------------------
    def resolve_preset(self, profile: CompressionProfile, policy: Policy) -> PresetConfig:
        preset_name = profile.name or "standard_720p"
        if preset_name == "auto" and policy == Policy.HYBRID_ADAPTIVE:
            preset_name = "low_bw_480p"
        base_preset = PRESETS.get(preset_name, PRESETS["standard_720p"])

        return PresetConfig(
            name=base_preset.name,
            codec=profile.codec or base_preset.codec,
            preset=profile.preset or base_preset.preset,
            crf=profile.crf if profile.crf is not None else base_preset.crf,
            max_height=profile.max_height if profile.max_height is not None else base_preset.max_height,
            max_bitrate_kbps=(
                profile.max_bitrate_kbps
                if profile.max_bitrate_kbps is not None
                else base_preset.max_bitrate_kbps
            ),
            audio_bitrate_kbps=(
                profile.audio_bitrate_kbps
                if profile.audio_bitrate_kbps is not None
                else base_preset.audio_bitrate_kbps
            ),
            threads=profile.threads if profile.threads is not None else self.default_threads,
        )

    # ------------------------------------------------------------------
    # Étape 2.2 : Construction de la commande FFmpeg
    # ------------------------------------------------------------------
    def build_ffmpeg_cmd(
        self,
        input_path: Path,
        tmp_output_path: Path,
        cfg: PresetConfig,
        job: CompressionJob,
    ) -> list[str]:
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]

        if job.segments:
            seg = job.segments[0]
            cmd.extend(["-ss", str(seg.start_sec), "-to", str(seg.end_sec)])

        cmd.extend(["-i", str(input_path)])
        cmd.extend(["-c:v", cfg.codec, "-preset", cfg.preset, "-crf", str(cfg.crf)])
        cmd.extend(["-vf", f"scale=-2:'min({cfg.max_height},ih)'", "-pix_fmt", "yuv420p"])

        if cfg.max_bitrate_kbps:
            cmd.extend(["-maxrate", f"{cfg.max_bitrate_kbps}k", "-bufsize", f"{cfg.max_bitrate_kbps * 2}k"])

        cmd.extend(["-threads", str(cfg.threads)])
        cmd.extend(["-c:a", "aac", "-b:a", f"{cfg.audio_bitrate_kbps}k"])
        cmd.extend(["-movflags", "+faststart", "-f", "mp4", str(tmp_output_path)])

        return cmd

    # ------------------------------------------------------------------
    # Étape 2.3 : Utilitaire fichier (SHA-256)
    # ------------------------------------------------------------------
    @staticmethod
    def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
        """Calcule l'empreinte SHA-256 d'un fichier par blocs (sans charger tout en RAM)."""
        hasher = hashlib.sha256()
        with file_path.open("rb") as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()

    # ------------------------------------------------------------------
    # Étape 2.4 : Orchestration complète d'un CompressionJob
    # ------------------------------------------------------------------
    def _build_result(
        self,
        job: CompressionJob,
        status: JobStatus,
        started_at: datetime,
        output_uri: Optional[str] = None,
        checksum_sha256: Optional[str] = None,
        metrics: Optional[CompressionMetrics] = None,
        error: Optional[JobError] = None,
    ) -> CompressionResult:
        return CompressionResult(
            schema_version=job.schema_version,
            job_id=job.job_id,
            status=status,
            event_created_at=job.event_created_at,
            stage_started_at=started_at,
            stage_finished_at=datetime.now(timezone.utc),
            source_id=job.source_id,
            output_uri=output_uri,
            checksum_sha256=checksum_sha256,
            subtitles_uri=job.subtitles_uri,
            metadata=job.metadata,
            compression_metrics=metrics,
            error=error,
        )

    def process(self, job: CompressionJob) -> CompressionResult:
        """Point d'entrée principal : exécute le job et retourne un CompressionResult."""
        start_time = time.perf_counter()
        started_at = datetime.now(timezone.utc)

        if job.profile.mode == CompressionMode.DROP:
            return self._build_result(job, JobStatus.DROPPED, started_at)

        input_path = Path(job.input_uri)
        if not input_path.is_file():
            return self._build_result(
                job,
                JobStatus.FAILED,
                started_at,
                error=JobError(
                    code="INPUT_NOT_FOUND",
                    message=f"Input file not found: {job.input_uri}",
                ),
            )

        input_bytes = input_path.stat().st_size

        if job.policy == Policy.CLOUD_ONLY or job.profile.mode == CompressionMode.PASSTHROUGH:
            checksum = self.compute_sha256(input_path)
            elapsed_ms = int((time.perf_counter() - start_time) * 1000)
            metrics = CompressionMetrics(
                policy_applied=job.policy,
                profile_used="passthrough",
                codec=None,
                preset=None,
                input_bytes=input_bytes,
                output_bytes=input_bytes,
                bytes_saved=0,
                compression_ratio=1.0,
                processing_duration_ms=elapsed_ms,
            )
            return self._build_result(
                job,
                JobStatus.PASSTHROUGH,
                started_at,
                output_uri=str(input_path),
                checksum_sha256=checksum,
                metrics=metrics,
            )

        cfg = self.resolve_preset(job.profile, job.policy)
        final_path = self.output_dir / f"{job.job_id}.mp4"
        tmp_path = self.output_dir / f"{job.job_id}.mp4.tmp"

        if not final_path.exists():
            cmd = self.build_ffmpeg_cmd(input_path, tmp_path, cfg, job)
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True)
                tmp_path.replace(final_path)
            except FileNotFoundError:
                tmp_path.unlink(missing_ok=True)
                return self._build_result(
                    job,
                    JobStatus.FAILED,
                    started_at,
                    error=JobError(code="FFMPEG_NOT_FOUND", message="Binaire ffmpeg introuvable"),
                )
            except subprocess.CalledProcessError as exc:
                tmp_path.unlink(missing_ok=True)
                return self._build_result(
                    job,
                    JobStatus.FAILED,
                    started_at,
                    error=JobError(
                        code="FFMPEG_ERROR",
                        message=(exc.stderr or str(exc)).strip()[:500],
                    ),
                )

        output_bytes = final_path.stat().st_size
        bytes_saved = input_bytes - output_bytes
        compression_ratio = round(input_bytes / output_bytes, 2) if output_bytes > 0 else 0.0
        checksum = self.compute_sha256(final_path)
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)

        metrics = CompressionMetrics(
            policy_applied=job.policy,
            profile_used=cfg.name,
            codec=cfg.codec,
            preset=cfg.preset,
            input_bytes=input_bytes,
            output_bytes=output_bytes,
            bytes_saved=bytes_saved,
            compression_ratio=compression_ratio,
            processing_duration_ms=elapsed_ms,
        )
        return self._build_result(
            job,
            JobStatus.COMPLETED,
            started_at,
            output_uri=str(final_path),
            checksum_sha256=checksum,
            metrics=metrics,
        )

