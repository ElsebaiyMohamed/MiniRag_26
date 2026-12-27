"""Loading and validating retrieval evaluation query datasets."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Language = Literal["en", "ar"]


@dataclass(frozen=True)
class GoldSpan:
    """A supporting text span and the source document it belongs to."""

    source: str
    text: str


@dataclass(frozen=True)
class RetrievalQuery:
    """One language-tagged query with one or more supporting spans."""

    id: str
    lang: Language
    question: str
    gold: tuple[GoldSpan, ...]


class DatasetValidationError(ValueError):
    """Raised when a JSONL evaluation dataset violates its schema."""


def load_dataset(path: str | Path) -> list[RetrievalQuery]:
    """Load the issue-defined JSONL schema and reject malformed records."""
    dataset_path = Path(path)
    queries: list[RetrievalQuery] = []
    seen_ids: set[str] = set()

    try:
        lines = dataset_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise DatasetValidationError(
            f"Could not read dataset '{dataset_path}': {exc}"
        ) from exc

    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue

        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DatasetValidationError(
                f"Line {line_number}: invalid JSON: {exc.msg}"
            ) from exc

        if not isinstance(record, dict):
            raise DatasetValidationError(
                f"Line {line_number}: each record must be a JSON object"
            )

        query_id = record.get("id")
        lang = record.get("lang")
        question = record.get("question")
        raw_gold = record.get("gold")

        if not isinstance(query_id, str) or not query_id.strip():
            raise DatasetValidationError(
                f"Line {line_number}: 'id' must be a non-empty string"
            )
        if query_id in seen_ids:
            raise DatasetValidationError(
                f"Line {line_number}: duplicate query id '{query_id}'"
            )
        if lang not in ("en", "ar"):
            raise DatasetValidationError(
                f"Line {line_number}: 'lang' must be 'en' or 'ar'"
            )
        if not isinstance(question, str) or not question.strip():
            raise DatasetValidationError(
                f"Line {line_number}: 'question' must be a non-empty string"
            )
        if not isinstance(raw_gold, list) or not raw_gold:
            raise DatasetValidationError(
                f"Line {line_number}: 'gold' must be a non-empty array"
            )

        gold_spans: list[GoldSpan] = []
        for gold_index, item in enumerate(raw_gold, start=1):
            if not isinstance(item, dict):
                raise DatasetValidationError(
                    f"Line {line_number}: gold item {gold_index} must be an object"
                )
            source = item.get("source")
            text = item.get("text")
            if not isinstance(source, str) or not source.strip():
                raise DatasetValidationError(
                    f"Line {line_number}: gold item {gold_index} needs a non-empty 'source'"
                )
            if not isinstance(text, str) or not text.strip():
                raise DatasetValidationError(
                    f"Line {line_number}: gold item {gold_index} needs non-empty 'text'"
                )
            gold_spans.append(GoldSpan(source=source, text=text))

        seen_ids.add(query_id)
        queries.append(
            RetrievalQuery(
                id=query_id,
                lang=lang,
                question=question,
                gold=tuple(gold_spans),
            )
        )

    if not queries:
        raise DatasetValidationError(
            f"Dataset '{dataset_path}' contains no query records"
        )

    return queries


def validate_corpus(dataset: str | Path, queries: list[RetrievalQuery]) -> str:
    """Validate exact evidence and hash the query/corpus bytes for comparisons."""
    root = Path(dataset).resolve()
    corpus = root / "corpus"
    files = sorted(path for path in corpus.iterdir() if path.is_file())
    if not files:
        raise DatasetValidationError("Corpus is empty")
    digest = hashlib.sha256()
    for path in [root / "queries.jsonl", *files]:
        digest.update(str(path.relative_to(root)).replace("\\", "/").encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    contents = {}
    for query in queries:
        for gold in query.gold:
            path = (corpus / gold.source).resolve()
            if path.parent != corpus or not path.is_file():
                raise DatasetValidationError(f"Invalid corpus source: {gold.source}")
            if path not in contents:
                contents[path] = path.read_text(encoding="utf-8")
            if gold.text not in contents[path]:
                raise DatasetValidationError(
                    f"Evidence not found: {query.id} / {gold.source}"
                )
    return digest.hexdigest()
