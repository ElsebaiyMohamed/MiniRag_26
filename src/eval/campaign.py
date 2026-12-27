"""Resumable local benchmark campaign with isolated workers and atomic checkpoints."""

import argparse
import hashlib
import itertools
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from eval.answer_scoring import load_references, scoring_policy
from eval.dataset import load_dataset, validate_corpus
from eval.history import publish, rebuild
from eval.report import write_report


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def grid():
    return [
        {
            "chunk_size": size,
            "overlap_size": overlap,
            "page_size": batch,
            "ar_normalize": normalization,
            "chunker": chunker,
        }
        for size, overlap, batch, normalization, chunker in itertools.product(
            range(200, 1401, 200),
            range(10, 101, 10),
            (4, 8),
            ("off", "basic", "aggressive"),
            ("default", "recursive"),
        )
    ]


def worker(command, output):
    output.mkdir(parents=True, exist_ok=True)
    # Recover a report written just before the parent was interrupted.
    existing = list(output.glob("*.json"))
    if len(existing) == 1:
        return json.loads(existing[0].read_text(encoding="utf-8"))
    if existing:
        raise RuntimeError("Ambiguous worker reports")
    try:
        subprocess.run(
            [sys.executable, "-u", "-m", *command, "--output-dir", str(output)], check=True
        )
    except subprocess.CalledProcessError as exc:
        # Windows can fault during interpreter shutdown after the report is closed.
        if exc.returncode != 0xC0000005 or not any(output.glob("*.json")):
            raise
        print(f"Worker exited with {exc.returncode} after writing output. Validating saved report.", flush=True)
    candidates = list(output.glob("*.json"))
    if len(candidates) != 1:
        raise RuntimeError("Worker must produce exactly one report")
    return json.loads(candidates[0].read_text(encoding="utf-8"))


def validate_retrieval(report, queries, fingerprint, config, project_id):
    expected = {**config, "project_id": project_id, "timing_policy": "wall_minus_ollama_load"}
    if (
        report.get("evaluation_type") != "retrieval"
        or report.get("dataset_sha256") != fingerprint
        or any(report["configuration"].get(k) != v for k, v in expected.items())
        or [item["query_id"] for item in report["queries"]] != [q.id for q in queries]
        or not report.get("indexing")
        or not report.get("processing")
        or not report.get("metrics")
    ):
        raise ValueError("Incomplete or mismatched retrieval report")


def run(args):
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    queries = load_dataset(Path(args.dataset) / "queries.jsonl")
    fingerprint = validate_corpus(args.dataset, queries)
    references = load_references(args.dataset, queries)
    counts = Counter(q.lang for q in queries if q.id in references)
    if counts != {"en": 2, "ar": 2}:
        raise ValueError("The campaign requires two reference questions per language")
    policy = scoring_policy(references)
    baseline = {
        "chunk_size": 1000,
        "overlap_size": 20,
        "page_size": 4,
        "ar_normalize": "off",
        "chunker": "default",
    }
    plan = [baseline, *[c for c in grid() if c != baseline]]
    identity = {
        "config_sha256": hashlib.sha256(Path(args.config).read_bytes()).hexdigest(),
        "dataset_sha256": fingerprint,
        "manifest": manifest,
        "setups": plan,
        "generation_samples": dict(counts),
        **policy,
        "max_output_tokens": args.max_output_tokens,
        "project_start": args.project_start,
        "timing_policy": "wall_minus_ollama_load",
    }
    state_path = output / "state.json"
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state["identity"] != identity:
            raise ValueError(
                "Campaign settings/dataset/models changed; use a new output directory"
            )
    else:
        state = {
            "identity": identity,
            "completed": [],
            "attempts": {},
            "status": "running",
        }
        atomic_json(state_path, state)
    for index, config in enumerate(plan):
        key = f"setup-{index:04d}"
        directory = output / key
        retrieval_path = directory / "retrieval.json"
        generation_path = directory / "generation.json"
        label = "Fresh baseline" if index == 0 else f"Campaign {index:04d}"
        try:
            if not retrieval_path.exists():
                attempt = state["attempts"].get(key, 0)
                if attempt and any((directory / f"retrieval-attempt-{attempt - 1}").glob("*.md")):
                    attempt -= 1
                project_id = args.project_start + index + attempt * 10000
                state["attempts"][key] = attempt + 1
                state.pop("error", None)
                state.update(status="running", current=key, phase="retrieval")
                atomic_json(state_path, state)
                print(
                    f"[{index + 1}/{len(plan)}] {label}: {config}; project={project_id}",
                    flush=True,
                )
                command = [
                    "eval.run",
                    "--dataset",
                    args.dataset,
                    "--config",
                    args.config,
                    "--project-id",
                    str(project_id),
                    "--reset",
                    "--require-empty-project",
                    "--exclude-model-loading",
                ]
                for flag, field in (
                    ("--chunker", "chunker"),
                    ("--chunk-size", "chunk_size"),
                    ("--overlap-size", "overlap_size"),
                    ("--page-size", "page_size"),
                    ("--ar-normalize", "ar_normalize"),
                ):
                    command += [flag, str(config[field])]
                report = worker(command, directory / f"retrieval-attempt-{attempt}")
                validate_retrieval(report, queries, fingerprint, config, project_id)
                atomic_json(retrieval_path, report)
            report = json.loads(retrieval_path.read_text(encoding="utf-8"))
            if index == 0:
                write_report(report, "eval", "baseline")
            publish([retrieval_path], args.publish_dir, label=label, manifest=manifest)
            if not generation_path.exists():
                state.update(status="running", current=key, phase="generation")
                atomic_json(state_path, state)
                generation_report = worker(
                    [
                        "eval.generation",
                        "--dataset",
                        args.dataset,
                        "--config",
                        args.config,
                        "--retrieval-report",
                        str(retrieval_path),
                        "--en-samples",
                        "2",
                        "--ar-samples",
                        "2",
                        "--max-output-tokens",
                        str(args.max_output_tokens),
                        "--checkpoint",
                        str(directory / "generation-checkpoint.json"),
                    ],
                    directory / "generation-worker",
                )
            else:
                generation_report = json.loads(generation_path.read_text(encoding="utf-8"))
            if (
                generation_report.get("evaluation_type") != "generation"
                or generation_report.get("dataset_sha256") != fingerprint
                or generation_report["configuration"].get("project_id") != report["configuration"]["project_id"]
                or any(generation_report["configuration"].get(k) != v for k, v in policy.items())
                or [q["query_id"] for q in generation_report["queries"]] != policy["sample_ids"]
                or any(not q.get("scores") for q in generation_report["queries"])
                or not {"all", "en", "ar"} <= generation_report.get("metrics", {}).keys()
            ):
                raise ValueError("Generation sample or scoring policy changed")
            if not generation_path.exists():
                atomic_json(generation_path, generation_report)
            publish([generation_path], args.publish_dir, label=label, manifest=manifest)
            if generation_report.get("failures", 0):
                raise RuntimeError(
                    "Generation failed; inspect the saved answers before resuming"
                )
            if key not in state["completed"]:
                state["completed"].append(key)
            state.update(
                status="running",
                completed_setups=len(state["completed"]),
                total_setups=len(plan),
            )
            atomic_json(state_path, state)
            if args.stop_after and len(state["completed"]) >= args.stop_after:
                state["status"] = "paused_after_requested_count"
                atomic_json(state_path, state)
                return
        except Exception as exc:
            state.update(status="failed", error=type(exc).__name__)
            atomic_json(state_path, state)
            raise
    state["status"] = "complete"
    atomic_json(state_path, state)
    rebuild(args.publish_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="eval/datasets/automotive")
    parser.add_argument("--config", required=True)
    parser.add_argument("--manifest", default="eval/ollama-model-manifest.json")
    parser.add_argument("--output-dir", default="eval/results/clean-campaign")
    parser.add_argument("--publish-dir", default="eval/benchmarks")
    parser.add_argument("--project-start", type=int, default=90000)
    parser.add_argument("--max-output-tokens", type=int, default=4096)
    parser.add_argument("--stop-after", type=int)
    args = parser.parse_args()
    if (
        args.project_start <= 0
        or args.max_output_tokens <= 0
        or (args.stop_after is not None and args.stop_after <= 0)
    ):
        parser.error("project, output budget and stop count must be positive")
    run(args)


if __name__ == "__main__":
    main()
