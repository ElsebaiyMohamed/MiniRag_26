import json

import pytest

from eval.dataset import DatasetValidationError, load_dataset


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
        {"id": "x", "lang": "fr", "question": "q", "gold": [{"source": "s", "text": "t"}]},
        {"id": "x", "lang": "en", "question": "q", "gold": []},
        {"id": "x", "lang": "en", "question": " ", "gold": [{"source": "s", "text": "t"}]},
        {"id": "x", "lang": "en", "question": "q", "gold": [{"source": "", "text": "t"}]},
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
