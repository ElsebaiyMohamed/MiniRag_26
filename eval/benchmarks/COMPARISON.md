# Global evaluation comparison

All durations are milliseconds (2 decimal places); quality scores and deltas use 3 decimal places. Raw JSON retains full precision. Paired cells are EN/AR, one row per run. Ordered by chunk size, overlap, embedding batch size, normalization (off/basic/aggressive), then default/recursive. Missing values are n/a, never zero.

With wall_minus_ollama_load, model latency equals client wall time minus Ollama load_duration. Raw values remain in model_calls. Generation scores measure agreement with short reference answers.

## Setups

| Run | Label | Type | Embedding model | Generation model | Dimensions | Chunker | Size | Overlap | Batch size | Normalize | Timing policy | Dataset SHA256 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [a3677fad408a204d](a3677fad408a204d.json) | Campaign 0001 | retrieval | qwen3-embedding:4b | not exercised | 2560 | default | 200 | 10 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [933ee7ab45a0d888](933ee7ab45a0d888.json) | Campaign 0001 | generation | qwen3-embedding:4b | qwen3:4b | 2560 | default | 200 | 10 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [60939567c05ead72](60939567c05ead72.json) | Campaign 0002 | retrieval | qwen3-embedding:4b | not exercised | 2560 | recursive | 200 | 10 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [081f8d5a9318d0c7](081f8d5a9318d0c7.json) | Campaign 0002 | generation | qwen3-embedding:4b | qwen3:4b | 2560 | recursive | 200 | 10 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [bddacfa106734772](bddacfa106734772.json) | Campaign 0002 | generation | qwen3-embedding:4b | qwen3:4b | 2560 | recursive | 200 | 10 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [c92db9985e1b1176](c92db9985e1b1176.json) | Campaign 0003 | retrieval | qwen3-embedding:4b | not exercised | 2560 | default | 200 | 10 | 4 | basic | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [408922eb980875a2](408922eb980875a2.json) | Campaign 0003 | generation | qwen3-embedding:4b | qwen3:4b | 2560 | default | 200 | 10 | 4 | basic | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [cccfcab532d4ea9c](cccfcab532d4ea9c.json) | Campaign 0004 | retrieval | qwen3-embedding:4b | not exercised | 2560 | recursive | 200 | 10 | 4 | basic | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [327433369cb8d99e](327433369cb8d99e.json) | Campaign 0004 | generation | qwen3-embedding:4b | qwen3:4b | 2560 | recursive | 200 | 10 | 4 | basic | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [6b5ef94d38e5d0da](6b5ef94d38e5d0da.json) | Fresh baseline | retrieval | qwen3-embedding:4b | not exercised | 2560 | default | 1000 | 20 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [8261c3720915353a](8261c3720915353a.json) | Verified generation preflight (baseline project 90000) | generation | qwen3-embedding:4b | qwen3:4b | 2560 | default | 1000 | 20 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [52d9b24b91e84506](52d9b24b91e84506.json) | Fresh baseline | retrieval | qwen3-embedding:4b | not exercised | 2560 | default | 1000 | 20 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |
| [ff73d1b7e8dcc532](ff73d1b7e8dcc532.json) | Fresh baseline | generation | qwen3-embedding:4b | qwen3:4b | 2560 | default | 1000 | 20 | 4 | off | wall_minus_ollama_load | 08cf645f209933d70f509d2846bac4efd160b449cb4332e65dbc3ada7b93f4a7 |

## Retrieval by language

| Run | Queries<br>en/ar | Failures<br>en/ar | R@1<br>en/ar | R@3<br>en/ar | R@5<br>en/ar | R@10<br>en/ar | MRR@10<br>en/ar |
| --- | --- | --- | --- | --- | --- | --- | --- |
| a3677fad408a204d | 120/120 | 0/0 | 0.600/0.592 | 0.850/0.825 | 0.900/0.858 | 0.942/0.933 | 0.725/0.714 |
| 60939567c05ead72 | 120/120 | 0/0 | 0.533/0.717 | 0.842/0.883 | 0.917/0.900 | 0.958/0.942 | 0.700/0.796 |
| c92db9985e1b1176 | 120/120 | 0/0 | 0.600/0.625 | 0.817/0.792 | 0.883/0.842 | 0.933/0.925 | 0.719/0.722 |
| cccfcab532d4ea9c | 120/120 | 0/0 | 0.517/0.692 | 0.867/0.867 | 0.917/0.883 | 0.958/0.942 | 0.694/0.783 |
| 6b5ef94d38e5d0da | 120/120 | 0/0 | 0.550/0.633 | 0.875/0.875 | 0.950/0.900 | 0.992/0.958 | 0.717/0.758 |
| 52d9b24b91e84506 | 120/120 | 0/0 | 0.550/0.625 | 0.875/0.867 | 0.950/0.900 | 0.992/0.942 | 0.716/0.750 |

## Query latency (ms)

Each cell is EN/AR. Search includes embedding, database retrieval, orchestration and scoring. Direct database timing includes round trips and result mapping, not only server execution. Percentiles cannot be subtracted to estimate stages.

| Run | Embedding p50 ms<br>en/ar | Embedding p95 ms<br>en/ar | Vector retrieval p50 ms<br>en/ar | Vector retrieval p95 ms<br>en/ar | Search p50 ms<br>en/ar | Search p95 ms<br>en/ar |
| --- | --- | --- | --- | --- | --- | --- |
| a3677fad408a204d | 923.94/1305.13 | 1488.36/1761.49 | 17.78/17.46 | 48.80/46.47 | 947.49/1333.95 | 1674.19/1801.30 |
| 60939567c05ead72 | 871.06/1220.79 | 1195.50/1562.44 | 18.33/18.31 | 25.77/54.75 | 894.94/1247.85 | 1228.49/1601.89 |
| c92db9985e1b1176 | 862.98/1169.01 | 1101.87/1486.06 | 16.37/16.18 | 24.27/23.82 | 882.25/1188.45 | 1124.40/1505.69 |
| cccfcab532d4ea9c | 880.70/1220.95 | 1151.63/1488.78 | 17.77/17.27 | 25.82/24.20 | 904.78/1245.28 | 1186.63/1511.25 |
| 6b5ef94d38e5d0da | 876.75/1246.33 | 1160.00/1609.95 | 15.35/15.64 | 25.90/55.20 | 904.12/1273.96 | 1178.46/1647.32 |
| 52d9b24b91e84506 | 907.03/1245.77 | 1251.47/1562.89 | 15.62/15.40 | 46.80/28.10 | 928.07/1270.55 | 1279.95/1587.22 |

## Loading, chunking and indexing (ms)

Language totals sum measured calls. Load/chunk are per file; document embedding and vector insertion are per batch. Full processing/indexing are wall times and also include persistence, chunk reads and status updates. Shared collection/cleanup costs are not duplicated across languages. Exact-search runs do not build an HNSW index.

| Run | Chunks | Load total ms<br>en/ar | Chunk total ms<br>en/ar | Document embedding total ms<br>en/ar | Vector push total ms<br>en/ar | Collection setup ms | Cleanup ms | Processing wall ms | Indexing wall ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a3677fad408a204d | 279 | 31.09/26.42 | 14.71/11.73 | 76548.84/90446.10 | 1558.96/2047.55 | 29.90 | 210.52 | 1207.61 | 172275.80 |
| 60939567c05ead72 | 350 | 31.88/27.72 | 24.47/18.58 | 157053.17/90524.70 | 2242.02/1849.49 | 26.52 | 201.02 | 1285.90 | 253128.29 |
| c92db9985e1b1176 | 279 | 26.18/28.74 | 13.54/11.23 | 70437.33/83526.60 | 1372.49/1277.61 | 89.60 | 160.59 | 1151.55 | 157796.94 |
| cccfcab532d4ea9c | 350 | 39.55/39.91 | 37.32/27.32 | 141108.26/85762.14 | 1809.14/1361.82 | 106.95 | 168.45 | 1679.27 | 231341.78 |
| 6b5ef94d38e5d0da | 72 | 38.64/41.39 | 9.53/6.68 | 49544.20/58213.36 | 657.36/655.22 | 31.16 | 174.74 | 1322.15 | 110037.85 |
| 52d9b24b91e84506 | 72 | 50.19/51.14 | 12.36/7.62 | 51380.91/60243.96 | 701.79/811.40 | 121.15 | 194.73 | 1569.84 | 114314.06 |

## File load call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| a3677fad408a204d | 24/24 | 0.97/1.03 | 1.64/1.46 |
| 60939567c05ead72 | 24/24 | 0.96/1.03 | 2.90/1.80 |
| c92db9985e1b1176 | 24/24 | 0.93/1.01 | 1.32/1.24 |
| cccfcab532d4ea9c | 24/24 | 1.48/1.61 | 2.45/1.98 |
| 6b5ef94d38e5d0da | 24/24 | 1.55/1.69 | 1.84/1.93 |
| 52d9b24b91e84506 | 24/24 | 1.77/1.87 | 4.00/3.42 |

## File chunk call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| a3677fad408a204d | 24/24 | 0.58/0.47 | 0.81/0.60 |
| 60939567c05ead72 | 24/24 | 0.91/0.71 | 1.69/0.86 |
| c92db9985e1b1176 | 24/24 | 0.57/0.46 | 0.61/0.54 |
| cccfcab532d4ea9c | 24/24 | 1.43/1.12 | 2.35/1.21 |
| 6b5ef94d38e5d0da | 24/24 | 0.39/0.28 | 0.44/0.30 |
| 52d9b24b91e84506 | 24/24 | 0.43/0.28 | 0.88/0.45 |

## Document embedding call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| a3677fad408a204d | 48/48 | 1755.62/1325.67 | 2190.15/3717.36 |
| 60939567c05ead72 | 57/48 | 2989.08/1354.34 | 4287.21/2977.87 |
| c92db9985e1b1176 | 48/48 | 1665.93/1353.29 | 1857.04/3057.24 |
| cccfcab532d4ea9c | 57/48 | 2864.37/1259.04 | 3818.29/2609.50 |
| 6b5ef94d38e5d0da | 24/24 | 1791.12/2450.19 | 3048.47/2646.36 |
| 52d9b24b91e84506 | 24/24 | 1846.25/2516.69 | 2844.93/2685.01 |

## Vector push call latency (ms)

| Run | Calls<br>en/ar | p50 ms<br>en/ar | p95 ms<br>en/ar |
| --- | --- | --- | --- |
| a3677fad408a204d | 48/48 | 31.49/30.69 | 40.37/127.96 |
| 60939567c05ead72 | 57/48 | 33.34/30.68 | 75.92/69.94 |
| c92db9985e1b1176 | 48/48 | 27.43/26.72 | 34.89/34.75 |
| cccfcab532d4ea9c | 57/48 | 29.90/27.78 | 48.39/38.02 |
| 6b5ef94d38e5d0da | 24/24 | 25.75/24.73 | 38.91/38.78 |
| 52d9b24b91e84506 | 24/24 | 27.25/26.28 | 40.56/86.74 |

## Generation scores by language

Exact-match accuracy is the fraction matching an accepted phrase after normalization. Token precision, recall and F1 use the best F1 reference per answer. Failures score zero. Unscored runs show n/a. Compare runs with the same reference hash.

| Run | References | Queries<br>en/ar | Exact accuracy<br>en/ar | Precision<br>en/ar | Recall<br>en/ar | F1<br>en/ar | Overall accuracy | Overall F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 933ee7ab45a0d888 | 27a1f1a8f7ad | 2/2 | 1.000/0.500 | 1.000/0.833 | 1.000/0.833 | 1.000/0.833 | 0.750 | 0.917 |
| 081f8d5a9318d0c7 | 27a1f1a8f7ad | 2/2 | 0.500/0.000 | 0.500/0.000 | 0.500/0.000 | 0.500/0.000 | 0.250 | 0.250 |
| bddacfa106734772 | 27a1f1a8f7ad | 2/2 | 0.500/0.000 | 0.750/0.500 | 0.667/0.500 | 0.700/0.500 | 0.250 | 0.600 |
| 408922eb980875a2 | 27a1f1a8f7ad | 2/2 | 1.000/1.000 | 1.000/1.000 | 1.000/1.000 | 1.000/1.000 | 1.000 | 1.000 |
| 327433369cb8d99e | 27a1f1a8f7ad | 2/2 | 0.500/0.500 | 0.750/0.833 | 0.667/0.833 | 0.700/0.833 | 0.500 | 0.767 |
| 8261c3720915353a | n/a | 3/2 | n/a/n/a | n/a/n/a | n/a/n/a | n/a/n/a | n/a | n/a |
| ff73d1b7e8dcc532 | 27a1f1a8f7ad | 2/2 | 1.000/1.000 | 1.000/1.000 | 1.000/1.000 | 1.000/1.000 | 1.000 | 1.000 |

## Generation latency by language (ms)

Each p95 is the maximum for these small samples. See JSON for answers and individual timings.

| Run | Queries<br>en/ar | Failures<br>en/ar | Non-empty answers<br>en/ar | Embedding p50 ms<br>en/ar | Embedding p95 ms<br>en/ar | Vector retrieval p50 ms<br>en/ar | Vector retrieval p95 ms<br>en/ar | Generation p50 ms<br>en/ar | Generation p95 ms<br>en/ar | End-to-end p50 ms<br>en/ar | End-to-end p95 ms<br>en/ar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 933ee7ab45a0d888 | 2/2 | 0/0 | 2/2 | 1253.09/1544.05 | 1587.69/2045.39 | 19.09/18.38 | 32.54/40.25 | 41810.90/86319.75 | 90607.92/108857.04 | 43464.16/87887.92 | 91885.74/110956.27 |
| 081f8d5a9318d0c7 | 2/2 | 1/2 | 1/0 | 1456.00/n/a | 1456.00/n/a | 33.60/n/a | 62.15/n/a | 70559.38/n/a | 70559.38/n/a | 59871.55/2311.14 | 72067.47/2322.55 |
| bddacfa106734772 | 2/2 | 0/0 | 2/2 | 1360.24/1522.08 | 1652.37/1529.32 | 57.54/14.70 | 121.81/36.48 | 120942.68/135415.87 | 134466.41/361734.58 | 122754.18/136983.56 | 135891.69/363283.42 |
| 408922eb980875a2 | 2/2 | 0/0 | 2/2 | 1060.82/1508.70 | 1091.99/1593.17 | 17.41/12.81 | 34.05/31.59 | 109485.69/72710.55 | 112653.03/113248.63 | 110597.41/74345.50 | 113767.78/114774.98 |
| 327433369cb8d99e | 2/2 | 0/0 | 2/2 | 1125.58/1661.22 | 1203.23/1667.37 | 56.61/14.56 | 89.74/37.95 | 84130.22/58478.81 | 98087.51/89682.54 | 85365.30/60196.10 | 99352.86/91364.56 |
| 8261c3720915353a | 3/2 | 0/0 | 3/2 | 1038.85/1434.31 | 1542.64/1595.33 | 14.06/12.96 | 78.43/38.07 | 90907.82/206908.71 | 215313.48/410770.71 | 91836.43/208554.14 | 216962.18/412224.15 |
| ff73d1b7e8dcc532 | 2/2 | 0/0 | 2/2 | 1527.64/2366.45 | 1568.28/4978.30 | 17.02/15.96 | 32.23/336.47 | 110035.71/68735.70 | 245383.89/146177.52 | 111684.58/74065.85 | 246964.23/148573.60 |

## Matched recursive versus default

Same size, overlap, batch size, normalization, model/manifest, dataset and timing policy. Deltas are absolute score differences.

| Recursive run | Delta R@5<br>en/ar | Delta MRR@10<br>en/ar |
| --- | --- | --- |
| 60939567c05ead72 | 0.017/0.042 | -0.025/0.082 |
| cccfcab532d4ea9c | 0.033/0.042 | -0.025/0.060 |
