"""Language-independent retrieval metrics and gold-span matching."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from eval.dataset import GoldSpan


@dataclass(frozen=True)
class RetrievedEvidence:
    """Retrieved text with its original source identity."""

    source: str
    text: str


@dataclass(frozen=True)
class QueryMetrics:
    """Metrics for one query; recall is the fraction of gold spans found."""

    recall_at: dict[int, float]
    mrr_at_10: float


def _tokens(text: str) -> list[str]:
    """Normalize Unicode and tokenize while preserving Arabic letters."""
    normalized = unicodedata.normalize("NFC", text).casefold()
    return re.findall(r"\w+", normalized, flags=re.UNICODE)


def span_coverage(retrieved_text: str, gold_text: str) -> float:
    """Return multiset token overlap as a fraction of gold-span tokens."""
    gold_tokens = _tokens(gold_text)
    if not gold_tokens:
        return 0.0

    overlap = Counter(_tokens(retrieved_text)) & Counter(gold_tokens)
    return sum(overlap.values()) / len(gold_tokens)


def matches_gold_span(
    retrieved: RetrievedEvidence,
    gold: GoldSpan,
    *,
    min_coverage: float = 0.5,
) -> bool:
    """Match only within the same source and above the configured coverage."""
    if not 0.0 < min_coverage <= 1.0:
        raise ValueError("min_coverage must be in the range (0, 1]")
    if retrieved.source != gold.source:
        return False
    return span_coverage(retrieved.text, gold.text) >= min_coverage


def evaluate_query(
    retrieved: Iterable[RetrievedEvidence],
    gold: Iterable[GoldSpan],
    *,
    ks: tuple[int, ...] = (1, 3, 5, 10),
    min_coverage: float = 0.5,
) -> QueryMetrics:
    """Compute per-query recall@K and MRR@10.

    Each gold span is counted once, even if multiple retrieved chunks match it.
    A query with no retrieved evidence is a miss at every cutoff.
    """
    retrieved_items = list(retrieved)
    gold_items = list(gold)
    if not gold_items:
        raise ValueError("gold must contain at least one span")
    if not ks or any(k <= 0 for k in ks):
        raise ValueError("ks must contain positive integers")
    if len(set(ks)) != len(ks):
        raise ValueError("ks must not contain duplicates")
    if not 0.0 < min_coverage <= 1.0:
        raise ValueError("min_coverage must be in the range (0, 1]")

    recall_at: dict[int, float] = {}
    for k in ks:
        matched = {
            index
            for item in retrieved_items[:k]
            for index, gold_span in enumerate(gold_items)
            if matches_gold_span(
                item, gold_span, min_coverage=min_coverage
            )
        }
        recall_at[k] = len(matched) / len(gold_items)

    reciprocal_rank = 0.0
    for rank, item in enumerate(retrieved_items[:10], start=1):
        if any(
            matches_gold_span(item, gold_span, min_coverage=min_coverage)
            for gold_span in gold_items
        ):
            reciprocal_rank = 1.0 / rank
            break

    return QueryMetrics(
        recall_at=recall_at,
        mrr_at_10=reciprocal_rank,
    )


def aggregate_metrics(results: Iterable[QueryMetrics]) -> QueryMetrics:
    """Macro-average per-query metrics; every query has equal weight."""
    items = list(results)
    if not items:
        raise ValueError("results must contain at least one query")

    expected_ks = set(items[0].recall_at)
    if any(set(item.recall_at) != expected_ks for item in items):
        raise ValueError("all query results must use the same recall cutoffs")

    return QueryMetrics(
        recall_at={
            k: sum(item.recall_at[k] for item in items) / len(items)
            for k in sorted(expected_ks)
        },
        mrr_at_10=sum(item.mrr_at_10 for item in items) / len(items),
    )
