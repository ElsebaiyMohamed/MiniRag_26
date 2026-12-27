import json
from copy import deepcopy

import pytest

from eval.generation import summarize_queries
from eval.history import publish
from eval.matrix import summarize
from eval.metrics import QueryMetrics
from eval.report import EvaluationQueryResult, build_report


def report():
    result = build_report(
        dataset="cars",
        model="embed-one",
        embedding_tokens=0,
        embedding_cost=None,
        queries=[
            EvaluationQueryResult(
                lang,
                lang,
                100 if lang == "en" else 200,
                False,
                None,
                QueryMetrics({1: 1, 3: 1, 5: 1, 10: 1}, 1),
            )
            for lang in ("en", "ar")
        ],
    )
    result.update(
        configuration={
            "chunker": "default",
            "chunk_size": 400,
            "overlap_size": 0,
            "ar_normalize": "off",
            "embedding_dimensions": 2560,
        },
        dataset_sha256="fingerprint",
        processing={"seconds": 1, "chunks_added": 2},
        indexing={"seconds": 3},
    )
    return result


def test_history_retains_models_and_is_idempotent(tmp_path):
    source = tmp_path / "run.json"
    output = tmp_path / "published"
    first = report()
    source.write_text(json.dumps(first))
    ids = publish([source], output, label="first")
    publish([source], output, label="repeat")
    second = deepcopy(first)
    second["model"] = "embed-two"
    second["languages"]["ar"]["latency_ms"]["p95"] = 300
    source.write_text(json.dumps(second))
    publish([source], output, label="second")
    assert len(list(output.glob("*.json"))) == 2
    assert json.loads((output / f"{ids[0]}.json").read_text())["label"] == "first"
    markdown = (output / "COMPARISON.md").read_text()
    assert markdown.endswith("\n") and not markdown.endswith("\n\n")
    assert "embed-one" in markdown and "embed-two" in markdown
    assert "200.00" in markdown and "300.00" in markdown
    assert "Generation measurements pending" in markdown


def test_history_rejects_invalidated_and_partial_runs(tmp_path):
    source = tmp_path / "run.json"
    source.write_text(json.dumps({**report(), "invalidated": True}))
    with pytest.raises(ValueError, match="Invalidated"):
        publish([source], tmp_path / "output")
    source.write_text("{}")
    with pytest.raises(ValueError, match="complete"):
        publish([source], tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_history_displays_direct_vector_and_index_stage_timings(tmp_path):
    sample = report()
    sample["languages"]["ar"]["vector_retrieval_latency_ms"] = {
        "count": 1,
        "p50": 7,
        "p95": 9,
    }
    sample["indexing"]["stages"] = {
        "vector_insert": {
            "ar": {
                "count": 2,
                "total_ms": 250,
                "p50": 100,
                "p95": 150,
            }
        }
    }
    source = tmp_path / "run.json"
    source.write_text(json.dumps(sample))
    output = tmp_path / "published"
    run_id = publish([source], output)[0]
    markdown = (output / "COMPARISON.md").read_text()
    assert "n/a/7.00 | n/a/9.00" in markdown
    assert "n/a/250.00" in markdown
    individual = (output / f"{run_id}.md").read_text()
    assert "n/a/7.00 | n/a/9.00" in individual
    assert "n/a/250.00" in individual


@pytest.mark.parametrize(
    "change", ["model", "dataset_sha256", "embedding_dimensions", "min_coverage"]
)
def test_matrix_does_not_attribute_model_or_dataset_changes_to_chunking(change):
    default = report()
    recursive = deepcopy(default)
    recursive["configuration"]["chunker"] = "recursive"
    if change in ("model", "dataset_sha256"):
        recursive[change] = "different"
    else:
        recursive["configuration"][change] = 99
    rows = summarize([default, recursive])
    assert rows[2]["delta_recall5"] is None
    assert rows[3]["delta_mrr10"] is None


def test_generation_latency_missing_is_not_reported_as_zero():
    languages = summarize_queries(
        [
            {
                "lang": "en",
                "failed": False,
                "answer": "answer",
                "latency_ms": 120,
                "generation_latency_ms": 100,
            },
            {
                "lang": "ar",
                "failed": True,
                "answer": None,
                "latency_ms": 20,
                "generation_latency_ms": None,
            },
        ]
    )
    assert languages["en"]["generation_latency_ms"] == {"p50": 100, "p95": 100}
    assert languages["ar"]["generation_latency_ms"] == {"p50": None, "p95": None}
    assert languages["ar"]["failures"] == 1
    assert languages["ar"]["nonempty_answers"] == 0


def test_generation_history_preserves_separate_timings(tmp_path):
    sample = report()
    sample.update(
        evaluation_type="generation",
        model="generator",
        languages=summarize_queries(
            [
                {
                    "lang": "ar",
                    "failed": False,
                    "answer": "answer",
                    "latency_ms": 120,
                    "generation_latency_ms": 100,
                },
            ]
        ),
    )
    sample["configuration"]["embedding_model"] = "embed-one"
    source = tmp_path / "generation.json"
    source.write_text(json.dumps(sample))
    publish([source], tmp_path / "published")
    markdown = (tmp_path / "published/COMPARISON.md").read_text()
    assert "generator" in markdown and "embed-one" in markdown
    assert "n/a/100.00 | n/a/100.00 | n/a/120.00 | n/a/120.00" in markdown


def test_global_deltas_require_matching_models_and_manifests(tmp_path):
    source = tmp_path / "run.json"
    output = tmp_path / "published"
    default = report()
    source.write_text(json.dumps(default))
    publish([source], output, manifest={"digest": "one"})
    recursive = deepcopy(default)
    recursive["configuration"]["chunker"] = "recursive"
    recursive["metrics"]["ar"]["recall_at"]["5"] = 0.8
    source.write_text(json.dumps(recursive))
    recursive_id = publish([source], output, manifest={"digest": "one"})[0]
    markdown = (output / "COMPARISON.md").read_text()
    assert f"| {recursive_id} | 0.000/-0.200" in markdown
    recursive["model"] = "another"
    source.write_text(json.dumps(recursive))
    other_id = publish([source], output, manifest={"digest": "two"})[0]
    markdown = (output / "COMPARISON.md").read_text()
    assert f"| {other_id} | 0.000/" not in markdown
