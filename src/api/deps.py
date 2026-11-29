from fastapi import Depends, Request

from application.use_cases.answer_question import AnswerQuestion
from application.use_cases.index_project import IndexProject
from application.use_cases.ingest_file import IngestFile
from application.use_cases.get_available_formats import GetAvailableFormats
from application.use_cases.process_project import ProcessProject
from application.use_cases.search_project import SearchProject
from bootstrap.container import Container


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
