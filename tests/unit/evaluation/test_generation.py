import json
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from eval.answer_scoring import score_answer
from eval.generation import run_generation
from helpers.config import Settings


def setup(monkeypatch, tmp_path):
    from eval import generation

    baseline = {
        "model": "embed",
        "dataset_sha256": "hash",
        "configuration": {
            "embedding_dimensions": 2560,
            "embedding_backend": "OPENAI",
            "ar_normalize": "basic",
            "project_id": 99,
        },
    }
    path = tmp_path / "retrieval.json"
    path.write_text(json.dumps(baseline))
    settings = Settings.model_construct(
        EMBEDDING_MODEL_ID="embed",
        EMBEDDING_MODEL_SIZE=2560,
        EMBEDDING_BACKEND="OPENAI",
        GENERATION_MODEL_ID="qwen3:4b",
        GENERATION_BACKEND="OPENAI",
        AR_NORMALIZE="off",
    )
    monkeypatch.setattr(generation, "Settings", lambda **kwargs: settings)
    monkeypatch.setattr(generation, "validate_corpus", lambda *args: "hash")
    monkeypatch.setattr(
        generation,
        "load_dataset",
        lambda *args: [
            SimpleNamespace(id=lang, lang=lang, question="question")
            for lang in ("en", "ar")
        ],
    )
    container = SimpleNamespace(
        close=AsyncMock(),
        answer_question=SimpleNamespace(
            execute=AsyncMock(), search_project=SimpleNamespace(vector_store=object())
        ),
    )
    build = AsyncMock(return_value=container)
    monkeypatch.setattr(generation, "build_container", build)
    args = Namespace(
        retrieval_report=path,
        dataset="cars",
        config="local.env",
        per_language=1,
        limit=3,
    )
    return settings, container, build, args


@pytest.mark.asyncio
@pytest.mark.parametrize("no_think", [False, True])
async def test_generation_uses_indexed_policy_and_localized_prompts(
    monkeypatch, tmp_path, no_think
):
    settings, container, build, args = setup(monkeypatch, tmp_path)
    args.no_think = no_think
    container.answer_question.execute.side_effect = [
        SimpleNamespace(
            outcome="success",
            answer="answer",
            error=None,
            generation_telemetry=SimpleNamespace(latency_ms=123, completion_tokens=20),
        ),
        RuntimeError("provider error"),
    ]
    result = await run_generation(args)
    assert [call.args[0].PRIMARY_LANG for call in build.call_args_list] == ["en", "ar"]
    assert all(call.args[0].AR_NORMALIZE == "basic" for call in build.call_args_list)
    assert result["model"] == "qwen3:4b"
    assert result["failures"] == 1
    assert result["languages"]["en"]["generation_latency_ms"]["p50"] == 123
    assert result["queries"][1]["error"] == "RuntimeError"
    assert container.close.await_count == 2
    assert container.answer_question.execute.call_args.args[0].text == "question" + (
        "\n/no_think" if no_think else ""
    )
    assert settings.PRIMARY_LANG == "en"


@pytest.mark.asyncio
async def test_generation_rejects_embedding_mismatch_before_database_access(
    monkeypatch, tmp_path
):
    settings, _, build, args = setup(monkeypatch, tmp_path)
    settings.EMBEDDING_MODEL_SIZE = 512
    with pytest.raises(ValueError, match="indexed retrieval"):
        await run_generation(args)
    build.assert_not_awaited()


@pytest.mark.asyncio
async def test_generation_total_excludes_both_model_swaps(monkeypatch, tmp_path):
    from eval import generation

    _settings, container, _, args = setup(monkeypatch, tmp_path)
    baseline = json.loads(args.retrieval_report.read_text())
    baseline["configuration"]["timing_policy"] = "wall_minus_ollama_load"
    args.retrieval_report.write_text(json.dumps(baseline))
    clients = []

    def install(container, settings):
        native = SimpleNamespace(events=[], close=AsyncMock())
        native.loading_ms = lambda: sum(e["load_ms"] for e in native.events)
        clients.append(native)
        return native

    monkeypatch.setattr("eval.ollama.install", install)
    ticks = iter([0, 1, 2, 3])
    monkeypatch.setattr(
        generation, "time", SimpleNamespace(perf_counter=lambda: next(ticks))
    )

    async def execute(command):
        clients[-1].events.extend([{"load_ms": 100}, {"load_ms": 250}])
        return SimpleNamespace(
            outcome="success",
            answer="answer",
            error=None,
            embedding_telemetry=SimpleNamespace(latency_ms=100),
            generation_telemetry=SimpleNamespace(latency_ms=500, completion_tokens=20),
        )

    container.answer_question.execute.side_effect = execute
    result = await run_generation(args)
    assert [q["latency_ms"] for q in result["queries"]] == [650, 650]
    assert all(q["excluded_model_loading_ms"] == 350 for q in result["queries"])
    assert len(result["model_calls"]) == 4


def test_answer_scoring_uses_one_best_reference_and_counts_repeated_tokens():
    assert score_answer("**Stuck-open!**", ["closed", "stuck open"])["exact_match"] == 1
    assert score_answer("تَسـرِيب الفاكيوم.", ["تسريب الفاكيوم"])["exact_match"] == 1
    assert score_answer("vacuum leak leak", ["vacuum leak"]) == {
        "exact_match": 0, "precision": 2 / 3, "recall": 1, "f1": 0.8
    }
    assert score_answer("stuck closed", ["stuck open"])["exact_match"] == 0
    assert score_answer("no vacuum leak", ["vacuum leak"])["exact_match"] == 0
    assert score_answer(None, ["vacuum leak"])["f1"] == 0


@pytest.mark.asyncio
async def test_scored_automotive_run_and_history(monkeypatch, tmp_path):
    from application.ports import PromptBundle
    from eval import dataset
    from eval.history import publish

    _, container, build, args = setup(monkeypatch, tmp_path)
    monkeypatch.setattr("eval.generation.load_dataset", dataset.load_dataset)
    args.dataset = Path(__file__).resolve().parents[3] / "eval/datasets/automotive"
    args.per_language = 2
    args.checkpoint = tmp_path / "checkpoint.json"
    responses = iter(["stuck open", "leak", "عالق مفتوحا", " "])

    async def execute(command):
        return SimpleNamespace(
            outcome="success", answer=next(responses), error=None, generation_telemetry=None
        )

    container.answer_question.prompt_builder = SimpleNamespace(
        build=lambda query, documents: PromptBundle("system", query)
    )
    container.answer_question.execute.side_effect = execute
    result = await run_generation(args)
    assert [q["query_id"] for q in result["queries"]] == [
        "en-thermostat-01", "en-lean-02", "ar-thermostat-01", "ar-lean-02"
    ]
    assert result["failures"] == 1
    assert result["metrics"]["all"]["exact_match"] == 0.5
    assert result["metrics"]["en"]["f1"] == pytest.approx(5 / 6)
    assert result["metrics"]["ar"]["f1"] == 0.5
    assert result["queries"][-1]["scores"]["recall"] == 0
    assert [c.args[0].text for c in container.answer_question.execute.call_args_list] == [
        q["question"] for q in result["queries"]
    ]
    path = tmp_path / "generation.json"
    path.write_text(json.dumps(result))
    output = tmp_path / "reports"
    run_id = publish([path], output)[0]
    for name in ("COMPARISON.md", f"{run_id}.md"):
        markdown = (output / name).read_text(encoding="utf-8")
        assert "0.833/0.500" in markdown
        assert "0.500/0.500" in markdown
    changed = json.loads(args.checkpoint.read_text(encoding="utf-8"))
    changed["policy"]["reference_sha256"] = "obsolete"
    args.checkpoint.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="checkpoint policy"):
        await run_generation(args)
    assert build.await_count == 2
