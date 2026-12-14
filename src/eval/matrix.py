"""Run reproducible chunker comparisons in separate, initially empty projects."""

import argparse
import asyncio
import itertools
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from eval.report import compatible_retrieval, write_report
from eval.run import parse_args as evaluation_args
from eval.run import run_evaluation


def configurations(chunkers, sizes, overlaps, normalizations):
    """Reject invalid grids before any database operation."""
    result = []
    for size, overlap, normalization, chunker in itertools.product(
        sizes, overlaps, normalizations, chunkers
    ):
        if chunker not in ("default", "recursive") or normalization not in (
            "off",
            "basic",
            "aggressive",
        ):
            raise ValueError("Unknown chunker or normalization")
        if size <= 0 or not 0 <= overlap < size:
            raise ValueError(
                "Every overlap must be non-negative and smaller than every size"
            )
        item = {
            "chunker": chunker,
            "chunk_size": size,
            "overlap_size": overlap,
            "ar_normalize": normalization,
        }
        if item not in result:
            result.append(item)
    if not result:
        raise ValueError("Configuration grid is empty")
    return result


def summarize(reports):
    """Keep both languages and same-parameter default deltas visible."""
    rows = []
    for report in reports:
        config = report["configuration"]
        baseline = next(
            (
                candidate
                for candidate in reports
                if candidate["configuration"]["chunker"] == "default"
                and compatible_retrieval(candidate, report)
                and all(
                    candidate["configuration"][key] == config[key]
                    for key in ("chunk_size", "overlap_size", "ar_normalize")
                )
            ),
            None,
        )
        for lang in ("en", "ar"):
            metrics = report["metrics"].get(lang)
            if metrics is None:
                continue
            previous = baseline["metrics"][lang] if baseline else None
            rows.append(
                {
                    **config,
                    "model": report["model"],
                    "dataset_sha256": report.get("dataset_sha256"),
                    "language": lang,
                    **metrics,
                    **report["languages"][lang],
                    "delta_recall5": metrics["recall_at"]["5"]
                    - previous["recall_at"]["5"]
                    if previous
                    else None,
                    "delta_mrr10": metrics["mrr_at_10"] - previous["mrr_at_10"]
                    if previous
                    else None,
                }
            )
    return rows


def write_summary(reports, output):
    rows = summarize(reports)
    (output / "comparison.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    from eval.tables import retrieval_tables, sort_key

    records = sorted(
        [
            {"run_id": f"run-{index + 1:03d}", "report": report}
            for index, report in enumerate(reports)
        ],
        key=sort_key,
    )
    lines = ["# Chunker configuration comparison", "", *retrieval_tables(records)]
    (output / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


async def run_matrix(args):
    grid = configurations(args.chunkers, args.sizes, args.overlaps, args.normalizations)
    output = Path(args.output_dir) / datetime.now(UTC).strftime(
        "matrix-%Y%m%dT%H%M%S%fZ"
    )
    output.mkdir(parents=True)
    plan = [
        {**config, "project_id": args.project_start + index}
        for index, config in enumerate(grid)
    ]
    (output / "plan.json").write_text(
        json.dumps(plan, indent=2) + "\n", encoding="utf-8"
    )
    reports = []
    for index, config in enumerate(plan):
        command = [
            "--dataset",
            args.dataset,
            "--project-id",
            str(config["project_id"]),
            "--chunker",
            config["chunker"],
            "--ar-normalize",
            config["ar_normalize"],
            "--chunk-size",
            str(config["chunk_size"]),
            "--overlap-size",
            str(config["overlap_size"]),
            "--page-size",
            str(args.page_size),
            "--min-coverage",
            str(args.min_coverage),
            "--reset",
        ]
        if args.config:
            command += ["--config", args.config]
        parsed = evaluation_args(command)
        parsed.require_empty_project = True
        print(f"[{index + 1}/{len(plan)}] {config}", flush=True)
        try:
            if getattr(args, "isolate_processes", False):
                worker_output = output / f"worker-{index + 1:03d}"
                process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-u",
                    "-m",
                    "eval.run",
                    *command,
                    "--require-empty-project",
                    "--output-dir",
                    str(worker_output),
                )
                code = await process.wait()
                if code:
                    raise RuntimeError(f"Evaluation worker exited with code {code}")
                candidates = list(worker_output.glob("*.json"))
                if len(candidates) != 1:
                    raise RuntimeError("Worker did not produce exactly one report")
                report = json.loads(candidates[0].read_text(encoding="utf-8"))
            else:
                report = await run_evaluation(parsed)
        except Exception as exc:
            (output / "failure.json").write_text(
                json.dumps({"configuration": config, "error_type": type(exc).__name__}),
                encoding="utf-8",
            )
            raise
        write_report(report, output, f"run-{index + 1:03d}")
        reports.append(report)
        write_summary(reports, output)
        if getattr(args, "publish_dir", None):
            from eval.history import publish

            publish(
                [output / f"run-{index + 1:03d}.json"],
                args.publish_dir,
                label="Automotive chunker matrix",
                manifest=json.loads(Path(args.manifest).read_text(encoding="utf-8"))
                if getattr(args, "manifest", None)
                else None,
            )
    print(f"Comparison: {output / 'comparison.md'}")
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="eval/datasets/automotive")
    parser.add_argument("--config")
    parser.add_argument(
        "--chunkers",
        nargs="+",
        choices=["default", "recursive"],
        default=["default", "recursive"],
    )
    parser.add_argument("--sizes", nargs="+", type=int, default=[400, 800, 1200])
    parser.add_argument("--overlaps", nargs="+", type=int, default=[0, 80])
    parser.add_argument(
        "--normalizations",
        nargs="+",
        choices=["off", "basic", "aggressive"],
        default=["off", "basic"],
    )
    parser.add_argument("--project-start", type=int, default=80000)
    parser.add_argument("--page-size", type=int, default=10)
    parser.add_argument("--min-coverage", type=float, default=0.5)
    parser.add_argument("--output-dir", default="eval/results")
    parser.add_argument(
        "--manifest", help="Model/environment manifest copied into each published run"
    )
    parser.add_argument(
        "--isolate-processes",
        action="store_true",
        help="Release all worker memory between configurations",
    )
    parser.add_argument(
        "--publish-dir",
        help="Publish each completed run into the persistent global comparison",
    )
    args = parser.parse_args()
    asyncio.run(run_matrix(args))


if __name__ == "__main__":
    main()
