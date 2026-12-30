import pytest

from minirag.stores.llm.templates.template_parser import TemplateParser


@pytest.mark.parametrize(
    ("language", "expected_document", "expected_content", "expected_question"),
    [
        ("en", "Document No: 3", "Content: source text", "Question:"),
        ("ar", "المستند رقم: 3", "المحتوى: نص المصدر", "السؤال:"),
    ],
)
def test_real_rag_locale_templates_render_required_variables(
    language, expected_document, expected_content, expected_question
):
    parser = TemplateParser(language=language)

    document = parser.get(
        "rag", "document_prompt", {"doc_num": 3,
                                   "chunk_text": "نص المصدر" if language == "ar" else
                                   "source text",
                                   "metadata_text": "{}"
                                   }
    )
    footer = parser.get("rag", "footer_prompt", {"query": "test query"})
    system = parser.get("rag", "system_prompt")

    assert parser.language == language
    assert expected_document in document
    assert expected_content in document
    assert expected_question in footer
    assert "test query" in footer
    assert system
    if language == "en":
        assert "Answer only from the provided context" in system
        assert "Cite source and page references" in system
    else:
        assert "أجب اعتمادا على السياق المقدم فقط" in system
        assert "اذكر المصدر ورقم الصفحة" in system


def test_template_parser_switches_between_real_locales():
    parser = TemplateParser(language="en")

    english_prompt = parser.get("rag", "system_prompt")
    parser.set_language("ar")
    arabic_prompt = parser.get("rag", "system_prompt")

    assert "You are an assistant" in english_prompt
    assert "أنت مساعد" in arabic_prompt
    assert parser.language == "ar"


def test_locale_template_substitution_requires_all_referenced_variables():
    parser = TemplateParser(language="en")

    with pytest.raises(KeyError, match="doc_num"):
        parser.get("rag", "document_prompt", {"chunk_text": "missing number"})
