from minirag.application.use_cases.rag.ports import (
    AnswerGenerator,
    GenerationResult,
    GenerationTelemetry,
)


class LLMAnswerGenerator(AnswerGenerator):
    """Adapts the configured LLM provider to the answer-generation port."""

    def __init__(self, generation_client):
        self.generation_client = generation_client

    async def generate(self, prompt, chat_history) -> GenerationResult:
        provider_chat_history = [
            self.generation_client.construct_prompt(
                prompt=message.content,
                role=message.role,
            )
            for message in chat_history
        ]

        result = await self.generation_client.generate_text(
            prompt=prompt,
            chat_history=provider_chat_history,
        )

        telemetry = GenerationTelemetry(
            provider=result.provider,
            model=result.model,
            operation=result.operation,
            latency_ms=result.latency_ms,
            success=result.success,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            error_message=result.error_message,
        )

        return GenerationResult(
            content=result.content,
            telemetry=telemetry,
        )