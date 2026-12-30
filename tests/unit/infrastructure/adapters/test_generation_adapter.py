from types import SimpleNamespace

import pytest

from minirag.application.use_cases.rag.ports import ChatMessage
from minirag.infrastructure.adapters.generation_adapter import LLMAnswerGenerator


@pytest.mark.asyncio
async def test_answer_generator_maps_failed_generation_and_all_history_messages():
    class FakeGenerationClient:
        def __init__(self):
            self.constructed = []

        def construct_prompt(self, prompt, role):
            message = {"role": role, "content": prompt}
            self.constructed.append(message)
            return message

        async def generate_text(self, prompt, chat_history):
            self.call = {"prompt": prompt, "chat_history": chat_history}
            return SimpleNamespace(
                content=None,
                provider="provider",
                model="model",
                operation="generate_text",
                latency_ms=2.5,
                success=False,
                prompt_tokens=4,
                completion_tokens=0,
                total_tokens=4,
                error_message="provider unavailable",
            )

    client = FakeGenerationClient()
    result = await LLMAnswerGenerator(client).generate(
        prompt="question",
        chat_history=[
            ChatMessage(role="user", content="previous question"),
            ChatMessage(role="assistant", content="previous answer"),
        ],
    )

    assert result.content is None
    assert result.telemetry.success is False
    assert result.telemetry.error_message == "provider unavailable"
    assert result.telemetry.total_tokens == 4
    assert client.call == {
        "prompt": "question",
        "chat_history": client.constructed,
    }
    assert client.constructed == [
        {"role": "user", "content": "previous question"},
        {"role": "assistant", "content": "previous answer"},
    ]
