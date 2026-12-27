"""Reproducible short-answer evaluation against dataset-specific references."""

import hashlib
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from eval.metrics import _tokens
from ingestion.normalization import normalize_ar

SCORING_POLICY = "short-answer-v1"
INSTRUCTIONS = {
    "en": "Give only the likely diagnosis in one short phrase, without explanation.",
    "ar": "اذكر التشخيص المرجح فقط في عبارة قصيرة دون شرح.",
}


def answer_tokens(text):
    return _tokens(normalize_ar(text, "basic"))


class ShortAnswerPrompt:
    """Apply the answer format after search, keeping references out of the prompt."""

    def __init__(self, builder, lang):
        self.builder = builder
        self.instruction = INSTRUCTIONS[lang]

    def build(self, query, documents):
        bundle = self.builder.build(query=query, documents=documents)
        return replace(bundle, system_prompt=bundle.system_prompt + "\n" + self.instruction)


def load_references(dataset, queries):
    path = Path(dataset) / "generation.json"
    references = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(references, dict) or not references:
        raise ValueError("Expected a mapping of generation query IDs to answers")
    known = {query.id for query in queries}
    for key, answers in references.items():
        if key not in known:
            raise ValueError(f"Unknown generation query ID: {key}")
        if not isinstance(answers, list) or not answers or any(
            not isinstance(value, str) or not answer_tokens(value) for value in answers
        ):
            raise ValueError(f"Invalid reference answers for {key}")
    return references


def scoring_policy(references):
    # Include order and instructions so a resume cannot mix evaluation protocols.
    encoded = json.dumps([references, INSTRUCTIONS]).encode()
    return {
        "scoring_policy": SCORING_POLICY,
        "reference_sha256": hashlib.sha256(encoded).hexdigest(),
        "sample_ids": list(references),
    }


def score_answer(answer, references):
    """Use the highest-F1 variant, preferring an exact match on ties."""
    predicted = answer_tokens(answer or "")
    counts = Counter(predicted)
    candidates = []
    for reference in references:
        expected = answer_tokens(reference)
        overlap = sum((counts & Counter(expected)).values())
        candidates.append({
            "exact_match": int(predicted == expected),
            "precision": overlap / len(predicted) if predicted else 0.0,
            "recall": overlap / len(expected),
            "f1": 2 * overlap / (len(predicted) + len(expected)),
        })
    return max(candidates, key=lambda scores: (scores["f1"], scores["exact_match"]))


def average_scores(items):
    return {
        key: sum(item["scores"][key] for item in items) / len(items)
        for key in items[0]["scores"]
    }
