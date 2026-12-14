"""Report serialization and baseline comparison for retrieval evaluations."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eval.metrics import QueryMetrics, aggregate_metrics


@dataclass(frozen=True)
class EvaluationQueryResult:
    query_id: str
    lang: str
    latency_ms: float
    failed: bool
    error: str | None
    metrics: QueryMetrics
    embedding_latency_ms: float | None = None
    vector_retrieval_latency_ms: float | None = None


def metrics_dict(metrics: QueryMetrics) -> dict[str, Any]:
    return {
        "recall_at": {str(k): value for k, value in metrics.recall_at.items()},
        "mrr_at_10": metrics.mrr_at_10,
    }


def build_report(
    *,
    dataset: str,
    model: str,
    queries: list[EvaluationQueryResult],
    embedding_tokens: int,
    embedding_cost: float | None,
) -> dict[str, Any]:
    """Build a stable JSON-compatible report from query outcomes."""
    grouped: dict[str, list[QueryMetrics]] = {"all": [], "en": [], "ar": []}
    for result in queries:
        grouped["all"].append(result.metrics)
        grouped[result.lang].append(result.metrics)

    metrics = {
        language: metrics_dict(aggregate_metrics(values))
        for language, values in grouped.items()
        if values
    }
    latencies = sorted(result.latency_ms for result in queries)
    failures = sum(result.failed for result in queries)
    return {
        "dataset": dataset,
        "model": model,
        "query_count": len(queries),
        "failures": failures,
        "latency_ms": {
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
        },
        "embedding": {
            "total_tokens": embedding_tokens or None,
            "estimated_cost": (
                embedding_cost
                if embedding_tokens and embedding_cost is not None
                else None
            ),
        },
        "metrics": metrics,
        "languages": {
            language: {
                "query_count": len(items),
                "failures": sum(item.failed for item in items),
                "latency_ms": {
                    "p50": _percentile(sorted(item.latency_ms for item in items), 0.50),
                    "p95": _percentile(sorted(item.latency_ms for item in items), 0.95),
                },
                "embedding_latency_ms": latency_summary(
                    [item.embedding_latency_ms for item in items]
                ),
                "vector_retrieval_latency_ms": latency_summary(
                    [item.vector_retrieval_latency_ms for item in items]
                ),
            }
            for language in ("en", "ar")
            if (items := [item for item in queries if item.lang == language])
        },
        "queries": [
            {
                "query_id": result.query_id,
                "lang": result.lang,
                "latency_ms": result.latency_ms,
                "failed": result.failed,
                "error": result.error,
                "metrics": metrics_dict(result.metrics),
                "embedding_latency_ms": result.embedding_latency_ms,
                "vector_retrieval_latency_ms": result.vector_retrieval_latency_ms,
            }
            for result in queries
        ],
    }


def write_report(
    report: dict[str, Any], output_dir: str | Path, stem: str
) -> tuple[Path, Path]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    json_path = output_path / f"{stem}.json"
    markdown_path = output_path / f"{stem}.md"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, markdown_path


def compare_report(
    report: dict[str, Any], baseline_path: str | Path, max_drop: float
) -> tuple[bool, str]:
    baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    for key in ("dataset", "dataset_sha256", "model"):
        if report.get(key) != baseline.get(key):
            return False, f"Cannot compare different {key} values"
    for key in (
        "embedding_backend",
        "embedding_dimensions",
        "min_coverage",
        "limit",
        "k",
    ):
        if report.get("configuration", {}).get(key) != baseline.get(
            "configuration", {}
        ).get(key):
            return False, f"Cannot compare different {key} values"
    current = report["metrics"]["all"]["recall_at"]["5"]
    previous = baseline["metrics"]["all"]["recall_at"]["5"]
    delta = current - previous
    passed = delta >= -max_drop
    return (
        passed,
        f"recall@5 baseline={previous:.3f} current={current:.3f} delta={delta:+.3f} threshold={max_drop:.3f}",
    )


def compatible_retrieval(left: dict, right: dict) -> bool:
    """Model/dataset/policy changes must not produce a chunker-only delta."""
    return all(
        left.get(key) == right.get(key)
        for key in (
            "dataset",
            "dataset_sha256",
            "model",
        )
    ) and all(
        left.get("configuration", {}).get(key)
        == right.get("configuration", {}).get(key)
        for key in (
            "embedding_backend",
            "embedding_dimensions",
            "min_coverage",
            "limit",
            "k",
            "embedding_input",
            "embedding_model_digest",
            "search_policy",
            "transport",
            "timing_policy",
        )
    )


def render_markdown(report):
    from eval.tables import retrieval_markdown

    return retrieval_markdown(report)


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    index = min(len(values) - 1, math.ceil(len(values) * fraction) - 1)
    return values[index]


def latency_summary(values):
    measured = sorted(value for value in values if value is not None)
    return {
        "count": len(measured),
        "p50": _percentile(measured, 0.5) if measured else None,
        "p95": _percentile(measured, 0.95) if measured else None,
    }
