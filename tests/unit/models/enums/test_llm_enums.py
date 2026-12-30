"""Contract tests for LLM provider and message-role enums."""

from minirag.models.enums import CohereEnum, DocumentTypeEnum, LLMEnum, OpenAIEnum


def test_llm_provider_values_are_stable():
    assert {member.name: member.value for member in LLMEnum} == {
        "OPENAI": "OPENAI",
        "COHERE": "COHERE",
    }


def test_openai_message_roles_are_stable():
    assert {member.name: member.value for member in OpenAIEnum} == {
        "SYSTEM": "system",
        "USER": "user",
        "ASSISTANT": "assistant",
    }


def test_cohere_roles_and_input_types_are_stable():
    assert {member.name: member.value for member in CohereEnum} == {
        "SYSTEM": "system",
        "USER": "user",
        "ASSISTANT": "assistant",
        "DOCUMENT": "search_document",
        "QUERY": "search_query",
    }


def test_document_type_values_are_stable():
    assert {member.name: member.value for member in DocumentTypeEnum} == {
        "DOCUMENT": "document",
        "QUERY": "query",
    }
