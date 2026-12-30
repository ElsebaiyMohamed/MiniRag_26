import sys
from types import ModuleType, SimpleNamespace

import pytest
from pydantic import SecretStr

from minirag.models.enums import LLMEnum
from minirag.stores.llm.llm_provider_factory import LLMProviderFactory


@pytest.fixture
def settings():
    return SimpleNamespace(
        OPENAI_API_KEY=SecretStr("openai-key"),
        OPENAI_API_URL="https://openai.example/v1",
        COHERE_API_KEY=SecretStr("cohere-key"),
        INPUT_DEFAULT_MAX_CHAR=1200,
        DEAFAULT_MAX_OUTPUT_TOKENS=256,
        GENERATION_DEFAULT_TEMPERATURE=0.25,
        LLM_REQUEST_TIMEOUT_SEC=8.5,
    )


@pytest.mark.parametrize(
    ("provider_name", "module_name", "class_name", "expected_kwargs"),
    [
        (
            LLMEnum.OPENAI.value,
            "minirag.stores.llm.providers.openai_provider",
            "OpenAiProvider",
            {
                "api_key": "openai-key",
                "api_url": "https://openai.example/v1",
                "default_max_char": 1200,
                "default_output_max_tokens": 256,
                "default_generation_temperature": 0.25,
                "request_timeout_sec": 8.5,
            },
        ),
        (
            LLMEnum.COHERE.value,
            "minirag.stores.llm.providers.cohere_provider",
            "CohereProvider",
            {
                "api_key": "cohere-key",
                "default_max_char": 1200,
                "default_output_max_tokens": 256,
                "default_generation_temperature": 0.25,
                "request_timeout_sec": 8.5,
            },
        ),
    ],
)
def test_factory_selects_provider_and_forwards_configuration(
    settings, monkeypatch, provider_name, module_name, class_name, expected_kwargs
):
    captured = {}

    class FakeProvider:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    module = ModuleType(module_name)
    setattr(module, class_name, FakeProvider)
    monkeypatch.setitem(sys.modules, module_name, module)

    provider = LLMProviderFactory(settings).create(provider_name)

    assert isinstance(provider, FakeProvider)
    assert captured == expected_kwargs


def test_factory_rejects_unsupported_provider(settings):
    with pytest.raises(ValueError, match="Unsupported LLM provider 'UNKNOWN'"):
        LLMProviderFactory(settings).create("UNKNOWN")
