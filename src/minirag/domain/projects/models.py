from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Literal


class AssetType(StrEnum):
    FILE = "file"
    URL = "url"


class AssetStatus(IntEnum):
    UPLOADED = 0
    CHUNKED = 1
    INDEXED = 2


@dataclass(frozen=True)
class ProjectAssetSummary:
    asset_id: int
    asset_status: int


@dataclass(frozen=True)
class ProjectStatusSnapshot:
    total_files: int
    uploaded_files: int
    chunked_files: int
    indexed_files: int

    def to_dict(self) -> dict[str, int]:
        return {
            "total_files": self.total_files,
            "uploaded_files": self.uploaded_files,
            "chunked_files": self.chunked_files,
            "indexed_files": self.indexed_files,
        }


ProcessingOutcome = Literal["no_files", "already_processed", "ready"]
IndexingOutcome = Literal[
    "no_files",
    "needs_chunking",
    "nothing_to_index",
    "ready",
]


@dataclass(frozen=True)
class ProcessingSelectionPlan:
    outcome: ProcessingOutcome
    reset_asset_ids: tuple[int, ...]
    delete_project_chunks: bool
    selected_asset_ids: tuple[int, ...]


@dataclass(frozen=True)
class IndexingSelectionPlan:
    outcome: IndexingOutcome
    status_before_run: ProjectStatusSnapshot
    reset_asset_ids: tuple[int, ...]
    selected_asset_ids: tuple[int, ...]
    should_create_collection: bool
