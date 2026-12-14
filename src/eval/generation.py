"""Measure localized AnswerQuestion calls on an already indexed evaluation project."""

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime
from pathlib import Path

from application.use_cases.answer_question import AnswerQuestionCommand
from bootstrap.container import build_container
from eval.answer_scoring import (
    ShortAnswerPrompt,
    average_scores,
    load_references,
    score_answer,
    scoring_policy,
)
from eval.dataset import load_dataset, validate_corpus
from eval.report import _percentile, latency_summary
from eval.timing import PipelineTiming
from helpers import Settings

PROMPT_POLICY = "localized-rag-source-metadata-v2"


def summarize_queries(queries):
    languages = {}
    for lang in ("en", "ar"):
        items = [item for item in queries if item["lang"] == lang]
        if not items:
            continue
        generation = sorted(
            item["generation_latency_ms"]
            for item in items
            if item["generation_latency_ms"] is not None
        )
        elapsed = sorted(item["latency_ms"] for item in items)
        languages[lang] = {
            "query_count": len(items),
            "failures": sum(item["failed"] for item in items),
            "nonempty_answers": sum(
                bool(item["answer"] and item["answer"].strip()) for item in items
            ),
            "latency_ms": {
                key: _percentile(elapsed, fraction)
                for key, fraction in (("p50", 0.5), ("p95", 0.95))
            },
            "generation_latency_ms": {
                key: _percentile(generation, fraction) if generation else None
                for key, fraction in (("p50", 0.5), ("p95", 0.95))
            },
            "generation_timed_count": len(generation),
            "embedding_latency_ms": latency_summary(
                [item.get("embedding_latency_ms") for item in items]
            ),
            "vector_retrieval_latency_ms": latency_summary(
                [item.get("vector_retrieval_latency_ms") for item in items]
            ),
        }
    return languages


def select_samples(args, queries):
    references = {}
    if (Path(args.dataset) / "generation.json").is_file():
        references = load_references(args.dataset, queries)
        by_id = {q.id: q for q in queries}
        queries = [by_id[key] for key in references]
    selected = {}
    for lang in ("en", "ar"):
        count = getattr(args, f"{lang}_samples", None) or args.per_language
        selected[lang] = [q for q in queries if q.lang == lang][:count]
    return selected, references


async def run_generation(args):
    baseline = json.loads(Path(args.retrieval_report).read_text(encoding="utf-8"))
    if (
        baseline.get("invalidated")
        or baseline.get("status") == "invalidated"
        or baseline.get("evaluation_type", "retrieval") != "retrieval"
    ):
        raise ValueError("A valid retrieval report is required")
    queries = load_dataset(Path(args.dataset) / "queries.jsonl")
    fingerprint = validate_corpus(args.dataset, queries)
    samples, references = select_samples(args, queries)
    policy = scoring_policy(references) if references else {}
    if references:
        policy["sample_ids"] = [q.id for group in samples.values() for q in group]
    settings = Settings(_env_file=args.config)
    config = baseline["configuration"]
    if (
        fingerprint != baseline["dataset_sha256"]
        or settings.EMBEDDING_MODEL_ID != baseline["model"]
        or settings.EMBEDDING_MODEL_SIZE != config["embedding_dimensions"]
        or settings.EMBEDDING_BACKEND != config["embedding_backend"]
    ):
        raise ValueError(
            "Generation must use the indexed retrieval dataset and embedding model/dimensions/backend"
        )
    settings.AR_NORMALIZE = config["ar_normalize"]
    if getattr(args, "max_output_tokens", None):
        settings.DEAFAULT_MAX_OUTPUT_TOKENS = args.max_output_tokens
    results = []
    checkpoint = Path(args.checkpoint) if getattr(args, "checkpoint", None) else None
    checkpoint_policy = {
        **policy,
        "prompt_policy": PROMPT_POLICY,
        "retrieval_report": baseline,
        "generation_model": settings.GENERATION_MODEL_ID,
        "max_output_tokens": settings.DEAFAULT_MAX_OUTPUT_TOKENS,
        "temperature": settings.GENERATION_DEFAULT_TEMPERATURE,
        "en_samples": getattr(args, "en_samples", None),
        "ar_samples": getattr(args, "ar_samples", None),
        "per_language": args.per_language,
        "limit": args.limit,
        "no_think": getattr(args, "no_think", False),
    }
    if checkpoint and checkpoint.exists():
        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
        if saved["policy"] != checkpoint_policy:
            raise ValueError("Generation checkpoint policy changed")
        results = saved["queries"]
    model_calls = []
    if checkpoint and checkpoint.exists():
        model_calls = saved.get("model_calls", [])
    for lang in ("en", "ar"):
        if not samples[lang]:
            continue
        localized = settings.model_copy(deep=True)
        localized.PRIMARY_LANG = lang
        container = await build_container(localized)
        native = None
        try:
            if references:
                container.answer_question.prompt_builder = ShortAnswerPrompt(
                    container.answer_question.prompt_builder, lang
                )
            if config.get("timing_policy") == "wall_minus_ollama_load":
                from eval.ollama import install

                native = install(container, localized)
            timing = PipelineTiming()
            timing.instrument_search(container.answer_question.search_project)
            timing.language = lang
            for query in samples[lang]:
                if any(item["query_id"] == query.id for item in results):
                    continue
                load_start = native.loading_ms() if native else 0
                model_call_start = len(native.events) if native else 0
                timing_start = len(timing.events)
                started = time.perf_counter()
                answer = None
                generation_ms = None
                embedding_ms = None
                error = None
                tokens = None
                outcome = "exception"
                try:
                    result = await container.answer_question.execute(
                        AnswerQuestionCommand(
                            project_id=config["project_id"],
                            text=query.question
                            + (
                                "\n/no_think"
                                if getattr(args, "no_think", False)
                                else ""
                            ),
                            limit=args.limit,
                        )
                    )
                    outcome, answer = result.outcome, result.answer
                    embedding_ms = getattr(
                        getattr(result, "embedding_telemetry", None), "latency_ms", None
                    )
                    telemetry = result.generation_telemetry
                    if telemetry:
                        generation_ms = telemetry.latency_ms
                        tokens = telemetry.completion_tokens
                    error = result.error
                except Exception as exc:  # noqa: BLE001 -- count provider failures
                    error = type(exc).__name__
                results.append(
                    {
                        "query_id": query.id,
                        "lang": lang,
                        "question": query.question,
                        "answer": answer,
                        "outcome": outcome,
                        "error": error,
                        "failed": outcome != "success"
                        or not bool(answer and answer.strip()),
                        "latency_ms": max(
                            0,
                            (time.perf_counter() - started) * 1000
                            - ((native.loading_ms() if native else 0) - load_start),
                        ),
                        "excluded_model_loading_ms": (
                            native.loading_ms() if native else 0
                        )
                        - load_start,
                        "generation_latency_ms": generation_ms,
                        "embedding_latency_ms": embedding_ms,
                        "vector_retrieval_latency_ms": timing.elapsed(
                            "vector_retrieval", timing_start
                        ),
                        "completion_tokens": tokens,
                        "output_budget_reached": tokens is not None
                        and tokens >= settings.DEAFAULT_MAX_OUTPUT_TOKENS,
                    }
                )
                if references:
                    item = results[-1]
                    item["references"] = references[query.id]
                    item["scores"] = score_answer(
                        None if item["failed"] else answer, item["references"]
                    )
                if native:
                    model_calls.extend(native.events[model_call_start:])
                if checkpoint:
                    from eval.campaign import atomic_json

                    atomic_json(
                        checkpoint,
                        {
                            "policy": checkpoint_policy,
                            "queries": results,
                            "model_calls": model_calls,
                        },
                    )
                print(
                    f"Generation {lang} {query.id}: {outcome}; operational_failure={results[-1]['failed']}; {results[-1]['latency_ms']:.2f}ms",
                    flush=True,
                )
        finally:
            if native:
                await native.close()
            await container.close()
    metrics = {}
    if references:
        metrics["all"] = average_scores(results)
        for lang in ("en", "ar"):
            items = [item for item in results if item["lang"] == lang]
            if items:
                metrics[lang] = average_scores(items)
    return {
        "evaluation_type": "generation",
        "evaluated_at": datetime.now(UTC).isoformat(),
        "dataset": Path(args.dataset).name,
        "dataset_sha256": fingerprint,
        "model": settings.GENERATION_MODEL_ID,
        "configuration": {
            **config,
            **policy,
            "embedding_model": settings.EMBEDDING_MODEL_ID,
            "generation_backend": settings.GENERATION_BACKEND,
            "max_output_tokens": settings.DEAFAULT_MAX_OUTPUT_TOKENS,
            "temperature": settings.GENERATION_DEFAULT_TEMPERATURE,
            "retrieval_limit": args.limit,
            "sample_policy": "fixed reference IDs" if references else "first N queries per language",
            "per_language": args.per_language,
            "en_samples": len(samples["en"]),
            "ar_samples": len(samples["ar"]),
            "thinking_policy": "query suffix /no_think"
            if getattr(args, "no_think", False)
            else "provider default",
            "prompt_language": "matches query language",
            "prompt_policy": PROMPT_POLICY,
        },
        "query_count": len(results),
        "failures": sum(item["failed"] for item in results),
        "languages": summarize_queries(results),
        "queries": results,
        "model_calls": model_calls,
        "metrics": metrics,
        "quality_review": "normalized exact match and token overlap against accepted answers"
        if references else "unscored dataset without generation references",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="eval/datasets/automotive")
    parser.add_argument("--config", required=True)
    parser.add_argument("--retrieval-report", required=True)
    parser.add_argument("--per-language", type=int, default=2)
    parser.add_argument("--en-samples", type=int)
    parser.add_argument("--ar-samples", type=int)
    parser.add_argument("--max-output-tokens", type=int)
    parser.add_argument("--checkpoint")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument(
        "--no-think",
        action="store_true",
        help="Append Qwen3 /no_think to the question; recorded as a distinct prompt policy",
    )
    parser.add_argument("--output-dir", default="eval/results")
    args = parser.parse_args()
    if (
        args.per_language <= 0
        or args.limit <= 0
        or any(
            value is not None and value <= 0
            for value in (args.en_samples, args.ar_samples, args.max_output_tokens)
        )
    ):
        parser.error("per-language and limit must be positive")
    report = asyncio.run(run_generation(args))
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    path = output / datetime.now(UTC).strftime("generation-%Y%m%dT%H%M%S%fZ.json")
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Generation report: {path}")


if __name__ == "__main__":
    main()
