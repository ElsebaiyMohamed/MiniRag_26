import json

import pytest

from eval.calibrate_threshold import (
    _load_unanswerable,
    _source_names,
    build_threshold_curve,
)


def test_threshold_curve_selects_balanced_score_and_favors_lower_threshold_ties():
    result = build_threshold_curve([
        {
            "answerable": True,
            "scores": [0.8, 0.4],
            "relevant_score": 0.8,
            "error": None,
        },
        {
            "answerable": True,
            "scores": [0.5, 0.45],
            "relevant_score": 0.5,
            "error": None,
        },
        {
            "answerable": False,
            "scores": [0.6, 0.3],
            "relevant_score": None,
            "error": None,
        },
        {
            "answerable": False,
            "scores": [0.2, 0.1],
            "relevant_score": None,
            "error": None,
        },
    ])

    assert result["selected_threshold"] == 0.3
    selected = next(
        point for point in result["curve"] if point["threshold"] == 0.3
    )
    assert selected["answerable_evidence_retained_rate"] == 1
    assert selected["unanswerable_refusal_rate"] == 0.5
    assert selected["answerable_false_refusal_rate"] == 0


def test_unanswerable_snapshot_loader_validates_and_maps_language(tmp_path):
    path = tmp_path / "unanswerable.jsonl"
    path.write_text(
        json.dumps({"id": "ar-1", "lang": "ar", "question": "ما العطل؟"})
        + "\n",
        encoding="utf-8",
    )

    queries = _load_unanswerable(path)

    assert [(query.id, query.lang, query.gold) for query in queries] == [
        ("ar-1", "ar", ())
    ]

    path.write_text(
        '{"id":"x","lang":"en","question":"q"}\n'
        '{"id":"x","lang":"en","question":"q"}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate"):
        _load_unanswerable(path)


def test_source_names_maps_sanitized_assets_to_corpus_files(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "battery-en.md").write_text("evidence", encoding="utf-8")

    class Asset:
        asset_name = "120000_batteryen.md"

    assert _source_names(corpus, [Asset()]) == {
        "120000_batteryen.md": "battery-en.md"
    }
