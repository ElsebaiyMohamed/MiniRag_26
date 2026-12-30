"""LLM provider exports loaded on demand.

Provider SDKs are imported only when their corresponding provider is requested,
so an unavailable SDK does not prevent using or testing another provider.
"""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .cohere_provider import CohereProvider
    from .openai_provider import OpenAiProvider

__all__ = ["CohereProvider", "OpenAiProvider"]


def __getattr__(name: str) -> Any:
    if name == "CohereProvider":
        return import_module(".cohere_provider", __name__).CohereProvider
    if name == "OpenAiProvider":
        return import_module(".openai_provider", __name__).OpenAiProvider
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
