"""
Prometheus metrics for KV-Engine pipeline stages.

Metrics are recorded after each request completes.
Scraped via the /metrics endpoint (prometheus_client ASGI app).
"""

from prometheus_client import Counter, Histogram

# -- Generate pipeline --

GENERATE_STAGE_DURATION = Histogram(
    "kvengine_generate_stage_duration_seconds",
    "Per-stage latency in the generate pipeline",
    ["stage"],
    buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30],
)

GENERATE_TOTAL = Histogram(
    "kvengine_generate_total_seconds",
    "Total generate request duration",
    buckets=[0.5, 1, 2, 5, 10, 30],
)

MEMORY_COUNT = Histogram(
    "kvengine_generate_memories_count",
    "Number of memory nodes searched per generate request",
    buckets=[0, 1, 5, 10, 25, 50, 100, 500],
)

POSITIONS_USED = Histogram(
    "kvengine_generate_positions_used",
    "Total positions allocated per generate request",
    buckets=[0, 10, 50, 100, 500, 1000, 5000, 32000],
)

VLLM_TOKENS = Histogram(
    "kvengine_vllm_tokens",
    "Tokens processed by vLLM per request",
    ["direction"],
    buckets=[10, 25, 50, 100, 200, 500, 1000, 2000],
)

GENERATE_ERRORS = Counter(
    "kvengine_generate_errors_total",
    "Generate request errors by type",
    ["error_type"],
)

# -- Write pipeline --

WRITE_STAGE_DURATION = Histogram(
    "kvengine_write_stage_duration_seconds",
    "Per-stage latency in the write pipeline",
    ["stage"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30],
)

WRITE_TOTAL = Histogram(
    "kvengine_write_total_seconds",
    "Total write request duration",
    buckets=[0.5, 1, 2, 5, 10, 30],
)

SEED_TOKENS = Histogram(
    "kvengine_write_seed_tokens",
    "Token count of compressed seeds",
    buckets=[5, 10, 20, 50, 100, 200, 500],
)

WRITE_ERRORS = Counter(
    "kvengine_write_errors_total",
    "Write request errors by type",
    ["error_type"],
)

# -- Embedding --

EMBED_DURATION = Histogram(
    "kvengine_embed_duration_seconds",
    "Vertex AI embedding call duration",
    buckets=[0.05, 0.1, 0.25, 0.5, 1, 2, 5],
)

# -- Helpers --

def record_generate_stages(timer_stages: dict[str, float]) -> None:
    for stage_name, duration_ms in timer_stages.items():
        GENERATE_STAGE_DURATION.labels(stage=stage_name).observe(duration_ms / 1000)

def record_write_stages(timer_stages: dict[str, float]) -> None:
    for stage_name, duration_ms in timer_stages.items():
        WRITE_STAGE_DURATION.labels(stage=stage_name).observe(duration_ms / 1000)
