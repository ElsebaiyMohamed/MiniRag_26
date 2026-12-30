from dataclasses import dataclass
from typing import Literal

# (default, maximum) input counts per document embedding request.
EMBEDDING_BATCH_LIMITS: dict[str, tuple[int, int]] = {
    "COHERE": (96, 96),
    "OPENAI": (100, 2048),
}

MAX_RETRY_DELAY_SECONDS = 30.0
JITTER_RATIO = 0.25

ProjectIndexOutcome = Literal["success", "failed"]


@dataclass(frozen=True)
class BatchSizeResolution:
    backend: str
    requested: int
    effective: int
    limit: int
    clamped: bool


@dataclass(frozen=True)
class RetryDecision:
    should_retry: bool
    delay_seconds: float
    next_base_delay_seconds: float


@dataclass(frozen=True)
class AssetIndexOutcome:
    should_mark_indexed: bool
    should_rollback_vectors: bool
    file_success_delta: int
    file_failed_delta: int
    chunk_success_delta: int
    chunk_failed_delta: int
