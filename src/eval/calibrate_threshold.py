"""Build a small retrieval-score snapshot for the answer refusal threshold."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from application.use_cases.search_project import SearchProjectCommand
from bootstrap.container import build_container
from eval.dataset import GoldSpan, RetrievalQuery, load_dataset
from eval.metrics import RetrievedEvidence, matches_gold_span
from helpers import Settings
from infrastructure.adapters import SqlAlchemyAssetRepository
from models.enums.AssetTypeEnums import AssetType


@dataclass(frozen=True)
class SnapshotQuery:
    id: str
    lang: str
    question: str
    gold: tuple[GoldSpan, ...] = ()


def _sample_evenly(items: list[SnapshotQuery], count: int) -> list[SnapshotQuery]:
    if len(items) <= count:
        return items
    if count == 1:
        return [items[len(items) // 2]]
    indices = {
        round(index * (len(items) - 1) / (count - 1))
        for index in range(count)
    }
    return [items[index] for index in sorted(indices)]


def _load_unanswerable(path: Path) -> list[SnapshotQuery]:
    queries = []
    seen_ids = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{path}:{line_number}: invalid JSON") from error
        if (
            not isinstance(record, dict)
            or not isinstance(record.get("id"), str)
            or not record["id"].strip()
            or record["id"] in seen_ids
            or record.get("lang") not in ("en", "ar")
            or not isinstance(record.get("question"), str)
            or not record["question"].strip()
        ):
            raise ValueError(f"{path}:{line_number}: invalid or duplicate query")
        seen_ids.add(record["id"])
        queries.append(
            SnapshotQuery(record["id"], record["lang"], record["question"])
        )
    if not queries:
        raise ValueError(f"{path}: no unanswerable questions")
    return queries


def _source_names(corpus: Path, assets) -> dict[str, str]:
    """Map sanitized stored asset names back to automotive corpus filenames."""
    source_names = {}
    existing_names = {asset.asset_name for asset in assets}
    for path in sorted(corpus.iterdir()):
        if not path.is_file():
            continue
        sanitized = re.sub(r"[^\w.]", "", path.name.strip())
        for stored_name in existing_names:
            if stored_name.endswith(f"_{sanitized}"):
                source_names[stored_name] = path.name
    return source_names


def _stored_basename(source: str) -> str:
    return str(source).replace("\\", "/").rsplit("/", 1)[-1]


def build_threshold_curve(results: list[dict]) -> dict:
    """Compare retained answerable evidence with correct unanswerable refusals."""
    answerable = [item for item in results if item["answerable"]]
    unanswerable = [item for item in results if not item["answerable"]]
    if not answerable or not unanswerable:
        raise ValueError("threshold calibration needs both query classes")
    observed_scores = [
        score
        for item in results
        for score in item["scores"]
    ]
    if not observed_scores:
        raise ValueError("threshold calibration received no retrieval scores")
    minimum = min(observed_scores)
    thresholds = [minimum - max(abs(minimum) * 1e-9, 1e-9)]
    thresholds.extend(sorted(set(observed_scores)))
    curve = []
    for threshold in thresholds:
        retained = sum(
            item["relevant_score"] is not None
            and item["relevant_score"] >= threshold
            for item in answerable
        ) / len(answerable)
        refused = sum(
            not item["scores"] or max(item["scores"]) < threshold
            for item in unanswerable
        ) / len(unanswerable)
        false_refusals = sum(
            not item["scores"] or max(item["scores"]) < threshold
            for item in answerable
        ) / len(answerable)
        curve.append({
            "threshold": threshold,
            "answerable_evidence_retained_rate": retained,
            "unanswerable_refusal_rate": refused,
            "answerable_false_refusal_rate": false_refusals,
            "balanced_score": (retained + refused) / 2,
        })
    selected = max(
        curve,
        key=lambda point: (point["balanced_score"], -point["threshold"]),
    )
    return {"selected_threshold": selected["threshold"], "curve": curve}


async def run_snapshot(args: argparse.Namespace) -> dict:
    dataset = Path(args.dataset)
    answerable_queries: list[RetrievalQuery] = load_dataset(
        dataset / "queries.jsonl"
    )
    unanswerable_queries = _load_unanswerable(dataset / "unanswerable.jsonl")
    selected = []
    for lang in ("en", "ar"):
        selected.extend(
            _sample_evenly(
                [
                    SnapshotQuery(query.id, query.lang, query.question, query.gold)
                    for query in answerable_queries
                    if query.lang == lang
                ],
                args.per_language,
            )
        )
        selected.extend(
            _sample_evenly(
                [query for query in unanswerable_queries if query.lang == lang],
                args.per_language,
            )
        )
    settings = Settings(_env_file=args.config)
    container = await build_container(settings)
    results = []
    try:
        asset_repository = SqlAlchemyAssetRepository(container.db_session_factory)
        assets = await asset_repository.get_project_assets(
            project_id=args.project_id,
            asset_type=AssetType.FILE.value,
        )
        source_names = _source_names(dataset / "corpus", assets)
        for number, query in enumerate(selected, 1):
            search = await container.search_project.execute(
                SearchProjectCommand(
                    project_id=args.project_id,
                    text=query.question,
                    limit=args.limit,
                )
            )
            if search.outcome != "success":
                results.append({
                    "id": query.id,
                    "lang": query.lang,
                    "answerable": bool(query.gold),
                    "scores": [],
                    "relevant_score": None,
                    "error": search.outcome,
                })
                continue
            scores = [float(document.score) for document in search.documents]
            relevant_scores = []
            for document in search.documents:
                source = str(document.metadata.get("source", "")).replace("\\", "/")
                stored_name = _stored_basename(source)
                source_name = source_names.get(stored_name, stored_name)
                evidence = RetrievedEvidence(source=source_name, text=document.text)
                if any(matches_gold_span(evidence, gold) for gold in query.gold):
                    relevant_scores.append(float(document.score))
            results.append({
                "id": query.id,
                "lang": query.lang,
                "answerable": bool(query.gold),
                "scores": scores,
                "relevant_score": max(relevant_scores) if relevant_scores else None,
                "error": None,
            })
            if number % 10 == 0 or number == len(selected):
                print(f"Threshold snapshot queries {number}/{len(selected)}", flush=True)
    finally:
        await container.close()
    calibration = build_threshold_curve(results)
    calibration_by_language = {
        lang: build_threshold_curve(
            [item for item in results if item["lang"] == lang]
        )
        for lang in ("en", "ar")
    }
    fingerprint = hashlib.sha256(
        (dataset / "queries.jsonl").read_bytes()
        + (dataset / "unanswerable.jsonl").read_bytes()
    ).hexdigest()
    return {
        "evaluated_at": datetime.now(UTC).isoformat(),
        "dataset": dataset.name,
        "dataset_sha256": fingerprint,
        "project_id": args.project_id,
        "embedding_model": settings.EMBEDDING_MODEL_ID,
        "distance_metric": settings.VECTOR_DB_DISTANCE_METRIC,
        "query_count": len(results),
        "answerable_count": sum(item["answerable"] for item in results),
        "unanswerable_count": sum(not item["answerable"] for item in results),
        "failures": sum(item["error"] is not None for item in results),
        "queries": results,
        "calibration_by_language": calibration_by_language,
        **calibration,
    }


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="eval/datasets/automotive")
    parser.add_argument("--config", required=True)
    parser.add_argument("--project-id", type=int, required=True)
    parser.add_argument("--per-language", type=int, default=5)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    if args.project_id <= 0 or args.per_language <= 0 or args.limit <= 0:
        parser.error("project-id, per-language and limit must be positive")
    report = asyncio.run(run_snapshot(args))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Threshold snapshot: {output}")
    print(f"Selected RETRIEVAL_MIN_SCORE: {report['selected_threshold']:.6f}")
    print("threshold,answerable_evidence_retained,unanswerable_refusal,false_refusal,balanced")
    for point in report["curve"]:
        print(
            f"{point['threshold']:.6f},"
            f"{point['answerable_evidence_retained_rate']:.3f},"
            f"{point['unanswerable_refusal_rate']:.3f},"
            f"{point['answerable_false_refusal_rate']:.3f},"
            f"{point['balanced_score']:.3f}"
        )


if __name__ == "__main__":
    main()
