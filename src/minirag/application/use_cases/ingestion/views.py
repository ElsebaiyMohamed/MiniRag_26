from dataclasses import dataclass

from minirag.application.use_cases.ingestion.ports import UploadSource


@dataclass(frozen=True)
class IngestFileCommand:
    project_id: int
    file: UploadSource


@dataclass(frozen=True)
class IngestFileResult:
    file_id: str


@dataclass(frozen=True)
class ProcessAssetCommand:
    project_id: int
    asset_id: int
    asset_name: str
    chunker: str | None = None
    chunk_size: int = 1000
    overlap_size: int = 20


@dataclass(frozen=True)
class ProcessAssetResult:
    success: bool
    chunk_count: int = 0


@dataclass(frozen=True)
class ProcessProjectCommand:
    project_id: int
    chunker: str | None = None
    chunk_size: int | None = 1000
    overlap_size: int | None = 20
    do_reset: bool = False


@dataclass(frozen=True)
class ProcessedFile:
    file_name: str
    file_type: str
    outcome: str
    duration_seconds: float
    error: str | None = None


@dataclass(frozen=True)
class ProcessProjectResult:
    outcome: str
    total_no_files: int
    no_files_proceeds: int
    no_files_success: int
    no_records_added: int
    file_results: tuple[ProcessedFile, ...]
