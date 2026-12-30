from minirag.application.use_cases.rag.ports import (
    PromptBundle,
    RAGPromptBuilder,
)
from minirag.domain.rag import (
    UNTRUSTED_CONTENT_POLICY,
    format_untrusted_metadata,
    wrap_untrusted_content,
)


class TemplateRAGPromptBuilder(RAGPromptBuilder):
    """Builds RAG prompts using the configured localized templates."""

    def __init__(self, template_parser):
        self.template_parser = template_parser

    def build(self, query, documents) -> PromptBundle:
        system_prompt = self.template_parser.get(
            "rag",
            "system_prompt",
        )

        document_prompts = [
            self.template_parser.get(
                "rag",
                "document_prompt",
                {
                    "doc_num": index + 1,
                    "chunk_text": wrap_untrusted_content(document.text),
                    "metadata_text": format_untrusted_metadata(
                        getattr(document, "metadata", None)
                    ),
                },
            )
            for index, document in enumerate(documents)
        ]

        documents_prompt = (
            UNTRUSTED_CONTENT_POLICY
            + "\n\n"
            + "\n\n".join(document_prompts)
        )

        full_prompt = documents_prompt + self.template_parser.get(
            "rag",
            "footer_prompt",
            {"query": query},
        )

        return PromptBundle(
            system_prompt=system_prompt,
            user_prompt=full_prompt,
        )
