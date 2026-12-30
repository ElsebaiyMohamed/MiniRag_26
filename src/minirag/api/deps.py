from fastapi import Depends, Request

from minirag.application.use_cases.rag.answer_question import AnswerQuestion
from minirag.application.use_cases.indexing.index_project import IndexProject
from minirag.application.use_cases.ingestion.ingest_file import IngestFile
from minirag.application.use_cases.get_available_formats import GetAvailableFormats
from minirag.application.use_cases.ingestion.process_project import ProcessProject
from minirag.application.use_cases.rag.search_project import SearchProject
from minirag.bootstrap.container import Container


def get_container(request: Request) -> Container:
    return request.state.container

def get_available_formats_use_case(
    container: Container = Depends(get_container),
) -> GetAvailableFormats:
    return container.get_available_formats

def get_ingest_file_use_case(
    container: Container = Depends(get_container),
) -> IngestFile:
    return container.ingest_file


def get_process_project_use_case(
    container: Container = Depends(get_container),
) -> ProcessProject:
    return container.process_project


def get_index_project_use_case(
    container: Container = Depends(get_container),
) -> IndexProject:
    return container.index_project


def get_search_project_use_case(
    container: Container = Depends(get_container),
) -> SearchProject:
    return container.search_project


def get_answer_question_use_case(
    container: Container = Depends(get_container),
) -> AnswerQuestion:
    return container.answer_question
