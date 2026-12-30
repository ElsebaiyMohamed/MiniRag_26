from dataclasses import dataclass

from minirag.application.use_cases.ingestion.ports import LoaderResolver


@dataclass(frozen=True)
class DisabledFormat:
    extension: str
    reason: str


@dataclass(frozen=True)
class AvailableFormatsResult:
    supported: tuple[str, ...]
    disabled: tuple[DisabledFormat, ...]
    not_implemented: tuple[str, ...]


class GetAvailableFormats:
    """Reports supported, disabled, and not-yet-implemented formats."""

    NOT_IMPLEMENTED_FORMATS: tuple[str, ...] = ()

    def __init__(self, loader_resolver: LoaderResolver):
        self.loader_resolver = loader_resolver

    def execute(self) -> AvailableFormatsResult:
        disabled_extensions = self.loader_resolver.disabled_extensions()

        return AvailableFormatsResult(
            supported=tuple(sorted(self.loader_resolver.supported_extensions())),
            disabled=tuple(
                DisabledFormat(extension=extension, reason=reason)
                for extension, reason in sorted(disabled_extensions.items())
            ),
            not_implemented=tuple(sorted(self.NOT_IMPLEMENTED_FORMATS)),
        )
