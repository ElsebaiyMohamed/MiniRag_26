from minirag.helpers import Settings
from minirag.models.enums import LLMEnum


class LLMProviderFactory:
    def __init__(self, config: Settings):
        self.config = config

    def create(self, provider: str):
        if provider == LLMEnum.OPENAI.value:
            from .providers.openai_provider import OpenAiProvider

            return OpenAiProvider(
                api_key=self.config.OPENAI_API_KEY.get_secret_value() if self.config.OPENAI_API_KEY else "",
                api_url=self.config.OPENAI_API_URL,
                default_max_char=self.config.INPUT_DEFAULT_MAX_CHAR,
                default_output_max_tokens=self.config.DEAFAULT_MAX_OUTPUT_TOKENS,
                default_generation_temperature=self.config.GENERATION_DEFAULT_TEMPERATURE,
                request_timeout_sec=self.config.LLM_REQUEST_TIMEOUT_SEC
            )
        elif provider == LLMEnum.COHERE.value:
            from .providers.cohere_provider import CohereProvider

            return CohereProvider(
                api_key=self.config.COHERE_API_KEY.get_secret_value() if self.config.COHERE_API_KEY else "",
                default_max_char=self.config.INPUT_DEFAULT_MAX_CHAR,
                default_output_max_tokens=self.config.DEAFAULT_MAX_OUTPUT_TOKENS,
                default_generation_temperature=self.config.GENERATION_DEFAULT_TEMPERATURE,
                request_timeout_sec=self.config.LLM_REQUEST_TIMEOUT_SEC
            )
        else:
            raise ValueError(f"Unsupported LLM provider '{provider}'. Supported: OPENAI, COHERE")
