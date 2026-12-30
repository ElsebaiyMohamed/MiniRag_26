from types import SimpleNamespace

import pytest

from minirag.api import deps


def test_get_container_returns_request_state_container():
    container = object()
    request = SimpleNamespace(state=SimpleNamespace(container=container))

    assert deps.get_container(request) is container


@pytest.mark.parametrize(
    ("provider", "attribute"),
    [
        (deps.get_available_formats_use_case, "get_available_formats"),
        (deps.get_ingest_file_use_case, "ingest_file"),
        (deps.get_process_project_use_case, "process_project"),
        (deps.get_index_project_use_case, "index_project"),
        (deps.get_search_project_use_case, "search_project"),
        (deps.get_answer_question_use_case, "answer_question"),
    ],
)
def test_use_case_dependencies_return_container_instances(provider, attribute):
    use_case = object()
    container = SimpleNamespace(**{attribute: use_case})

    assert provider(container) is use_case
