"""Run the offline retrieval evaluation against the real application use cases."""

from __future__ import annotations

import argparse
import asyncio
import mimetypes
import time
from dataclasses import dataclass
from pathlib import Path

from application.use_cases.index_project import IndexProjectCommand
from application.use_cases.ingest_file import IngestFileCommand
from application.use_cases.process_project import ProcessProjectCommand
from application.use_cases.search_project import SearchProjectCommand
from bootstrap.container import build_container
from eval.dataset import GoldSpan, load_dataset
from eval.metrics import RetrievedEvidence, evaluate_query
from eval.report import (
    EvaluationQueryResult,
    build_report,
    compare_report,
    write_report,
)
from helpers import Settings, get_settings
from infrastructure.adapters import SqlAlchemyAssetRepository
from models.enums.AssetTypeEnums import AssetType


@dataclass
class LocalUpload:
    filename: str
    content: bytes
    content_type: str
    position: int = 0

    @property
    def size(self) -> int:
        return len(self.content)

    async def read(self, size: int = -1) -> bytes:
        if size < 0:
            size = len(self.content) - self.position
        result = self.content[self.position:self.position + size]
        self.position += len(result)
        return result


async def run_evaluation(args: argparse.Namespace) -> dict:
    queries = load_dataset(Path(args.dataset) / "queries.jsonl")
    corpus_dir = Path(args.dataset) / "corpus"
    settings = Settings(_env_file=args.config) if args.config else get_settings()
    container = await build_container(settings)
    project_id = args.project_id
    try:
        asset_repository = SqlAlchemyAssetRepository(
            container.db_session_factory
        )
        existing_assets = await asset_repository.get_project_assets(
            project_id=project_id,
            asset_type=AssetType.FILE.value,
        )
        existing_names = {asset.asset_name for asset in existing_assets}
        for path in sorted(corpus_dir.iterdir()):
            if (
                not path.is_file()
                or any(name.endswith(f"_{path.name}") for name in existing_names)
            ):
                continue
            upload = LocalUpload(
                filename=path.name,
                content=path.read_bytes(),
                content_type=mimetypes.guess_type(path.name)[0] or "text/plain",
            )
            await container.ingest_file.execute(IngestFileCommand(project_id=project_id, file=upload))

        await container.process_project.execute(ProcessProjectCommand(
            project_id=project_id,
            chunk_size=args.chunk_size,
            overlap_size=args.overlap_size,
            do_reset=args.reset,
        ))
        indexing = await container.index_project.execute(IndexProjectCommand(
            project_id=project_id,
            page_size=args.page_size,
            do_reset=args.reset,
        ))

        results: list[EvaluationQueryResult] = []
        embedding_tokens = indexing.embedding_tokens
        for query in queries:
            started = time.perf_counter()
            failed = False
            error = None
            retrieved: list[RetrievedEvidence] = []
            try:
                result = await container.search_project.execute(SearchProjectCommand(
                    project_id=project_id,
                    text=query.question,
                    limit=args.limit,
                ))
                telemetry = result.telemetry
                embedding_tokens += (
                    telemetry.total_tokens or telemetry.prompt_tokens or 0
                )
                if result.outcome != "success":
                    failed = True
                    error = result.outcome
                else:
                    retrieved = [
                        RetrievedEvidence(
                            source=_source_name(document.metadata.get("source", ""), query.gold),
                            text=document.text,
                        )
                        for document in result.documents
                    ]
            except Exception as exc:  # noqa: BLE001
                # Provider, database, and vector errors count as misses.
                failed = True
                error = type(exc).__name__
            metrics = evaluate_query([] if failed else retrieved, query.gold, ks=tuple(args.k))
            results.append(EvaluationQueryResult(
                query_id=query.id,
                lang=query.lang,
                latency_ms=(time.perf_counter() - started) * 1000,
                failed=failed,
                error=error,
                metrics=metrics,
            ))
        return build_report(
            dataset=Path(args.dataset).name,
            model=settings.EMBEDDING_MODEL_ID or "unknown",
            queries=results,
            embedding_tokens=embedding_tokens,
            embedding_cost=(
                embedding_tokens / 1000 * args.embedding_cost_per_1k_tokens
                if embedding_tokens and args.embedding_cost_per_1k_tokens is not None
                else None
            ),
        )
    finally:
        await container.close()


def _source_name(source: str, gold: tuple[GoldSpan, ...]) -> str:
    for item in gold:
        if source.endswith(item.source) or Path(source).name.endswith(item.source):
            return item.source
    return Path(source).name


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--config")
    parser.add_argument(
        "--k",
        default="1,3,5,10",
        type=lambda value: [int(item) for item in value.split(",")],
    )
    parser.add_argument("--limit", default=10, type=int)
    parser.add_argument("--page-size", default=10, type=int)
    parser.add_argument("--chunk-size", default=1000, type=int)
    parser.add_argument("--overlap-size", default=100, type=int)
    parser.add_argument("--project-id", default=7800, type=int)
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--output-dir", default="eval/results")
    parser.add_argument("--embedding-cost-per-1k-tokens", type=float)
    parser.add_argument("--compare")
    parser.add_argument("--max-recall5-drop", default=0.0, type=float)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report = asyncio.run(run_evaluation(args))
    stem = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    json_path, markdown_path = write_report(report, args.output_dir, stem)
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {markdown_path}")
    if args.compare:
        passed, message = compare_report(report, args.compare, args.max_recall5_drop)
        print(message)
        return 0 if passed else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
