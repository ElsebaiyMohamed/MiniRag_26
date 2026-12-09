import json

from eval.metrics import QueryMetrics
from eval.report import (
    EvaluationQueryResult,
    build_report,
    compare_report,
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
    assert "| ar |" in render_markdown(report)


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
    assert "Recall@5" in markdown_path.read_text(encoding="utf-8")
    assert compare_report(report, baseline, max_drop=0.05)[0]

    regressed = build_report(
        dataset="seed",
        model="test-model",
        queries=[_result("en-1", "en", 0.70)],
        embedding_tokens=5,
        embedding_cost=0.0,
    )
    assert not compare_report(regressed, baseline, max_drop=0.02)[0]
