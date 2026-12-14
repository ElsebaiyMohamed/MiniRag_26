"""Evaluation-only Ollama transport exposing native model-load durations."""

import time

import httpx

from models.schemas import LLMResult


class OllamaEvaluationClient:
    def __init__(self, settings):
        self.settings = settings
        self.embedding_size = settings.EMBEDDING_MODEL_SIZE
        self.events = []
        self.client = httpx.AsyncClient(
            base_url=settings.OPENAI_API_URL.removesuffix("/").removesuffix("/v1"),
            timeout=settings.LLM_REQUEST_TIMEOUT_SEC,
        )

    async def close(self):
        await self.client.aclose()

    def construct_prompt(self, prompt, role):
        return {"role": role, "content": prompt}

    async def call(self, path, payload, operation, model):
        started = time.perf_counter()
        response = await self.client.post(path, json=payload)
        response.raise_for_status()
        data = response.json()
        wall_ms = (time.perf_counter() - started) * 1000
        load = data.get("load_duration")
        if not isinstance(load, (int, float)) or load < 0 or load / 1e6 > wall_ms:
            raise ValueError("Ollama did not return a valid model load duration")
        load_ms = load / 1e6
        self.events.append(
            {
                "operation": operation,
                "wall_ms": wall_ms,
                "load_ms": load_ms,
                "latency_ms": wall_ms - load_ms,
                "done_reason": data.get("done_reason"),
                "prompt_tokens": data.get("prompt_eval_count"),
                "completion_tokens": data.get("eval_count"),
            }
        )
        if operation == "embed_text":
            content = data["embeddings"]
            if any(len(vector) != self.embedding_size for vector in content):
                raise ValueError("Embedding dimension mismatch")
        else:
            content = data["message"].get("content", "")
        success = operation == "embed_text" or bool(content and content.strip())
        return LLMResult(
            content=content,
            provider="ollama",
            model=model,
            operation=operation,
            latency_ms=wall_ms - load_ms,
            success=success,
            error_message=None
            if success
            else "Empty generation answer; output budget may have been consumed by thinking",
            prompt_tokens=data.get("prompt_eval_count"),
            completion_tokens=data.get("eval_count"),
            total_tokens=(data.get("prompt_eval_count", 0) + data.get("eval_count", 0)),
        )

    async def embed_text(self, prompts, document_type=None):
        result = await self.call(
            "/api/embed",
            {
                "model": self.settings.EMBEDDING_MODEL_ID,
                "input": prompts,
                "truncate": False,
                "keep_alive": "10m",
            },
            "embed_text",
            self.settings.EMBEDDING_MODEL_ID,
        )
        if isinstance(prompts, str):
            result.content = result.content[0]
        return result

    async def generate_text(self, prompt, chat_history=None, **kwargs):
        return await self.call(
            "/api/chat",
            {
                "model": self.settings.GENERATION_MODEL_ID,
                "messages": [
                    *(chat_history or []),
                    self.construct_prompt(prompt, "user"),
                ],
                "stream": False,
                "keep_alive": "10m",
                "options": {
                    "num_predict": self.settings.DEAFAULT_MAX_OUTPUT_TOKENS,
                    "temperature": self.settings.GENERATION_DEFAULT_TEMPERATURE,
                },
            },
            "generate_text",
            self.settings.GENERATION_MODEL_ID,
        )

    def loading_ms(self, start=0):
        return sum(event["load_ms"] for event in self.events[start:])


def install(container, settings):
    client = OllamaEvaluationClient(settings)
    container.index_project.embedder.embedding_client = client
    container.search_project.query_embedder.embedding_client = client
    container.answer_question.answer_generator.generation_client = client
    return client
