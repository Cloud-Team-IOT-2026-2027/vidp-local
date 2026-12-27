from prometheus_client import Counter, Gauge, Histogram
from .models import CompressionResult


COMPRESSION_DURATION = Histogram("vidp_compression_duration_seconds", "Durée de compression", ["policy", "profile"])

  
INPUT_BYTES = Counter("vidp_compression_input_bytes_total", "Octets en entrée", ["policy", "profile"])

  
OUTPUT_BYTES = Counter("vidp_compression_output_bytes_total", "Octets en sortie", ["policy", "profile"])

  
BYTES_SAVED = Counter("vidp_compression_bytes_saved_total", "Octets économisés", ["policy", "profile"])

  
JOBS_TOTAL = Counter("vidp_compression_jobs_total", "Jobs traités", ["status", "policy", "profile"])

  
ACTIVE_JOBS = Gauge("vidp_compression_active_jobs", "Jobs en cours")


def record_result(result: CompressionResult) -> None:
    m = result.compression_metrics
    policy = m.policy_applied.value if m else "unknown"
    profile = m.profile_used if m else "unknown"

    JOBS_TOTAL.labels(status=result.status.value, policy=policy, profile=profile).inc()

    if m is not None:
        COMPRESSION_DURATION.labels(policy=policy, profile=profile).observe(
            m.processing_duration_ms / 1000.0
        )
        INPUT_BYTES.labels(policy=policy, profile=profile).inc(m.input_bytes)
        OUTPUT_BYTES.labels(policy=policy, profile=profile).inc(m.output_bytes)
        BYTES_SAVED.labels(policy=policy, profile=profile).inc(max(0, m.bytes_saved))
