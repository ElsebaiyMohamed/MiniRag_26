# Retrieval evaluation: automotive

Embedding model: `qwen3-embedding:4b`. Generation is reported separately.

All durations are milliseconds. Paired cells are EN/AR; missing measurements are n/a.

## Retrieval by language

| Run | Queries<br>en/ar | Failures<br>en/ar | R@1<br>en/ar | R@3<br>en/ar | R@5<br>en/ar | R@10<br>en/ar | MRR@10<br>en/ar |
| --- | --- | --- | --- | --- | --- | --- | --- |
| this run | 120/120 | 0/0 | 0.550/0.625 | 0.875/0.867 | 0.950/0.900 | 0.992/0.942 | 0.716/0.750 |

## Query latency (ms)

Each cell is EN/AR. Search includes embedding, database retrieval, orchestration and scoring. Direct database timing includes round trips and result mapping, not only server execution. Percentiles cannot be subtracted to estimate stages.

| Run | Embedding p50 ms<br>en/ar | Embedding p95 ms<br>en/ar | Vector retrieval p50 ms<br>en/ar | Vector retrieval p95 ms<br>en/ar | Search p50 ms<br>en/ar | Search p95 ms<br>en/ar |
| --- | --- | --- | --- | --- | --- | --- |
| this run | 907.03/1245.77 | 1251.47/1562.89 | 15.62/15.40 | 46.80/28.10 | 928.07/1270.55 | 1279.95/1587.22 |

## Loading, chunking and indexing (ms)

Language totals sum measured calls. Load/chunk are per file; document embedding and vector insertion are per batch. Full processing/indexing are wall times and also include persistence, chunk reads and status updates. Shared collection/cleanup costs are not duplicated across languages. Exact-search runs do not build an HNSW index.

| Run | Chunks | Load total ms<br>en/ar | Chunk total ms<br>en/ar | Document embedding total ms<br>en/ar | Vector push total ms<br>en/ar | Collection setup ms | Cleanup ms | Processing wall ms | Indexing wall ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| this run | 72 | 50.19/51.14 | 12.36/7.62 | 51380.91/60243.96 | 701.79/811.40 | 121.15 | 194.73 | 1569.84 | 114314.06 |

## File load call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| this run | 24/24 | 1.77/1.87 | 4.00/3.42 |

## File chunk call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| this run | 24/24 | 0.43/0.28 | 0.88/0.45 |

## Document embedding call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| this run | 24/24 | 1846.25/2516.69 | 2844.93/2685.01 |

## Vector push call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| this run | 24/24 | 27.25/26.28 | 40.56/86.74 |

## Configuration

```json
{
  "chunker": "default",
  "ar_normalize": "off",
  "chunk_size": 1000,
  "overlap_size": 20,
  "page_size": 4,
  "limit": 10,
  "k": [
    1,
    3,
    5,
    10
  ],
  "min_coverage": 0.5,
  "embedding_backend": "OPENAI",
  "embedding_dimensions": 2560,
  "project_id": 120000,
  "timing_policy": "wall_minus_ollama_load",
  "transport": "ollama_native"
}
```

Dataset SHA256: `08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7`
