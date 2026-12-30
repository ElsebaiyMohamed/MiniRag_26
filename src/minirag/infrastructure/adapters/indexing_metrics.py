from prometheus_client import Counter, Histogram

from minirag.application.use_cases.indexing.ports import IndexingMetrics

EMBEDDING_REQUESTS = Counter(
    "embedding_requests_total", "Embedding requests made during indexing", ["outcome"]
)
EMBEDDING_BATCH_SECONDS = Histogram(
    "embedding_batch_seconds", "Time spent embedding an indexing batch",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 30, 60, 120),
)
INDEXING_CHUNKS = Counter(
    "indexing_chunks_total", "Chunks processed during indexing", ["outcome"]
)


class PrometheusIndexingMetrics(IndexingMetrics):
    def embedding(self, outcome: str, elapsed_seconds: float) -> None:
        EMBEDDING_REQUESTS.labels(outcome=outcome).inc()
        EMBEDDING_BATCH_SECONDS.observe(elapsed_seconds)

    def chunks(self, outcome: str, count: int) -> None:
        if count:
            INDEXING_CHUNKS.labels(outcome=outcome).inc(count)
