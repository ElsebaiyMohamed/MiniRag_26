# Indexing documents

`POST /api/v1/nlp/index/push/{project_id}` reads each eligible asset in
database pages. It splits each page into document embedding requests and
writes the results in input order to keep text, metadata and vectors aligned.
For example, a 500-chunk page with a batch size of 96 produces five requests
of 96 chunks and one of 20. A batch never spans pages or assets.

## Choosing settings

Set these optional variables in `.env.app` and restart the API workers.
Leave `EMBEDDING_BATCH_SIZE` unset to select the backend default.

| Embedding backend | Default inputs per request | Maximum configured inputs |
| --- | ---: | ---: |
| Cohere | 96 | 96 |
| OpenAI and OpenAI-compatible endpoints | 100 | 2,048 |

The application logs a warning and clamps larger values at startup.
Individual models and compatible servers can impose lower limits on input
count, tokens or request size. Reduce the batch size if a server rejects a
payload or exceeds the request timeout. Check chunk lengths separately.

| Variable | Default | Effect |
| --- | ---: | --- |
| `INDEX_PAGE_SIZE` | 500 | Maximum chunks read together. Lower this to reduce memory used by vectors awaiting insertion. |
| `EMBEDDING_MAX_CONCURRENCY` | 1 | Simultaneous document embedding calls shared by indexing operations on one worker. Additional workers have separate limits. |
| `EMBEDDING_MAX_RETRIES` | 3 | Extra attempts after the first call. Set to 0 to disable retries. |
| `EMBEDDING_RETRY_BASE_DELAY_SEC` | 0.5 | Initial backoff in seconds. Set to 0 for no client-side delay. |

Batch size, page size and concurrency must be positive integers. The retry
count and delay must be nonnegative. Database pagination is independent of
loader page dimensions and the number of characters in a chunk.

## Failures and progress

Indexing retries HTTP 429 and 500–599 responses. The delay doubles after
each retry, with up to 25% random jitter and a 30-second cap. A valid
`Retry-After` header in seconds or HTTP date format can extend that delay.
Waiting releases the concurrency slot. The default budget allows four attempts
including the first. The indexing use case controls retries for document
embeddings. Query embedding and generation keep their SDK behavior.

When a batch fails, indexing continues through the remaining batches and
assets. It removes vectors for the affected asset and leaves it eligible
for a later push. The [API response](Api.md) reports known failed IDs in
`insertion_status.failed_chunk_ids`. If a provider cannot identify individual
failures, all IDs in that batch are reported. The `chunk_failed` count
includes all rolled-back chunks in the asset, even those embedded successfully.

Each page logs the asset ID, page number, processed and total chunk counts,
and average chunks per second since that asset started. At `GET /metrics`,
`embedding_requests_total` counts attempts, `embedding_batch_seconds` measures
each attempt, and `indexing_chunks_total` counts final chunk outcomes.
See [Monitoring](Monitoring.md) for labels and access settings.

## Optional local throughput benchmark

The regular suite uses provider mocks. To measure a local Ollama deployment,
install `qwen3-embedding:4b` (2,560 dimensions), start Ollama on
`127.0.0.1:11434`, and use the isolated pgvector test database with Docker.
From the repository root in PowerShell, run

```powershell
.\scripts\run-tests.ps1 tests/integration/benchmark_indexing.py -q -s --tb=short --override-ini=addopts=
```

Each of the three batch sizes (16, 64 and 96) uses 2,500 English and 2,500
Arabic synthetic automotive chunks. The test warms up the model before
timing indexing with 500-chunk pages and one concurrent call. It checks the
stored row count and the metadata of one exact cosine match per language
outside the timed section. The index threshold is 10,000 rows.

For each complete batch size, divide 5,000,000 by the sum of the English and
Arabic durations in milliseconds to get combined chunks per second. Local
Ollama requests incur no hosted API fees. Hardware and electricity costs
are outside the measurement. The synthetic inputs measure throughput only.
Use the [evaluation suite](../eval/README.md) for retrieval quality.
