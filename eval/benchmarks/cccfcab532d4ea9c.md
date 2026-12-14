# Retrieval evaluation: automotive

Embedding model: `qwen3-embedding:4b`. Generation is reported separately.

All durations are milliseconds. Paired cells are EN/AR; missing measurements are n/a.

## Retrieval by language

| Run | Queries<br>en/ar | Failures<br>en/ar | R@1<br>en/ar | R@3<br>en/ar | R@5<br>en/ar | R@10<br>en/ar | MRR@10<br>en/ar |
| --- | --- | --- | --- | --- | --- | --- | --- |
| this run | 120/120 | 0/0 | 0.517/0.692 | 0.867/0.867 | 0.917/0.883 | 0.958/0.942 | 0.694/0.783 |

## Query latency (ms)

Each cell is EN/AR. Search includes embedding, database retrieval, orchestration and scoring. Direct database timing includes round trips and result mapping, not only server execution. Percentiles cannot be subtracted to estimate stages.

| Run | Embedding p50 ms<br>en/ar | Embedding p95 ms<br>en/ar | Vector retrieval p50 ms<br>en/ar | Vector retrieval p95 ms<br>en/ar | Search p50 ms<br>en/ar | Search p95 ms<br>en/ar |
| --- | --- | --- | --- | --- | --- | --- |
| this run | 880.70/1220.95 | 1151.63/1488.78 | 17.77/17.27 | 25.82/24.20 | 904.78/1245.28 | 1186.63/1511.25 |

## Loading, chunking and indexing (ms)

Language totals sum measured calls. Load/chunk are per file; document embedding and vector insertion are per batch. Full processing/indexing are wall times and also include persistence, chunk reads and status updates. Shared collection/cleanup costs are not duplicated across languages. Exact-search runs do not build an HNSW index.

| Run | Chunks | Load total ms<br>en/ar | Chunk total ms<br>en/ar | Document embedding total ms<br>en/ar | Vector push total ms<br>en/ar | Collection setup ms | Cleanup ms | Processing wall ms | Indexing wall ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| this run | 350 | 39.55/39.91 | 37.32/27.32 | 141108.26/85762.14 | 1809.14/1361.82 | 106.95 | 168.45 | 1679.27 | 231341.78 |

## File load call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| this run | 24/24 | 1.48/1.61 | 2.45/1.98 |

## File chunk call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| this run | 24/24 | 1.43/1.12 | 2.35/1.21 |

## Document embedding call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| this run | 57/48 | 2864.37/1259.04 | 3818.29/2609.50 |

## Vector push call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| this run | 57/48 | 29.90/27.78 | 48.39/38.02 |

## Configuration

```json
{
  "chunker": "recursive",
  "ar_normalize": "basic",
  "chunk_size": 200,
  "overlap_size": 10,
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
  "project_id": 130004,
  "timing_policy": "wall_minus_ollama_load",
  "transport": "ollama_native"
}
```

Dataset SHA256: `08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7`
