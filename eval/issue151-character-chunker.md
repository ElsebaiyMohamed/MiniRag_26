# Issue #151: character chunker retrieval comparison

Evaluated the seed corpus with 50 EN and 50 AR questions, Cohere `embed-v5.0-pro`
(512 dimensions), chunk size 1000, overlap 100, and top 10 retrieval results.
Both runs used the merged unified loaders. The before run used `DefaultChunker`
from `ac40b44`; the after run used exact character windows. Each run rebuilt a
separate project in the disposable `minirag_issue151_eval` database.

| Language | Recall@1/3/5/10 before | Recall@1/3/5/10 after | Delta | MRR@10 before | MRR@10 after | Delta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| EN | 0.98 | 0.98 | 0.00 | 0.98 | 0.98 | 0.00 |
| AR | 0.98 | 0.98 | 0.00 | 0.98 | 0.98 | 0.00 |
| All | 0.98 | 0.98 | 0.00 | 0.98 | 0.98 | 0.00 |

Each run had two provider rate-limit query failures, counted as misses. Token
usage was unavailable. These results cover the seed corpus; they do not establish
quality for every supported format. Exact reconstruction and metadata attribution
are verified separately by regression tests. The existing release baseline remains
unchanged. Machine-readable results: [issue151-character-chunker.json](issue151-character-chunker.json).

Reproduce using the evaluation command in [README](README.md), an isolated evaluation
database, and identical model/settings. To isolate this change, run the merged loader
revision with its original chunker, then this branch, resetting each evaluation
project before indexing. Do not run `--reset` against an application project.
