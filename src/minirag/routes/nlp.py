from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from fastapi.responses import JSONResponse

from minirag.api.auth import require_api_key
from minirag.api.deps import (
    get_answer_question_use_case,
    get_index_project_use_case,
    get_search_project_use_case,
)
from minirag.api.responses import answer_response, index_response, search_response
from minirag.application.use_cases.rag.answer_question import AnswerQuestion
from minirag.application.use_cases.rag.views import AnswerQuestionCommand
from minirag.application.use_cases.indexing.index_project import IndexProject
from minirag.application.use_cases.indexing.views import IndexProjectCommand
from minirag.application.use_cases.rag.search_project import SearchProject
from minirag.application.use_cases.rag.views import SearchProjectCommand
from minirag.models.schemas import PushRequest, SearchRequest

nlp_router = APIRouter(
    prefix="/api/v1/nlp",
    tags=["v1", "nlp"],
    dependencies=[Depends(require_api_key)],
)


@nlp_router.post("/index/push/{project_id}")
async def index_project(
    project_id: Annotated[int, Path(gt=0)],
    request: Request,
    push_request: PushRequest,
    use_case: IndexProject = Depends(get_index_project_use_case),
) -> JSONResponse:
    result = await use_case.execute(
        IndexProjectCommand(
            project_id=project_id,
            do_reset=bool(push_request.do_reset),
        )
    )
    return index_response(result, instance=request.url.path)


@nlp_router.post("/index/search/{project_id}")
async def index_search(
    project_id: Annotated[int, Path(gt=0)],
    request: Request,
    search_request: SearchRequest,
    use_case: SearchProject = Depends(get_search_project_use_case),
) -> JSONResponse:
    result = await use_case.execute(
        SearchProjectCommand(
            project_id=project_id,
            text=search_request.text,
            limit=search_request.limit,
        )
    )
    return search_response(result, instance=request.url.path)


@nlp_router.post("/index/answer/{project_id}")
async def index_answer(
    project_id: Annotated[int, Path(gt=0)],
    request: Request,
    search_request: SearchRequest,
    use_case: AnswerQuestion = Depends(get_answer_question_use_case),
) -> JSONResponse:
    result = await use_case.execute(
        AnswerQuestionCommand(
            project_id=project_id,
            text=search_request.text,
            limit=search_request.limit,
        )
    )
    return answer_response(
        result,
        debug=search_request.debug,
        instance=request.url.path,
    )
