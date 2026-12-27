"""Publish immutable measured runs and rebuild the global Markdown comparison."""

import argparse
import hashlib
import json
from pathlib import Path

from eval.report import compatible_retrieval, render_markdown


def publish(paths, output="eval/benchmarks", *, label="", manifest=None):
    """Content-addressed reports make repeated imports safe without losing old runs."""
    output = Path(output)
    records = []
    for path in paths:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
        if report.get("invalidated") or report.get("status") == "invalidated":
            raise ValueError(f"Invalidated report: {path}")
        kind = report.get("evaluation_type", "retrieval")
        required = {"model", "configuration", "dataset_sha256", "languages", "queries"}
        if kind == "retrieval":
            required |= {"metrics", "processing", "indexing"}
        elif kind != "generation":
            raise ValueError(f"Unknown evaluation type: {kind}")
        if not required <= report.keys():
            raise ValueError(f"Not a complete evaluation report: {path}")
        encoded = json.dumps(report, ensure_ascii=False, sort_keys=True).encode("utf-8")
        run_id = hashlib.sha256(encoded).hexdigest()[:16]
        records.append(
            (
                run_id,
                {
                    "run_id": run_id,
                    "label": label,
                    "source": Path(path).name,
                    "model_manifest": manifest,
                    "report": report,
                },
            )
        )
    output.mkdir(parents=True, exist_ok=True)
    for run_id, record in records:
        target = output / f"{run_id}.json"
        if not target.exists():
            temporary = target.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(record, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            temporary.replace(target)
        if record["report"].get("evaluation_type", "retrieval") == "retrieval":
            (output / f"{run_id}.md").write_text(
                render_markdown(record["report"]), encoding="utf-8"
            )
        else:
            (output / f"{run_id}.md").write_text(
                render_generation(record["report"], run_id), encoding="utf-8"
            )
    rebuild(output)
    return [run_id for run_id, _ in records]


def render_generation(report, run_id):
    from eval.tables import generation_tables

    return "\n".join(
        [
            "# Generation evaluation",
            "",
            f"Model: `{report['model']}`",
            "",
            *generation_tables([{"run_id": run_id, "report": report}]),
        ]
    )


def rebuild(output):
    from eval.tables import generation_tables, pair, retrieval_tables, sort_key, table

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    records = sorted(
        [
            json.loads(path.read_text(encoding="utf-8"))
            for path in output.glob("*.json")
        ],
        key=sort_key,
    )
    retrieval = [
        r
        for r in records
        if r["report"].get("evaluation_type", "retrieval") == "retrieval"
    ]
    generations = [
        r for r in records if r["report"].get("evaluation_type") == "generation"
    ]
    lines = [
        "# Global evaluation comparison",
        "",
        "All durations are milliseconds (2 decimal places); quality scores and deltas use 3 decimal places. Raw JSON retains full precision. Paired cells are EN/AR, one row per run. Ordered by chunk size, overlap, embedding batch size, normalization (off/basic/aggressive), then default/recursive. Missing values are n/a, never zero.",
        "",
        "With wall_minus_ollama_load, model latency equals client wall time minus Ollama load_duration. Raw values remain in model_calls. Generation scores measure agreement with short reference answers.",
        "",
        "## Setups",
        "",
    ]
    rows = []
    for record in records:
        r = record["report"]
        c = r["configuration"]
        kind = r.get("evaluation_type", "retrieval")
        rows.append(
            [
                f"[{record['run_id']}]({record['run_id']}.json)",
                record["label"],
                kind,
                r["model"] if kind == "retrieval" else c.get("embedding_model", "n/a"),
                r["model"] if kind == "generation" else "not exercised",
                c.get("embedding_dimensions", "n/a"),
                c.get("chunker", "n/a"),
                c.get("chunk_size", "n/a"),
                c.get("overlap_size", "n/a"),
                c.get("page_size", "n/a"),
                c.get("ar_normalize", "n/a"),
                c.get("timing_policy", "wall"),
                r["dataset_sha256"],
            ]
        )
    lines += table(
        [
            "Run",
            "Label",
            "Type",
            "Embedding model",
            "Generation model",
            "Dimensions",
            "Chunker",
            "Size",
            "Overlap",
            "Batch size",
            "Normalize",
            "Timing policy",
            "Dataset SHA256",
        ],
        rows,
    )
    lines += retrieval_tables(retrieval) + generation_tables(generations)
    lines += [
        "## Matched recursive versus default",
        "",
        "Same size, overlap, batch size, normalization, model/manifest, dataset and timing policy. Deltas are absolute score differences.",
        "",
    ]
    rows = []
    for record in retrieval:
        r = record["report"]
        c = r["configuration"]
        if c.get("chunker") != "recursive":
            continue
        candidates = [
            b
            for b in retrieval
            if b["report"]["configuration"].get("chunker") == "default"
            and compatible_retrieval(r, b["report"])
            and b.get("model_manifest") == record.get("model_manifest")
            and all(
                c.get(k) == b["report"]["configuration"].get(k)
                for k in (
                    "chunk_size",
                    "overlap_size",
                    "page_size",
                    "ar_normalize",
                    "timing_policy",
                )
            )
        ]
        if not candidates:
            continue
        baseline = max(candidates, key=lambda b: b["report"].get("evaluated_at", ""))[
            "report"
        ]
        rows.append(
            [
                record["run_id"],
                pair(
                    r,
                    lambda r, l, baseline=baseline: (
                        r["metrics"][l]["recall_at"]["5"]
                        - baseline["metrics"][l]["recall_at"]["5"]
                    ),
                    3,
                ),
                pair(
                    r,
                    lambda r, l, baseline=baseline: (
                        r["metrics"][l]["mrr_at_10"]
                        - baseline["metrics"][l]["mrr_at_10"]
                    ),
                    3,
                ),
            ]
        )
    lines += table(
        ["Recursive run", "Delta R@5<br>en/ar", "Delta MRR@10<br>en/ar"], rows
    )
    target = output / "COMPARISON.md"
    temporary = target.with_suffix(".tmp")
    temporary.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
    temporary.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--output-dir", default="eval/benchmarks")
    parser.add_argument("--label", default="")
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    manifest = (
        json.loads(args.manifest.read_text(encoding="utf-8")) if args.manifest else None
    )
    print(
        "Published:",
        ", ".join(
            publish(args.reports, args.output_dir, label=args.label, manifest=manifest)
        ),
    )


if __name__ == "__main__":
    main()
