import asyncio

import pytest

from minirag.application.errors import (
    ApplicationError,
    DocumentLoadError,
    ErrorCode,
)
from minirag.application.use_cases.ingestion.ports import ProjectAsset
from minirag.application.use_cases.ingestion.process_project import ProcessProject
from minirag.application.use_cases.ingestion.views import (
    ProcessAssetResult,
    ProcessProjectCommand,
)
from minirag.domain.projects.models import AssetStatus


class FakeProjectRepository:
    def __init__(self, exists=True):
        self.project_exists = exists

    async def exists(self, project_id):
        return self.project_exists


class FakeAssetRepository:
    def __init__(self, assets):
        self.assets = assets
        self.status_updates = []

    async def get_project_assets(self, project_id, asset_type):
        assert project_id == 7
        assert asset_type == "file"
        return list(self.assets)

    async def set_status(self, asset_id, status):
        self.status_updates.append((asset_id, status))


class FakeChunkRepository:
    def __init__(self):
        self.deleted_projects = []

    async def delete_project(self, project_id):
        self.deleted_projects.append(project_id)
        return 3


class FakeProcessAsset:
    def __init__(self, results):
        self.results = results
        self.calls = []

    async def execute(self, command):
        self.calls.append(command)
        result = self.results.get(command.asset_id)
        if isinstance(result, Exception):
            raise result
        return result


class FakeLoaderRegistry:
    def supported_extensions(self):
        return {".txt", ".md"}


@pytest.fixture
def build_use_case():
    def factory(assets, results, *, project_exists=True):
        project_repository = FakeProjectRepository(project_exists)
        asset_repository = FakeAssetRepository(assets)
        chunk_repository = FakeChunkRepository()
        process_asset = FakeProcessAsset(results)
        use_case = ProcessProject(
            project_repository=project_repository,
            asset_repository=asset_repository,
            chunk_repository=chunk_repository,
            process_asset=process_asset,
            loader_registry=FakeLoaderRegistry(),
            processing_semaphore=asyncio.Semaphore(2),
        )
        return use_case, asset_repository, chunk_repository, process_asset

    return factory


def asset(asset_id, name, status):
    return ProjectAsset(
        asset_id=asset_id,
        asset_name=name,
        asset_status=status,
    )


@pytest.mark.asyncio
async def test_process_project_processes_only_uploaded_assets(build_use_case):
    assets = [
        asset(1, "one.txt", AssetStatus.UPLOADED.value),
        asset(2, "two.md", AssetStatus.CHUNKED.value),
    ]
    use_case, _assets, _chunks, processor = build_use_case(
        assets,
        {1: ProcessAssetResult(success=True, chunk_count=4)},
    )

    result = await use_case.execute(ProcessProjectCommand(project_id=7))

    assert result.outcome == "processed"
    assert result.total_no_files == 2
    assert result.no_files_proceeds == 1
    assert result.no_files_success == 1
    assert result.no_records_added == 4
    assert len(processor.calls) == 1
    assert processor.calls[0].asset_id == 1
    assert result.file_results[0].file_type == "txt"
    assert result.file_results[0].outcome == "success"
    assert result.file_results[0].file_name == "one.txt"
    assert result.file_results[0].error is None


@pytest.mark.asyncio
async def test_process_project_reset_requeues_assets_and_deletes_chunks(
    build_use_case,
):
    assets = [
        asset(1, "one.txt", AssetStatus.INDEXED.value),
        asset(2, "two.unknown", AssetStatus.CHUNKED.value),
    ]
    use_case, asset_repository, chunk_repository, processor = build_use_case(
        assets,
        {
            1: ProcessAssetResult(success=True, chunk_count=2),
            2: ProcessAssetResult(success=False),
        },
    )

    result = await use_case.execute(
        ProcessProjectCommand(project_id=7, do_reset=True)
    )

    assert asset_repository.status_updates == [
        (1, AssetStatus.UPLOADED.value),
        (2, AssetStatus.UPLOADED.value),
    ]
    assert chunk_repository.deleted_projects == [7]
    assert [call.asset_id for call in processor.calls] == [1, 2]
    assert result.no_files_proceeds == 2
    assert result.no_files_success == 1
    assert result.no_records_added == 2
    assert result.file_results[1].file_type == "other"


@pytest.mark.asyncio
async def test_process_project_returns_no_files_and_already_processed(
    build_use_case,
):
    empty_use_case, *_ = build_use_case([], {})
    empty_result = await empty_use_case.execute(
        ProcessProjectCommand(project_id=7)
    )
    assert empty_result.outcome == "no_files"

    done_use_case, *_ = build_use_case(
        [asset(1, "one.txt", AssetStatus.CHUNKED.value)],
        {},
    )
    done_result = await done_use_case.execute(
        ProcessProjectCommand(project_id=7)
    )
    assert done_result.outcome == "already_processed"
    assert done_result.total_no_files == 1
    assert done_result.no_files_proceeds == 0


@pytest.mark.asyncio
async def test_process_project_continues_after_an_asset_failure(build_use_case):
    assets = [
        asset(1, "one.txt", AssetStatus.UPLOADED.value),
        asset(2, "two.txt", AssetStatus.UPLOADED.value),
    ]
    use_case, *_ = build_use_case(
        assets,
        {
            1: RuntimeError("loader failed"),
            2: ProcessAssetResult(success=True, chunk_count=1),
        },
    )

    result = await use_case.execute(ProcessProjectCommand(project_id=7))

    assert result.no_files_proceeds == 2
    assert result.no_files_success == 1
    assert [item.outcome for item in result.file_results] == [
        "failure",
        "success",
    ]


@pytest.mark.asyncio
async def test_process_project_rejects_unknown_project(build_use_case):
    use_case, *_ = build_use_case([], {}, project_exists=False)

    with pytest.raises(ApplicationError) as exc_info:
        await use_case.execute(ProcessProjectCommand(project_id=7))
    assert exc_info.value.code is ErrorCode.PROJECT_NOT_FOUND

@pytest.mark.asyncio
async def test_process_project_exposes_document_load_error(build_use_case):
    assets = [
        asset(1, "broken.csv", AssetStatus.UPLOADED.value),
        asset(2, "valid.txt", AssetStatus.UPLOADED.value),
    ]
    use_case, *_ = build_use_case(
        assets,
        {
            1: DocumentLoadError("CSV file is malformed."),
            2: ProcessAssetResult(success=True, chunk_count=2),
        },
    )

    result = await use_case.execute(ProcessProjectCommand(project_id=7))

    assert result.no_files_proceeds == 2
    assert result.no_files_success == 1

    failed_file, successful_file = result.file_results

    assert failed_file.file_name == "broken.csv"
    assert failed_file.outcome == "failure"
    assert failed_file.error == "CSV file is malformed."

    assert successful_file.file_name == "valid.txt"
    assert successful_file.outcome == "success"
    assert successful_file.error is None


@pytest.mark.asyncio
async def test_process_project_hides_unexpected_exception_details(
    build_use_case,
):
    assets = [
        asset(1, "broken.txt", AssetStatus.UPLOADED.value),
    ]
    use_case, *_ = build_use_case(
        assets,
        {1: RuntimeError("database password leaked")},
    )

    result = await use_case.execute(ProcessProjectCommand(project_id=7))

    assert result.file_results[0].error == "File processing failed."
    assert "database password leaked" not in result.file_results[0].error