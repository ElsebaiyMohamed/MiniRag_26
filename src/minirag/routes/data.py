from fastapi import APIRouter, Depends, UploadFile, status
from fastapi.responses import JSONResponse

from minirag.api.auth import require_api_key
from minirag.api.deps import get_ingest_file_use_case, get_process_project_use_case
from minirag.api.responses import process_response, upload_response
from minirag.application.use_cases.ingest_file import IngestFile, IngestFileCommand
from minirag.application.use_cases.process_project import (
    ProcessProject,
    ProcessProjectCommand,
)
from minirag.models.enums import ResponseSignal
from minirag.models.schemas import ProcessRequest
from minirag.utils.metrics import DOCUMENT_PROCESSING_DURATION

data_router = APIRouter(
    prefix="/api/v1/data",
    tags=["v1", "data"],
    dependencies=[Depends(require_api_key)],
)


@data_router.post(
    "/upload/{project_id}",
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "The upload type or size is not supported.",
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "signal": {
                                "type": "string",
                                "enum": [
                                    ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value,
                                    ResponseSignal.FILE_SIZE_EXCEEDED.value,
                                ],
                            }
                        },
                        "required": ["signal"],
                    }
                }
            },
        },
        status.HTTP_409_CONFLICT: {
            "description": "The generated stored filename already exists for this project."
        },
        status.HTTP_500_INTERNAL_SERVER_ERROR: {
            "description": "The uploaded file could not be stored."
        },
    },
)
async def upload(
    project_id: int,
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
        status.HTTP_400_BAD_REQUEST: {
            "description": "Chunk size and overlap are outside the supported range.",
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "signal": {
                                "type": "string",
                                "enum": [ResponseSignal.INVALID_CHUNK_PARAMS.value],
                            }
                        },
                        "required": ["signal"],
                    }
                }
            },
        }
    },
)
async def process_endpoint(
    project_id: int,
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
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"signal": ResponseSignal.INVALID_CHUNK_PARAMS.value},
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
    return process_response(result)
