from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, UploadFile, status
from fastapi.responses import JSONResponse

from minirag.api.auth import require_api_key
from minirag.api.deps import get_ingest_file_use_case, get_process_project_use_case
from minirag.api.handlers import PROBLEM_MEDIA_TYPE
from minirag.api.responses import process_response, upload_response
from minirag.application.errors import ApplicationError, ErrorCode
from minirag.application.use_cases.ingest_file import IngestFile, IngestFileCommand
from minirag.application.use_cases.process_project import (
    ProcessProject,
    ProcessProjectCommand,
)
from minirag.models.schemas import ProcessRequest
from minirag.utils.metrics import DOCUMENT_PROCESSING_DURATION

_PROBLEM_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"type": "string"},
        "title": {"type": "string"},
        "status": {"type": "integer"},
        "detail": {"type": "string"},
        "instance": {"type": "string"},
        "code": {"type": "string"},
    },
    "required": ["type", "title", "status", "detail", "instance", "code"],
}


def _problem_doc(description: str) -> dict[str, object]:
    return {
        "description": description,
        "content": {PROBLEM_MEDIA_TYPE: {"schema": _PROBLEM_SCHEMA}},
    }


data_router = APIRouter(
    prefix="/api/v1/data",
    tags=["v1", "data"],
    dependencies=[Depends(require_api_key)],
)


@data_router.post(
    "/upload/{project_id}",
    responses={
        status.HTTP_400_BAD_REQUEST: _problem_doc(
            "The upload type or size is not supported."
        ),
        status.HTTP_409_CONFLICT: _problem_doc(
            "The generated stored filename already exists for this project."
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: _problem_doc(
            "The uploaded file could not be stored."
        ),
    },
)
async def upload(
    project_id: Annotated[int, Path(gt=0)],
    file: UploadFile,
    use_case: IngestFile = Depends(get_ingest_file_use_case),
) -> JSONResponse:
    result = await use_case.execute(
        IngestFileCommand(project_id=project_id, file=file)
    )
    return upload_response(result)


@data_router.post(
    "/process/{project_id}",
    responses={
        status.HTTP_400_BAD_REQUEST: _problem_doc(
            "Chunk size and overlap are outside the supported range."
        ),
        status.HTTP_404_NOT_FOUND: _problem_doc(
            "Project not found or no uploaded files exist for the project."
        ),
    },
)
async def process_endpoint(
    project_id: Annotated[int, Path(gt=0)],
    request: Request,
    process_request: ProcessRequest,
    use_case: ProcessProject = Depends(get_process_project_use_case),
) -> JSONResponse:
    if (
        process_request.chunk_size is None
        or process_request.overlap_size is None
        or process_request.chunk_size <= 0
        or process_request.overlap_size < 0
        or process_request.overlap_size >= process_request.chunk_size
    ):
        raise ApplicationError(
            ErrorCode.INVALID_CHUNK_PARAMS,
            "Chunk size must be positive and overlap size must be between 0 and chunk size.",
        )

    result = await use_case.execute(
        ProcessProjectCommand(
            project_id=project_id,
            chunker=process_request.chunker,
            chunk_size=process_request.chunk_size,
            overlap_size=process_request.overlap_size,
            do_reset=bool(process_request.do_reset),
        )
    )
    for file_result in result.file_results:
        DOCUMENT_PROCESSING_DURATION.labels(
            file_type=file_result.file_type,
            outcome=file_result.outcome,
        ).observe(file_result.duration_seconds)
    return process_response(result, instance=request.url.path)
