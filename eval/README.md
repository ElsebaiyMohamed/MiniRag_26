# Retrieval evaluation

The seed dataset contains 50 English and 50 Arabic questions. Arabic questions were written natively. Each gold item names a corpus file and a supporting text span so the score remains stable when chunk boundaries change.

`baseline.json` records the measured v1.6.0 baseline for `embed-v5.0-pro` at 512 dimensions. The provider omitted token usage, and two rate-limited queries are reported as misses.

Configure `src/.env.app` to use a dedicated evaluation database, then apply the application migrations from `src/models/db_schemas/minirag26`. Run from the repository root:

```bash
uv run python -m eval.run --dataset eval/datasets/seed --config src/.env.app --reset
```

The runner uses project ID 7800 by default. Choose another unused ID with `--project-id` when needed. `--reset` clears chunks and vectors for that project before rebuilding them. Use it on each run to evaluate a clean index.

Timestamped JSON and Markdown reports are written under `eval/results/`. They include recall@1/3/5/10, MRR@10, EN and AR splits, p50/p95 search latency, failed query count, and embedding token usage. Estimated cost is reported when provider token usage is available and `--embedding-cost-per-1k-tokens` is supplied. Provider pricing varies by model and contract.

Compare a run with a baseline and fail when recall@5 drops by more than 0.02:

```bash
uv run python -m eval.run --dataset eval/datasets/seed --config src/.env.app --reset --compare eval/baseline.json --max-recall5-drop 0.02
```

Add one JSON object per line to `queries.jsonl`. Each record needs a unique ID, `en` or `ar`, a native-language question, and at least one gold item with a corpus filename and exact supporting text. Put the supporting document in `corpus/`. Keep at least 50 independently authored questions for each language.

The manual GitHub Actions workflow uses `EVAL_COHERE_API_KEY` as a repository secret. Optional repository variables `EVAL_EMBEDDING_MODEL_ID` and `EVAL_EMBEDDING_MODEL_SIZE` select another compatible model and dimension.

The exact-character chunker comparison for #151 is recorded in
[issue151-character-chunker.md](issue151-character-chunker.md), with EN/AR metrics and provider-failure limitations.
