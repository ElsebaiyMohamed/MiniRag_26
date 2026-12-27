import json
from collections import Counter
from pathlib import Path

import pytest

from eval.dataset import DatasetValidationError, load_dataset, validate_corpus


def _record(query_id="en-001"):
    return {
        "id": query_id,
        "lang": "en",
        "question": "How is the database configured?",
        "gold": [
            {
                "source": "docs/database.md",
                "text": "The application uses PostgreSQL.",
            }
        ],
    }


def test_load_dataset_uses_issue_schema(tmp_path):
    path = tmp_path / "queries.jsonl"
    path.write_text(json.dumps(_record()) + "\n", encoding="utf-8")

    queries = load_dataset(path)

    assert len(queries) == 1
    assert queries[0].id == "en-001"
    assert queries[0].lang == "en"
    assert queries[0].gold[0].source == "docs/database.md"


def test_load_dataset_rejects_duplicate_ids(tmp_path):
    path = tmp_path / "queries.jsonl"
    path.write_text(
        "\n".join(json.dumps(_record()) for _ in range(2)),
        encoding="utf-8",
    )

    with pytest.raises(DatasetValidationError, match="duplicate"):
        load_dataset(path)


@pytest.mark.parametrize(
    "record",
    [
        {
            "id": "x",
            "lang": "fr",
            "question": "q",
            "gold": [{"source": "s", "text": "t"}],
        },
        {"id": "x", "lang": "en", "question": "q", "gold": []},
        {
            "id": "x",
            "lang": "en",
            "question": " ",
            "gold": [{"source": "s", "text": "t"}],
        },
        {
            "id": "x",
            "lang": "en",
            "question": "q",
            "gold": [{"source": "", "text": "t"}],
        },
    ],
)
def test_load_dataset_rejects_invalid_records(tmp_path, record):
    path = tmp_path / "queries.jsonl"
    path.write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(DatasetValidationError):
        load_dataset(path)


def test_load_dataset_rejects_malformed_json(tmp_path):
    path = tmp_path / "queries.jsonl"
    path.write_text('{"id":', encoding="utf-8")

    with pytest.raises(DatasetValidationError, match="invalid JSON"):
        load_dataset(path)


def test_load_dataset_rejects_empty_file(tmp_path):
    path = tmp_path / "queries.jsonl"
    path.write_text("\n  \n", encoding="utf-8")

    with pytest.raises(DatasetValidationError, match="no query records"):
        load_dataset(path)


def test_automotive_corpus_has_balanced_languages_and_exact_evidence():
    root = Path(__file__).resolve().parents[3] / "eval/datasets/automotive"
    queries = load_dataset(root / "queries.jsonl")
    assert Counter(query.lang for query in queries) == {"en": 120, "ar": 120}
    assert len(list((root / "corpus").glob("*.md"))) == 48
    assert len({query.question for query in queries}) == len(queries)
    assert len(validate_corpus(root, queries)) == 64


def test_corpus_rejects_missing_evidence_and_path_escape(tmp_path):
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus/a.md").write_text("actual evidence", encoding="utf-8")
    record = _record()
    record["gold"] = [{"source": "a.md", "text": "wrong evidence"}]
    path = tmp_path / "queries.jsonl"
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(DatasetValidationError, match="Evidence not found"):
        validate_corpus(tmp_path, load_dataset(path))
    record["gold"][0]["source"] = "../queries.jsonl"
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(DatasetValidationError, match="Invalid corpus source"):
        validate_corpus(tmp_path, load_dataset(path))
