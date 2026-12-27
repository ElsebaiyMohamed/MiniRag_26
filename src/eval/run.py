"""Run the offline retrieval evaluation against the real application use cases."""

from __future__ import annotations

import argparse
import asyncio
import mimetypes
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from application.use_cases.index_project import IndexProjectCommand
from application.use_cases.ingest_file import IngestFileCommand
from application.use_cases.process_project import ProcessProjectCommand
from application.use_cases.search_project import SearchProjectCommand
from bootstrap.container import build_container
from eval.dataset import GoldSpan, load_dataset, validate_corpus
from eval.metrics import RetrievedEvidence, evaluate_query
from eval.report import (
    EvaluationQueryResult,
    build_report,
    compare_report,
    write_report,
)
from eval.timing import PipelineTiming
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
        result = self.content[self.position : self.position + size]
        self.position += len(result)
        return result


async def run_evaluation(args: argparse.Namespace) -> dict:
    queries = load_dataset(Path(args.dataset) / "queries.jsonl")
    fingerprint = validate_corpus(args.dataset, queries)
    corpus_dir = Path(args.dataset) / "corpus"
    sanitized_sources = [
        re.sub(r"[^\w.]", "", path.name.strip())
        for path in corpus_dir.iterdir()
        if path.is_file()
    ]
    if len(sanitized_sources) != len(set(sanitized_sources)):
        raise ValueError("Corpus filenames collide after upload sanitization")
    settings = (
        Settings(_env_file=args.config)
        if args.config
        else get_settings().model_copy(deep=True)
    )
    if args.chunker is not None:
        settings.CHUNKER = args.chunker
    if args.ar_normalize is not None:
        settings.AR_NORMALIZE = args.ar_normalize
    container = await build_container(settings)
    native = None
    project_id = args.project_id
    try:
        if getattr(args, "exclude_model_loading", False):
            from eval.ollama import install

            native = install(container, settings)
        asset_repository = SqlAlchemyAssetRepository(container.db_session_factory)
        existing_assets = await asset_repository.get_project_assets(
            project_id=project_id,
            asset_type=AssetType.FILE.value,
        )
        existing_names = {asset.asset_name for asset in existing_assets}
        source_names = {}
        if existing_assets and getattr(args, "require_empty_project", False):
            raise ValueError(
                f"Evaluation project {project_id} is occupied; choose a new project ID range"
            )
        for path in sorted(corpus_dir.iterdir()):
            if not path.is_file():
                continue
            sanitized = re.sub(r"[^\w.]", "", path.name.strip())
            stored_names = [
                name for name in existing_names if name.endswith(f"_{sanitized}")
            ]
            if stored_names:
                for name in stored_names:
                    source_names[name] = path.name
                continue
            upload = LocalUpload(
                filename=path.name,
                content=path.read_bytes(),
                content_type=mimetypes.guess_type(path.name)[0] or "text/plain",
            )
            uploaded = await container.ingest_file.execute(
                IngestFileCommand(project_id=project_id, file=upload)
            )
            source_names[uploaded.file_id] = path.name

        languages_by_source = {}
        for query in queries:
            for gold in query.gold:
                languages_by_source.setdefault(gold.source, set()).add(query.lang)
        timing = PipelineTiming()
        if native:
            timing.loading_ms = native.loading_ms
        source_languages = {
            stored: next(iter(languages_by_source[source]))
            if len(languages_by_source.get(source, set())) == 1
            else "unknown"
            for stored, source in source_names.items()
        }
        timing.instrument_processing(
            container.process_project.process_asset, source_languages
        )
        timing.instrument_indexing(container.index_project, source_languages)
        timing.instrument_search(container.search_project)
        processing_started = time.perf_counter()
        processing = await container.process_project.execute(
            ProcessProjectCommand(
                project_id=project_id,
                chunker=settings.CHUNKER,
                chunk_size=args.chunk_size,
                overlap_size=args.overlap_size,
                do_reset=args.reset,
            )
        )
        processing_ms = (time.perf_counter() - processing_started) * 1000
        print(
            f"Processed {processing.no_files_success}/{processing.no_files_proceeds} files; {processing.no_records_added} chunks in {processing_ms:.1f}ms",
            flush=True,
        )
        if (
            processing.no_files_success != processing.no_files_proceeds
            or processing.outcome not in ("processed", "already_processed")
        ):
            raise RuntimeError(
                "Evaluation processing incomplete; no retrieval score produced"
            )
        indexing_started = time.perf_counter()
        indexing = await container.index_project.execute(
            IndexProjectCommand(
                project_id=project_id,
                page_size=args.page_size,
                do_reset=args.reset,
            )
        )
        indexing_wall_ms = (time.perf_counter() - indexing_started) * 1000
        indexing_loading_ms = native.loading_ms() if native else 0
        indexing_ms = max(0, indexing_wall_ms - indexing_loading_ms)
        print(f"Indexing {indexing.outcome} in {indexing_ms:.1f}ms", flush=True)
        if (
            indexing.outcome != "success"
            or indexing.call_status.get("file_failed", 0)
            or indexing.call_status.get("chunk_failed", 0)
        ):
            raise RuntimeError(f"Evaluation indexing incomplete: {indexing.outcome}")

        results: list[EvaluationQueryResult] = []
        embedding_tokens = indexing.embedding_tokens
        for query_number, query in enumerate(queries, 1):
            load_start = native.loading_ms() if native else 0
            timing.language = query.lang
            timing_start = len(timing.events)
            started = time.perf_counter()
            failed = False
            error = None
            embedding_latency_ms = None
            retrieved: list[RetrievedEvidence] = []
            try:
                result = await container.search_project.execute(
                    SearchProjectCommand(
                        project_id=project_id,
                        text=query.question,
                        limit=args.limit,
                    )
                )
                telemetry = result.telemetry
                embedding_latency_ms = getattr(telemetry, "latency_ms", None)
                embedding_tokens += (
                    telemetry.total_tokens or telemetry.prompt_tokens or 0
                )
                if result.outcome != "success":
                    failed = True
                    error = result.outcome
                else:
                    retrieved = [
                        RetrievedEvidence(
                            source=source_names.get(
                                _stored_basename(document.metadata.get("source", "")),
                                _source_name(
                                    document.metadata.get("source", ""), query.gold
                                ),
                            ),
                            text=document.text,
                        )
                        for document in result.documents
                    ]
            except Exception as exc:  # noqa: BLE001
                # Provider, database, and vector errors count as misses.
                failed = True
                error = type(exc).__name__
            metrics = evaluate_query(
                [] if failed else retrieved,
                query.gold,
                ks=tuple(args.k),
                min_coverage=args.min_coverage,
            )
            results.append(
                EvaluationQueryResult(
                    query_id=query.id,
                    lang=query.lang,
                    latency_ms=max(
                        0,
                        (time.perf_counter() - started) * 1000
                        - ((native.loading_ms() if native else 0) - load_start),
                    ),
                    failed=failed,
                    error=error,
                    metrics=metrics,
                    embedding_latency_ms=embedding_latency_ms,
                    vector_retrieval_latency_ms=timing.elapsed(
                        "vector_retrieval", timing_start
                    ),
                )
            )
            if query_number % 20 == 0 or query_number == len(queries):
                print(
                    f"Queries {query_number}/{len(queries)}; failures={sum(item.failed for item in results)}",
                    flush=True,
                )
        report = build_report(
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
        report["configuration"] = {
            "chunker": settings.CHUNKER,
            "ar_normalize": settings.AR_NORMALIZE,
            "chunk_size": args.chunk_size,
            "overlap_size": args.overlap_size,
            "page_size": args.page_size,
            "limit": args.limit,
            "k": args.k,
            "min_coverage": args.min_coverage,
            "embedding_backend": settings.EMBEDDING_BACKEND,
            "embedding_dimensions": settings.EMBEDDING_MODEL_SIZE,
            "project_id": project_id,
            "timing_policy": "wall_minus_ollama_load" if native else "wall",
            "transport": "ollama_native" if native else "configured_provider",
        }
        report["dataset_sha256"] = fingerprint
        report["evaluated_at"] = datetime.now(UTC).isoformat()
        report["evaluation_type"] = "retrieval"
        report["processing"] = {
            "milliseconds": processing_ms,
            "chunks_added": processing.no_records_added,
        }
        report["indexing"] = {
            "milliseconds": indexing_ms,
            "outcome": indexing.outcome,
            "status": indexing.call_status,
        }
        report["indexing"]["excluded_model_loading_ms"] = indexing_loading_ms
        report["model_calls"] = native.events if native else []
        report["indexing"]["stages"] = timing.summary()
        report["timing_schema"] = "pipeline-ms-v2"
        return report
    finally:
        if native:
            await native.close()
        await container.close()


def _source_name(source: str, gold: tuple[GoldSpan, ...]) -> str:
    for item in gold:
        if source.endswith(item.source) or Path(source).name.endswith(item.source):
            return item.source
    return Path(source).name


def _stored_basename(source: str) -> str:
    """Metadata paths may have been produced on a different operating system."""
    return str(source).replace("\\", "/").rsplit("/", 1)[-1]


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--config")
    parser.add_argument("--chunker", choices=["default", "recursive"])
    parser.add_argument("--ar-normalize", choices=["off", "basic", "aggressive"])
    parser.add_argument("--min-coverage", default=0.5, type=float)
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
    parser.add_argument("--require-empty-project", action="store_true")
    parser.add_argument(
        "--exclude-model-loading",
        action="store_true",
        help="Use native Ollama timings to exclude model load_duration",
    )
    parser.add_argument("--output-dir", default="eval/results")
    parser.add_argument("--embedding-cost-per-1k-tokens", type=float)
    parser.add_argument("--compare")
    parser.add_argument("--max-recall5-drop", default=0.0, type=float)
    args = parser.parse_args(argv)
    if args.chunk_size <= 0 or not 0 <= args.overlap_size < args.chunk_size:
        parser.error("require chunk_size > 0 and 0 <= overlap_size < chunk_size")
    if not args.k or any(k <= 0 for k in args.k) or len(set(args.k)) != len(args.k):
        parser.error("k must contain distinct positive cutoffs")
    if args.limit < max(10, *args.k):
        parser.error("limit must cover all cutoffs and MRR@10")
    if args.page_size <= 0 or args.project_id <= 0 or not 0 < args.min_coverage <= 1:
        parser.error("invalid page size, project ID, or min coverage")
    return args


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
