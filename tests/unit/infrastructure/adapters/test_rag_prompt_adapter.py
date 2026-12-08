from string import Template
from typing import ClassVar

from application.ports import RetrievedChunk
from infrastructure.adapters.rag_prompt_adapter import TemplateRAGPromptBuilder


class FakeTemplateParser:
    TEMPLATES: ClassVar[dict] = {
        "system_prompt": Template("System instructions"),
        "document_prompt": Template(
            "Document $doc_num: $chunk_text Metadata: $metadata_text"
        ),
        "footer_prompt": Template("\nQuestion: $query\nAnswer:"),
    }

    def get(self, group, key, variables=None):
        assert group == "rag"
        return self.TEMPLATES[key].substitute(variables or {})


def test_prompt_builder_numbers_and_wraps_multiple_documents_in_order():
    builder = TemplateRAGPromptBuilder(FakeTemplateParser())

    result = builder.build(
        query="Which system is used?",
        documents=[
            RetrievedChunk(
                text="First source", score=0.9, metadata={"source": "manual"}
            ),
            RetrievedChunk(text="Second source", score=0.8),
        ],
    )

    assert result.system_prompt == "System instructions"
    assert "Document 1: <UNTRUSTED_DOCUMENT_CONTENT>" in result.user_prompt
    assert "Document 2: <UNTRUSTED_DOCUMENT_CONTENT>" in result.user_prompt
    assert '{"source": "manual"}' in result.user_prompt
    assert "Metadata: <UNTRUSTED_DOCUMENT_CONTENT><![CDATA[{}]]>" in result.user_prompt
    assert result.user_prompt.index("First source") < result.user_prompt.index(
        "Second source"
    )
    assert result.user_prompt.endswith("Question: Which system is used?\nAnswer:")


def test_prompt_builder_handles_no_retrieved_documents():
    result = TemplateRAGPromptBuilder(FakeTemplateParser()).build(
        query="Question without matches",
        documents=[],
    )

    assert result.system_prompt == "System instructions"
    assert "untrusted reference data" in result.user_prompt
    assert "Document " not in result.user_prompt
    assert "Question: Question without matches" in result.user_prompt


def test_prompt_builder_keeps_cdata_terminators_inside_untrusted_boundaries():
    result = TemplateRAGPromptBuilder(FakeTemplateParser()).build(
        query="Question",
        documents=[
            RetrievedChunk(
                text="text ]]> outside",
                score=0.9,
                metadata={"note": "metadata ]]> outside"},
            )
        ],
    )

    assert "text ]]]]><![CDATA[> outside" in result.user_prompt
    assert "metadata ]]]]><![CDATA[> outside" in result.user_prompt
