"""Ordered, paired EN/AR benchmark tables. Every duration is milliseconds."""

import json


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def number(value, digits=2):
    return "n/a" if value is None else f"{value:.{digits}f}"


def pair(report, get, digits=None):
    values = []
    for lang in ("en", "ar"):
        try:
            value = get(report, lang)
        except (KeyError, TypeError):
            value = None
        values.append(
            str(value)
            if digits is None and value is not None
            else number(value, digits or 0)
        )
    return "/".join(values)


def table(headers, rows):
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(cell(value) for value in row) + " |" for row in rows),
        "",
    ]


def sort_key(record):
    c = record["report"]["configuration"]
    return (
        c.get("chunk_size", 0),
        c.get("overlap_size", 0),
        c.get("page_size", 0),
        {"off": 0, "basic": 1, "aggressive": 2}.get(c.get("ar_normalize"), 3),
        {"default": 0, "recursive": 1}.get(c.get("chunker"), 2),
        record["report"].get("evaluated_at", ""),
        record["run_id"],
    )


def retrieval_tables(records):
    paired = lambda name: f"{name}<br>en/ar"
    rows = []
    for record in records:
        r = record["report"]
        rows.append(
            [
                record["run_id"],
                pair(r, lambda r, l: r["languages"][l]["query_count"]),
                pair(r, lambda r, l: r["languages"][l]["failures"]),
                *(
                    pair(r, lambda r, l, k=k: r["metrics"][l]["recall_at"][str(k)], 3)
                    for k in (1, 3, 5, 10)
                ),
                pair(r, lambda r, l: r["metrics"][l]["mrr_at_10"], 3),
            ]
        )
    lines = ["## Retrieval by language", ""] + table(
        [
            "Run",
            paired("Queries"),
            paired("Failures"),
            *(paired(f"R@{k}") for k in (1, 3, 5, 10)),
            paired("MRR@10"),
        ],
        rows,
    )
    lines += [
        "## Query latency (ms)",
        "",
        "Each cell is EN/AR. Search includes embedding, database retrieval, orchestration and scoring. Direct database timing includes round trips and result mapping, not only server execution. Percentiles cannot be subtracted to estimate stages.",
        "",
    ]
    rows = []
    for record in records:
        r = record["report"]
        rows.append(
            [
                record["run_id"],
                *(
                    pair(r, lambda r, l, key=key, p=p: r["languages"][l][key][p], 2)
                    for key in (
                        "embedding_latency_ms",
                        "vector_retrieval_latency_ms",
                        "latency_ms",
                    )
                    for p in ("p50", "p95")
                ),
            ]
        )
    lines += table(
        [
            "Run",
            *(
                paired(f"{label} {p} ms")
                for label in ("Embedding", "Vector retrieval", "Search")
                for p in ("p50", "p95")
            ),
        ],
        rows,
    )
    lines += [
        "## Loading, chunking and indexing (ms)",
        "",
        "Language totals sum measured calls. Load/chunk are per file; document embedding and vector insertion are per batch. Full processing/indexing are wall times and also include persistence, chunk reads and status updates. Shared collection/cleanup costs are not duplicated across languages. Exact-search runs do not build an HNSW index.",
        "",
    ]
    rows = []
    for record in records:
        r = record["report"]
        stages = r.get("indexing", {}).get("stages", {})
        rows.append(
            [
                record["run_id"],
                r.get("processing", {}).get("chunks_added", "n/a"),
                *(
                    pair(
                        r,
                        lambda r, l, stages=stages, stage=stage: stages[stage][l][
                            "total_ms"
                        ],
                        2,
                    )
                    for stage in (
                        "file_load",
                        "file_chunk",
                        "document_embedding",
                        "vector_insert",
                    )
                ),
                *(
                    number(stages.get(stage, {}).get("all", {}).get("total_ms"))
                    for stage in ("vector_collection_setup", "vector_cleanup")
                ),
                number(r.get("processing", {}).get("milliseconds")),
                number(r.get("indexing", {}).get("milliseconds")),
            ]
        )
    lines += table(
        [
            "Run",
            "Chunks",
            *(
                paired(f"{s} total ms")
                for s in ("Load", "Chunk", "Document embedding", "Vector push")
            ),
            "Collection setup ms",
            "Cleanup ms",
            "Processing wall ms",
            "Indexing wall ms",
        ],
        rows,
    )
    for stage, label in (
        ("file_load", "File load"),
        ("file_chunk", "File chunk"),
        ("document_embedding", "Document embedding"),
        ("vector_insert", "Vector push"),
    ):
        rows = []
        for record in records:
            r = record["report"]
            rows.append(
                [
                    record["run_id"],
                    pair(
                        r,
                        lambda r, l, stage=stage: r["indexing"]["stages"][stage][l][
                            "count"
                        ],
                    ),
                    *(
                        pair(
                            r,
                            lambda r, l, stage=stage, p=p: r["indexing"]["stages"][
                                stage
                            ][l][p],
                            2,
                        )
                        for p in ("p50", "p95")
                    ),
                ]
            )
        lines += [f"## {label} call latency (ms)", ""] + table(
            ["Run", paired("Calls"), paired("p50 ms"), paired("p95 ms")], rows
        )
    return lines


def generation_tables(records):
    lines = [
        "## Generation scores by language",
        "",
        (
            "Exact-match accuracy is the fraction matching an accepted phrase after normalization. "
            "Token precision, recall and F1 use the best F1 reference per answer. "
            "Failures score zero. Unscored runs show n/a. Compare runs with the same reference hash."
        ),
        "",
    ]
    rows = []
    for record in records:
        r = record["report"]
        rows.append([
            record["run_id"],
            r["configuration"].get("reference_sha256", "n/a")[:12],
            pair(r, lambda r, l: r["languages"][l]["query_count"]),
            *(
                pair(r, lambda r, l, key=key: r["metrics"][l][key], 3)
                for key in ("exact_match", "precision", "recall", "f1")
            ),
            number(r.get("metrics", {}).get("all", {}).get("exact_match"), 3),
            number(r.get("metrics", {}).get("all", {}).get("f1"), 3),
        ])
    lines += table(
        ["Run", "References", "Queries<br>en/ar", "Exact accuracy<br>en/ar",
         "Precision<br>en/ar", "Recall<br>en/ar", "F1<br>en/ar",
         "Overall accuracy", "Overall F1"],
        rows,
    )
    lines += [
        "## Generation latency by language (ms)",
        "",
        "Each p95 is the maximum for these small samples. See JSON for answers and individual timings.",
        "",
    ]
    rows = []
    for record in records:
        r = record["report"]
        rows.append(
            [
                record["run_id"],
                *(
                    pair(r, lambda r, l, k=k: r["languages"][l][k])
                    for k in ("query_count", "failures", "nonempty_answers")
                ),
                *(
                    pair(r, lambda r, l, key=key, p=p: r["languages"][l][key][p], 2)
                    for key in (
                        "embedding_latency_ms", "vector_retrieval_latency_ms",
                        "generation_latency_ms", "latency_ms",
                    )
                    for p in ("p50", "p95")
                ),
            ]
        )
    lines += table(
        [
            "Run",
            *(
                f"{x}<br>en/ar"
                for x in (
                    "Queries",
                    "Failures",
                    "Non-empty answers",
                    "Embedding p50 ms",
                    "Embedding p95 ms",
                    "Vector retrieval p50 ms",
                    "Vector retrieval p95 ms",
                    "Generation p50 ms",
                    "Generation p95 ms",
                    "End-to-end p50 ms",
                    "End-to-end p95 ms",
                )
            ),
        ],
        rows,
    )
    if not records:
        lines += ["Generation measurements pending.", ""]
    return lines


def retrieval_markdown(report):
    lines = [
        f"# Retrieval evaluation: {report['dataset']}",
        "",
        f"Embedding model: `{report['model']}`. Generation is reported separately.",
        "",
        "All durations are milliseconds. Paired cells are EN/AR; missing measurements are n/a.",
        "",
    ]
    lines += retrieval_tables([{"run_id": "this run", "report": report}])
    lines += [
        "## Configuration",
        "",
        "```json",
        json.dumps(report.get("configuration", {}), indent=2),
        "```",
        "",
        f"Dataset SHA256: `{report.get('dataset_sha256', 'n/a')}`",
        "",
    ]
    return "\n".join(lines)
