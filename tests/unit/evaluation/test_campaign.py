import json
from argparse import Namespace
from pathlib import Path

import pytest

from eval import campaign


def test_grid_has_exactly_840_distinct_valid_setups():
    configs = campaign.grid()
    assert len(configs) == 840
    assert len({tuple(c.values()) for c in configs}) == 840
    assert {c["chunk_size"] for c in configs} == set(range(200, 1401, 200))
    assert {c["overlap_size"] for c in configs} == set(range(10, 101, 10))
    assert all(c["overlap_size"] < c["chunk_size"] for c in configs)


def test_worker_recovers_report_written_before_parent_interruption(
    monkeypatch, tmp_path
):
    expected = {"evaluation_type": "retrieval", "queries": []}
    (tmp_path / "completed.json").write_text(json.dumps(expected))
    monkeypatch.setattr(
        campaign.subprocess,
        "run",
        lambda *a, **k: pytest.fail("must not repeat worker"),
    )
    assert campaign.worker(["eval.run"], tmp_path) == expected


@pytest.mark.parametrize("generation_failures", [0, 1])
def test_resume_does_not_repeat_finished_workers_and_rejects_changed_config(
    monkeypatch, tmp_path, generation_failures
):
    from tests.unit.evaluation.test_history import report

    config = tmp_path / "config.env"
    config.write_text("configuration")
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    dataset = Path(__file__).resolve().parents[3] / "eval/datasets/automotive"
    queries = campaign.load_dataset(dataset / "queries.jsonl")
    references = campaign.load_references(dataset, queries)
    monkeypatch.setattr(campaign, "write_report", lambda *a: None)
    calls = []

    def worker(command, output):
        calls.append(command)
        result = report()
        result.update(
            evaluation_type="retrieval",
            dataset_sha256=campaign.validate_corpus(dataset, queries),
            queries=[{"query_id": q.id} for q in queries],
        )
        result["configuration"].update(
            project_id=90000, chunk_size=1000, overlap_size=20, page_size=4,
            timing_policy="wall_minus_ollama_load",
        )
        if command[0] == "eval.generation":
            result["evaluation_type"] = "generation"
            result["configuration"].update(campaign.scoring_policy(references))
            result["queries"] = [{"query_id": key, "scores": {"f1": 0}} for key in references]
            result["languages"] = {}
            result["failures"] = generation_failures
        return result

    monkeypatch.setattr(campaign, "worker", worker)
    args = Namespace(
        output_dir=tmp_path / "run",
        manifest=manifest,
        config=config,
        dataset=str(dataset),
        project_start=90000,
        max_output_tokens=2048,
        publish_dir=tmp_path / "published",
        stop_after=1,
    )
    if generation_failures:
        with pytest.raises(RuntimeError, match="Generation failed"):
            campaign.run(args)
        state = json.loads((tmp_path / "run/state.json").read_text())
        assert state["status"] == "failed"
        assert state["completed"] == []
        assert len(calls) == 2
        return
    campaign.run(args)
    campaign.run(args)
    assert len(calls) == 2
    assert "--exclude-model-loading" in calls[0]
    assert calls[1][calls[1].index("--en-samples") + 1] == "2"
    assert calls[1][calls[1].index("--ar-samples") + 1] == "2"
    state = json.loads((tmp_path / "run/state.json").read_text())
    assert len(state["completed"]) == 1
    config.write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        campaign.run(args)


def test_shutdown_fault_requires_saved_output(monkeypatch, tmp_path):
    def crash(command, check):
        raise campaign.subprocess.CalledProcessError(0xC0000005, command)

    monkeypatch.setattr(campaign.subprocess, "run", crash)
    with pytest.raises(campaign.subprocess.CalledProcessError):
        campaign.worker(["eval.run"], tmp_path)

    def save_then_crash(command, check):
        (tmp_path / "saved.json").write_text('{"queries": []}')
        crash(command, check)

    monkeypatch.setattr(campaign.subprocess, "run", save_then_crash)
    saved = campaign.worker(["eval.run"], tmp_path)
    with pytest.raises(ValueError, match="Incomplete"):
        campaign.validate_retrieval(saved, [], "hash", {}, 1)
