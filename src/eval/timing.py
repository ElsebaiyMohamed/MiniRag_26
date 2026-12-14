"""Evaluation-only port timers; application/API contracts remain unchanged."""

import time
from contextvars import ContextVar

from eval.report import latency_summary


class TimedPort:
    def __init__(self, target, methods, recorder):
        self.target = target
        self.methods = methods
        self.recorder = recorder

    def __getattr__(self, name):
        method = getattr(self.target, name)
        if name not in self.methods:
            return method

        async def measured(*args, **kwargs):
            started = time.perf_counter()
            load_start = self.recorder.loading_ms()
            try:
                return await method(*args, **kwargs)
            finally:
                self.recorder.events.append(
                    {
                        "operation": self.methods[name],
                        "language": self.recorder.language,
                        "latency_ms": max(
                            0,
                            (time.perf_counter() - started) * 1000
                            - (self.recorder.loading_ms() - load_start),
                        ),
                    }
                )

        return measured


class LanguageChunks:
    def __init__(self, target, recorder, source_languages):
        self.target = target
        self.recorder = recorder
        self.source_languages = source_languages

    def __getattr__(self, name):
        return getattr(self.target, name)

    async def get_page(self, **kwargs):
        chunks = await self.target.get_page(**kwargs)
        if chunks:
            languages = {
                self.source_languages.get(
                    str(chunk.metadata.get("source", ""))
                    .replace("\\", "/")
                    .rsplit("/", 1)[-1],
                    "unknown",
                )
                for chunk in chunks
            }
            self.recorder.language = (
                next(iter(languages)) if len(languages) == 1 else "mixed"
            )
        return chunks


class PipelineTiming:
    def __init__(self):
        self.events = []
        self.loading_ms = lambda: 0
        self._language = ContextVar("evaluation_language", default="shared")

    @property
    def language(self):
        return self._language.get()

    @language.setter
    def language(self, value):
        self._language.set(value)

    def source_language(self, source):
        return self.source_languages.get(
            str(source).replace("\\", "/").rsplit("/", 1)[-1], "unknown"
        )

    def instrument_processing(self, use_case, source_languages):
        self.source_languages = source_languages
        use_case.loader_registry = TimedLoaderRegistry(use_case.loader_registry, self)
        use_case.chunker_factory = TimedChunkerFactory(use_case.chunker_factory, self)

    def instrument_indexing(self, use_case, source_languages):
        use_case.chunk_repository = LanguageChunks(
            use_case.chunk_repository, self, source_languages
        )
        use_case.embedder = TimedPort(
            use_case.embedder, {"embed": "document_embedding"}, self
        )
        use_case.vector_store = TimedPort(
            use_case.vector_store,
            {
                "create_collection": "vector_collection_setup",
                "delete_asset_vectors": "vector_cleanup",
                "insert_many": "vector_insert",
            },
            self,
        )

    def instrument_search(self, use_case):
        use_case.vector_store = TimedPort(
            use_case.vector_store, {"search": "vector_retrieval"}, self
        )

    def elapsed(self, operation, start=0):
        values = [
            event["latency_ms"]
            for event in self.events[start:]
            if event["operation"] == operation
        ]
        return sum(values) if values else None

    def summary(self):
        result = {}
        for operation in (
            "file_load",
            "file_chunk",
            "document_embedding",
            "vector_collection_setup",
            "vector_cleanup",
            "vector_insert",
        ):
            events = [event for event in self.events if event["operation"] == operation]
            groups = {"all": events}
            if operation in (
                "file_load",
                "file_chunk",
                "document_embedding",
                "vector_insert",
            ):
                groups.update(
                    {
                        lang: [event for event in events if event["language"] == lang]
                        for lang in ("en", "ar", "unknown", "mixed")
                    }
                )
            result[operation] = {}
            for lang, items in groups.items():
                values = [item["latency_ms"] for item in items]
                result[operation][lang] = {
                    **latency_summary(values),
                    "total_ms": sum(values) if values else None,
                }
        return result


class TimedLoaderRegistry:
    def __init__(self, target, recorder):
        self.target, self.recorder = target, recorder

    def for_path(self, path):
        loader = self.target.for_path(path)
        recorder = self.recorder

        class Loader:
            def load(self, file_path):
                recorder.language = recorder.source_language(file_path)
                started = time.perf_counter()
                try:
                    return list(loader.load(file_path))
                finally:
                    recorder.events.append(
                        {
                            "operation": "file_load",
                            "language": recorder.language,
                            "latency_ms": (time.perf_counter() - started) * 1000,
                        }
                    )

        return Loader()


class TimedChunkerFactory:
    def __init__(self, target, recorder):
        self.target, self.recorder = target, recorder

    def get_chunker(self, **kwargs):
        chunker = self.target.get_chunker(**kwargs)
        recorder = self.recorder

        class Chunker:
            def chunk(self, documents, **options):
                started = time.perf_counter()
                try:
                    return chunker.chunk(documents, **options)
                finally:
                    recorder.events.append(
                        {
                            "operation": "file_chunk",
                            "language": recorder.language,
                            "latency_ms": (time.perf_counter() - started) * 1000,
                        }
                    )

        return Chunker()
