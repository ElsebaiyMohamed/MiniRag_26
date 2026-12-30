# App name, version, and description are read from pyproject.toml only.
FILE_ALLOWED_EXTENTIONS=["application/pdf","text/plain","text/markdown","text/x-markdown", "text/csv", "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/epub+zip"]
FILE_MAX_SIZE_IN_MB=10
# Deterministic fallback page layout (A4; 80 columns x 50 lines).
PAGE_WIDTH_MM=210
PAGE_HEIGHT_MM=297
PAGE_MARGIN_MM=20
PAGE_CHARACTER_WIDTH_MM=2.125
PAGE_LINE_HEIGHT_MM=5.14
# Optional overrides; when omitted the legacy *_ROWS_PER_DOC values apply.
# CSV_ROWS_PER_PAGE=20
# XLSX_ROWS_PER_PAGE=20
CSV_ROWS_PER_DOC=20
CSV_MAX_ROWS=100000
XLSX_ROWS_PER_DOC=20
XLSX_MAX_CELLS=1000000
XLSX_SKIP_HIDDEN_SHEETS=true
EPUB_MAX_CHARS=5000000
# Deprecated compatibility setting; ignored by the default character chunker.
EMBED_MAX_TOKENS=8192
# Default strategy when the process request omits chunker; explicit requests override it.
CHUNKER=default
# Embedding/query normalization only: off, basic, aggressive. Reindex after changes.
AR_NORMALIZE=off
FILE_DEAFAULT_CHUNK_SIZE=256000
PROCESSING_MAX_CONCURRENCY=2
# Optional override. Defaults to 96 on Cohere and 100 on OpenAI.
# EMBEDDING_BATCH_SIZE=64
INDEX_PAGE_SIZE=500
EMBEDDING_MAX_CONCURRENCY=1
EMBEDDING_MAX_RETRIES=3
EMBEDDING_RETRY_BASE_DELAY_SEC=0.5
# Optional score threshold for answer generation. Leave unset to disable filtering.
# Cosine similarity ranges from -1 to 1. Dot-product similarity has no fixed range.
# RETRIEVAL_MIN_SCORE=0.25

# ========================== API Authentication ======================
# Disabled by default for backward compatibility. Store SHA-256 hashes only.
AUTH_ENABLED=false
API_KEYS=""
AUTH_HEADER="X-API-Key"
AUTH_PROTECT_DOCS=true
METRICS_TOKEN=""

# ========================== Database Config ======================

POSTGRES_USERNAME="postgres"
POSTGRES_PASSWORD="minirag"
POSTGRES_HOST="pgvector"
POSTGRES_PORT=5432
POSTGRES_MAIN_DATABASE="minirag26"

# ========================== Vector Database Config ======================
VECTORDB_BACKEND_LITERAL=["PGVECTOR"]
VECTORDB_BACKEND="PGVECTOR"
VECTOR_DB_DISTANCE_METRIC="cosine"
VECTOR_DB_PGVEC_INDEX_THRESHOLD=1000000
# Use exact search for the local 2560-dimensional model (vector HNSW limit: 2000).

# ========================== LLM Config ======================
OPENAI_API_KEY="ollama"
OPENAI_API_URL="http://host.docker.internal:11434/v1"
COHERE_API_KEY=""
GENERATION_BACKEND="OPENAI"
EMBEDDING_BACKEND="OPENAI"

GENERATION_MODEL_ID="qwen3:4b"

EMBEDDING_MODEL_ID="qwen3-embedding:4b"
EMBEDDING_MODEL_SIZE=2560

LLM_REQUEST_TIMEOUT_SEC=1200
INPUT_DEFAULT_MAX_CHAR=1024
DEAFAULT_MAX_OUTPUT_TOKENS=4096
GENERATION_DEFAULT_TEMPERATURE=0.6

# ========================= Template Configs =========================
PRIMARY_LANG="en"
DEFAULT_LANG="en"
