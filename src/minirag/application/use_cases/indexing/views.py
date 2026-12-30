from dataclasses import dataclass


@dataclass(frozen=True)
class IndexProjectCommand:
    project_id: int
    do_reset: bool = False
    page_size: int | None = None


@dataclass(frozen=True)
class IndexProjectResult:
    outcome: str
    project_status_before_run: dict[str, int]
    call_status: dict[str, int]
    embedding_tokens: int = 0
    failed_chunk_ids: tuple[int, ...] = ()
