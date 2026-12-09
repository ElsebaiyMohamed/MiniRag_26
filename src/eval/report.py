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
        "queries": [
            {
                "query_id": result.query_id,
                "lang": result.lang,
                "latency_ms": result.latency_ms,
                "failed": result.failed,
                "error": result.error,
                "metrics": metrics_dict(result.metrics),
            }
            for result in queries
        ],
    }


def write_report(report: dict[str, Any], output_dir: str | Path, stem: str) -> tuple[Path, Path]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    json_path = output_path / f"{stem}.json"
    markdown_path = output_path / f"{stem}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, markdown_path


def compare_report(report: dict[str, Any], baseline_path: str | Path, max_drop: float) -> tuple[bool, str]:
    baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    current = report["metrics"]["all"]["recall_at"]["5"]
    previous = baseline["metrics"]["all"]["recall_at"]["5"]
    delta = current - previous
    passed = delta >= -max_drop
    return passed, f"recall@5 baseline={previous:.4f} current={current:.4f} delta={delta:+.4f} threshold={max_drop:.4f}"


def render_markdown(report: dict[str, Any]) -> str:
    cutoffs = sorted(
        {int(k) for values in report["metrics"].values() for k in values["recall_at"]}
    )
    headers = " | ".join(["Language", *(f"Recall@{k}" for k in cutoffs), "MRR@10"])
    separators = " | ".join(["---", *(["---:"] * (len(cutoffs) + 1))])
    lines = [
        f"# Retrieval evaluation: {report['dataset']}",
        "",
        f"Model: `{report['model']}`  ",
        f"Queries: {report['query_count']}  ",
        f"Failures: {report['failures']}  ",
        f"Latency p50/p95: {report['latency_ms']['p50']:.2f}/{report['latency_ms']['p95']:.2f} ms",
        "",
        f"| {headers} |",
        f"| {separators} |",
    ]
    for language in ("all", "en", "ar"):
        values = report["metrics"].get(language)
        if values is None:
            continue
        recall = values["recall_at"]
        recall_values = " | ".join(f"{recall[str(k)]:.4f}" for k in cutoffs)
        lines.append(
            f"| {language} | {recall_values} | {values['mrr_at_10']:.4f} |"
        )
    lines.extend([
        "",
        "Embedding tokens: "
        + (
            str(report["embedding"]["total_tokens"])
            if report["embedding"]["total_tokens"] is not None
            else "not reported by provider"
        ),
        "Estimated embedding cost: "
        + (
            f"${report['embedding']['estimated_cost']:.6f}"
            if report["embedding"]["estimated_cost"] is not None
            else "unavailable"
        ),
        "",
    ])
    return "\n".join(lines)


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    index = min(len(values) - 1, math.ceil(len(values) * fraction) - 1)
    return values[index]
