# Automotive retrieval and generation benchmarks

The corpus has 48 documents and 240 questions (120 EN / 120 AR), covering 24 automotive diagnostic topics. It is synthetic and requires mechanic review. Retrieval recall measures source identity plus at least 50% gold-token coverage, not answer accuracy.

## Clean campaign

Markdown tables display quality scores and deltas to three decimal places, and
all millisecond timings to two. Raw JSON measurements retain full precision for
aggregation and regression checks.

The baseline uses `default`, size 1000, overlap 20, embedding batch size 4 and normalization off. The campaign measures it first and counts it once in the 840 configurations.

The first five completed setups cover the baseline and Campaigns 0001 through 0004. The [comparison](benchmarks/COMPARISON.md) also retains the earlier preflight baseline `6b5ef94d38e5d0da` and the interrupted Campaign 0002 generation attempt `081f8d5a9318d0c7`. Use `52d9b24b91e84506` for the current retrieval baseline and `bddacfa106734772` for the completed Campaign 0002 generation run.

The complete grid is:

- Chunk size: 200, 400, 600, 800, 1000, 1200, 1400 characters.
- Overlap: 10 through 100 characters in increments of 10.
- Chunker: default and recursive.
- Embedding batch size (`page_size`): 4 and 8; this is unrelated to loader page dimensions.
- Arabic normalization: off, basic and aggressive.
- Retrieval: all 240 queries per configuration.
- Generation uses the same two English and two Arabic questions per configuration, with localized RAG prompts and the top three retrieved chunks.

The campaign uses `qwen3:4b` for generation and `qwen3-embedding:4b` for 2560-dimensional embeddings. [The model manifest](ollama-model-manifest.json) records model digests and runtime details. Generation uses a 4096-token budget and compact citation metadata. Empty answers count as failures even when HTTP succeeds. The campaign saves a failed report and stops for diagnosis.

## Retrieval threshold snapshot

`RETRIEVAL_MIN_SCORE` is optional and only filters context before answer generation. Unset disables filtering. A no-context result returns `NO_RELEVANT_CONTEXT` without a generation call. Score direction is normalized so larger values indicate greater similarity. Cosine similarity ranges from -1 to 1, while dot-product similarity has no fixed range.

Use the calibration command to inspect a small retrieval-only sample of answerable and unanswerable questions. It does not re-index the corpus and does not call generation. The defaults select five questions from each class per language, for 20 searches total. The project must already be indexed with the configured embedding model.

```powershell
.venv/Scripts/python.exe -m eval.calibrate_threshold --config eval/.env.app --project-id 100000 --output eval/results/threshold-snapshot.json
```

The JSON report includes dataset fingerprint, selected threshold, aggregate and EN/AR threshold curves, retrieved scores, and failures. Review the sample size and per-language false-refusal and evidence-retention rates before setting `RETRIEVAL_MIN_SCORE`. This snapshot is a quick calibration aid, not a full benchmark or a quality guarantee.

The latest local snapshot used project `120000` and produced 20/20 successful searches. Its aggregate selected threshold was `0.508` with 0.900 answerable-evidence retention and 1.000 unanswerable refusal. EN was `0.508` with 1.000/1.000 retention/refusal. AR was `0.400` with 0.800/1.000 retention/refusal and a 0.200 false-refusal rate. These figures come from five answerable and five unanswerable questions per language and should be replaced when the corpus, embedding model, or retrieval policy changes.

## Generation scoring

[generation.json](datasets/automotive/generation.json) selects the slow warm-up and idle fuel trim cases in each language by query ID. The evaluator sends the original question to search and asks for a short diagnostic phrase in the localized system prompt. Only the scorer reads the accepted answers. Reports include the IDs, scoring version and a fingerprint of the references and instructions. A changed fingerprint requires a fresh campaign directory.

- **Exact-match accuracy** is the fraction of answers whose complete token sequence matches any accepted phrasing. Scoring applies Unicode NFC, case folding, word tokenization and basic Arabic normalization, including removal of diacritics and tatweel. Scoring always uses the same normalization across embedding setups.
- **Token precision** divides the shared token count by the answer length in tokens. **Recall** divides it by the reference length. **F1** is their harmonic mean. Repeated words count only up to their frequency in the reference. Each answer uses the variant with the highest F1, preferring an exact match on ties.
- **Aggregation** gives each question equal weight, including zeroes for failed or empty answers. JSON contains individual answers, accepted phrases, scores and means for EN, AR and all four questions. Markdown shows paired EN/AR scores and overall accuracy and F1. Historical unscored runs show `n/a`.

With two samples per language, one match moves accuracy by 0.500. A correct paraphrase can miss an exact match, and a negated diagnosis can share many tokens. Use the individual answers to review correctness and grounding. Each pair tests the same two cases across languages.

## Start or resume

```powershell
.venv/Scripts/python.exe -u -m eval.campaign --config eval/.env.app --output-dir eval/results/clean-campaign-v2 --project-start 120000
```

Use the same command to resume. The campaign validates the dataset fingerprint, config hash, manifest and grid. Changed inputs require a new output directory. Generation checkpoints after each question. Interrupted retrieval uses a fresh project ID on retry. The runner reuses completed reports and refuses to reset occupied projects. Run only one campaign at a time. The stop count includes the baseline, so `--stop-after 1` runs the baseline alone and `--stop-after 5` stops after Campaign 0004.

If generation saved an operational failure, inspect the answers and restore the affected service first. With the worker stopped, archive `generation.json`, `generation-checkpoint.json` and the JSON report inside `generation-worker/` together outside the worker directory for that setup. Keep `retrieval.json` and the published history. Resuming will regenerate all four samples for that setup.

The [retrieval baseline](baseline.md) is regenerated for the first setup. The earlier [five-question preflight](benchmarks/8261c3720915353a.md) used different prompts and has timing data only.

The [first scored baseline](benchmarks/ff73d1b7e8dcc532.md) matched all four accepted answers. Its [JSON report](benchmarks/ff73d1b7e8dcc532.json) includes the generated phrases, references and per-question timings. The [corresponding retrieval run](benchmarks/52d9b24b91e84506.md) completed 240 queries with zero failures.

Every worker runs in a separate process to release memory. This is a long-running local benchmark; keep Ollama, Docker and the host running. State and logs live under ignored `eval/results/`. No cloud provider is used by the campaign.

## Reporting and timing

[benchmarks/COMPARISON.md](benchmarks/COMPARISON.md) is the persistent global report. Tables are sorted by chunk size, overlap, batch size, normalization, and chunker. Each row represents one run; paired cells are **EN/AR**. All durations are **milliseconds**. Full JSON preserves configuration, per-query outcomes and raw measurements. New results append to history and rebuild the ordered tables. Default-versus-recursive deltas require matching dataset, model/manifest, batch size and measurement policy.

Separate measurements cover:

- File loading and chunking, per file, with EN/AR totals and p50/p95.
- Document embedding and vector insertion, per batch, with EN/AR totals and p50/p95.
- Shared vector collection setup/cleanup and full processing/indexing wall time.
- Query embedding, vector database retrieval, and total search p50/p95.
- Model generation and end-to-end RAG p50/p95, failures and non-empty answers.

The campaign uses an evaluation-only native Ollama transport to obtain `load_duration` for **every** embedding and generation call. Reported model latency is client wall time minus the server-reported loading duration, converted from nanoseconds to milliseconds. The same load time is removed from enclosing indexing/search/RAG totals, once per call. Each generation question subtracts both embedding-model and generation-model loading. Raw `wall_ms`, `load_ms` and adjusted `latency_ms` remain in `model_calls`. No call duration is copied from another sample. Missing loading telemetry fails the call rather than inventing a value. Network, queueing and computation remain included; this is not pure GPU compute time.

Database times include client round trips, transactions and result mapping, not only PostgreSQL execution. Full processing/indexing also includes persistence, chunk reads and status updates. Language totals can differ from wall time because processing is concurrent. Never subtract percentiles to infer stage timing. Unknown/mixed source-language attribution is explicit in JSON. Generation p95 with 2–3 samples is the observed maximum.

## Local configuration

Use an isolated evaluation database in ignored `eval/.env.app`; do not reuse the application database. Configure the existing OPENAI-compatible backend with `OPENAI_API_URL=http://localhost:11434/v1`, dummy `OPENAI_API_KEY=ollama`, and the model IDs above. The campaign alone installs the native timing transport; application provider contracts remain unchanged. Use `host.docker.internal` from Docker.

For this small dataset, `VECTOR_DB_PGVEC_INDEX_THRESHOLD=1000000` selects exact cosine search. pgvector's standard vector HNSW index supports at most 2000 dimensions. These 2560-dimensional runs do **not** measure HNSW construction. Apply migrations before benchmarking. Evaluation requests allow 1200000 ms for local inference.

A single instrumented retrieval run:

```powershell
.venv/Scripts/python.exe -m eval.run --dataset eval/datasets/automotive --config eval/.env.app --chunker recursive --chunk-size 800 --overlap-size 80 --page-size 4 --ar-normalize basic --project-id 100000 --reset --require-empty-project --exclude-model-loading
```

For an overall recall@5 regression check, append `--compare eval/baseline.json --max-recall5-drop 0.02` to the retrieval command. Exit code 2 means the comparison failed or the inputs were incompatible. Review the EN and AR deltas separately before changing defaults.

To add a question, append one UTF-8 JSON object to `queries.jsonl` with a unique `id`, `lang` (`en` or `ar`), `question` and a nonempty `gold` array. Each gold entry needs a `source` filename in `corpus/` and verbatim evidence in `text`. Changes to these files require a fresh baseline.

Publish independent future reports with:

```powershell
.venv/Scripts/python.exe -m eval.history path/to/report.json --label "Experiment" --manifest eval/ollama-model-manifest.json
```

Publication is content-addressed and idempotent. Do not publish partial or invalidated runs. Model, dataset and timing-policy changes remain separate experiments. The seed dataset remains for regression checks; its scores are not comparable to the automotive corpus. The manual Cohere workflow uses the automotive corpus but must not compare against the local Ollama baseline.
