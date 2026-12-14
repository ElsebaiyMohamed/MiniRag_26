import json

import pytest

from eval.metrics import QueryMetrics
from eval.report import (
    EvaluationQueryResult,
    build_report,
    compare_report,
    latency_summary,
    render_markdown,
    write_report,
)


def _result(query_id, lang, recall, *, failed=False, latency=12.0):
    return EvaluationQueryResult(
        query_id=query_id,
        lang=lang,
        latency_ms=latency,
        failed=failed,
        error="TimeoutError" if failed else None,
        metrics=QueryMetrics(
            recall_at={1: recall, 3: recall, 5: recall, 10: recall},
            mrr_at_10=recall,
        ),
    )


def test_report_splits_languages_and_keeps_failed_queries_as_misses():
    report = build_report(
        dataset="seed",
        model="test-model",
        queries=[
            _result("en-1", "en", 1.0),
            _result("ar-1", "ar", 0.0, failed=True, latency=30.0),
        ],
        embedding_tokens=25,
        embedding_cost=0.01,
    )

    assert report["failures"] == 1
    assert report["metrics"]["all"]["recall_at"]["5"] == 0.5
    assert report["metrics"]["en"]["mrr_at_10"] == 1.0
    assert report["metrics"]["ar"]["mrr_at_10"] == 0.0
    assert report["latency_ms"] == {"p50": 12.0, "p95": 30.0}
    assert "1/1" in render_markdown(report)


def test_provider_embedding_timings_are_not_confused_with_search_latency():
    query = EvaluationQueryResult(
        "en", "en", 120, False, None, QueryMetrics({5: 1}, 1), 90, 12
    )
    report = build_report(
        dataset="cars",
        model="embed",
        queries=[query],
        embedding_tokens=0,
        embedding_cost=None,
    )
    assert report["languages"]["en"]["embedding_latency_ms"] == {
        "count": 1,
        "p50": 90,
        "p95": 90,
    }
    assert report["queries"][0]["embedding_latency_ms"] == 90
    assert report["languages"]["en"]["vector_retrieval_latency_ms"]["p95"] == 12
    assert report["queries"][0]["vector_retrieval_latency_ms"] == 12
    assert report["latency_ms"]["p50"] == 120
    assert latency_summary([None]) == {"count": 0, "p50": None, "p95": None}


def test_write_report_and_compare_baseline(tmp_path):
    report = build_report(
        dataset="seed",
        model="test-model",
        queries=[_result("en-1", "en", 0.75)],
        embedding_tokens=5,
        embedding_cost=0.0,
    )
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps(report), encoding="utf-8")

    json_path, markdown_path = write_report(report, tmp_path / "results", "run")

    assert json.loads(json_path.read_text(encoding="utf-8")) == report
    assert "R@5" in markdown_path.read_text(encoding="utf-8")
    assert compare_report(report, baseline, max_drop=0.05)[0]

    regressed = build_report(
        dataset="seed",
        model="test-model",
        queries=[_result("en-1", "en", 0.70)],
        embedding_tokens=5,
        embedding_cost=0.0,
    )
    assert not compare_report(regressed, baseline, max_drop=0.02)[0]


@pytest.mark.parametrize(
    "key",
    ["dataset", "dataset_sha256", "model", "embedding_dimensions", "min_coverage"],
)
def test_comparison_rejects_incompatible_experiments(tmp_path, key):
    report = build_report(
        dataset="cars",
        model="local",
        queries=[_result("q", "en", 1)],
        embedding_tokens=0,
        embedding_cost=None,
    )
    report["dataset_sha256"] = "original"
    report["configuration"] = {"embedding_dimensions": 512, "min_coverage": 0.5}
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps(report), encoding="utf-8")
    if key in report["configuration"]:
        report["configuration"][key] = 999
    else:
        report[key] = "changed"
    assert compare_report(report, baseline, 0.02) == (
        False,
        f"Cannot compare different {key} values",
    )
