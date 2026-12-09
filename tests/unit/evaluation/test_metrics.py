import pytest

from eval.dataset import GoldSpan
from eval.metrics import (
    RetrievedEvidence,
    aggregate_metrics,
    evaluate_query,
    matches_gold_span,
    span_coverage,
)


def test_recall_counts_distinct_gold_spans_and_mrr_uses_first_hit():
    gold = [
        GoldSpan("a.md", "alpha beta gamma"),
        GoldSpan("b.md", "delta epsilon zeta"),
    ]
    retrieved = [
        RetrievedEvidence("wrong.md", "alpha beta gamma"),
        RetrievedEvidence("a.md", "alpha beta gamma"),
        RetrievedEvidence("b.md", "delta epsilon zeta"),
    ]

    metrics = evaluate_query(retrieved, gold)

    assert metrics.recall_at == {1: 0.0, 3: 1.0, 5: 1.0, 10: 1.0}
    assert metrics.mrr_at_10 == 0.5


def test_recall_is_fraction_of_gold_spans_found():
    gold = [
        GoldSpan("a.md", "alpha beta"),
        GoldSpan("b.md", "gamma delta"),
    ]
    retrieved = [RetrievedEvidence("a.md", "alpha beta")]

    metrics = evaluate_query(retrieved, gold, ks=(1,))

    assert metrics.recall_at[1] == 0.5


def test_empty_retrieval_is_a_miss():
    metrics = evaluate_query(
        [],
        [GoldSpan("a.md", "alpha beta")],
    )

    assert metrics.recall_at == {1: 0.0, 3: 0.0, 5: 0.0, 10: 0.0}
    assert metrics.mrr_at_10 == 0.0


def test_span_coverage_uses_unicode_tokens_and_multiset_overlap():
    assert span_coverage("مقدمة قاعدة البيانات", "قاعدة البيانات") == 1.0
    assert span_coverage("alpha alpha beta", "alpha alpha alpha beta") == 0.75


def test_gold_match_requires_same_source():
    gold = GoldSpan("expected.md", "the expected supporting passage")
    retrieved = RetrievedEvidence("other.md", "the expected supporting passage")

    assert not matches_gold_span(retrieved, gold)


def test_span_match_uses_configured_coverage():
    gold = GoldSpan("a.md", "alpha beta gamma delta")
    retrieved = RetrievedEvidence("a.md", "alpha beta")

    assert matches_gold_span(retrieved, gold, min_coverage=0.5)
    assert not matches_gold_span(retrieved, gold, min_coverage=0.75)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ks": ()},
        {"ks": (1, 1)},
        {"ks": (0,)},
        {"min_coverage": 0},
        {"min_coverage": 1.1},
    ],
)
def test_evaluate_query_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        evaluate_query(
            [RetrievedEvidence("a.md", "alpha beta")],
            [GoldSpan("a.md", "alpha beta")],
            **kwargs,
        )


def test_aggregate_metrics_macro_averages_queries():
    results = [
        evaluate_query(
            [RetrievedEvidence("a.md", "alpha beta")],
            [GoldSpan("a.md", "alpha beta")],
            ks=(1, 3),
        ),
        evaluate_query([], [GoldSpan("b.md", "gamma delta")], ks=(1, 3)),
    ]

    aggregate = aggregate_metrics(results)

    assert aggregate.recall_at == {1: 0.5, 3: 0.5}
    assert aggregate.mrr_at_10 == 0.5


def test_aggregate_metrics_rejects_empty_or_inconsistent_results():
    with pytest.raises(ValueError, match="at least one"):
        aggregate_metrics([])

    first = evaluate_query(
        [], [GoldSpan("a.md", "alpha")], ks=(1,)
    )
    second = evaluate_query(
        [], [GoldSpan("b.md", "beta")], ks=(1, 3)
    )
    with pytest.raises(ValueError, match="same recall cutoffs"):
        aggregate_metrics([first, second])
