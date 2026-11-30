from dataclasses import dataclass

from application.ports import LoaderResolver


@dataclass(frozen=True)
class DisabledFormat:
    extension: str
    reason: str


@dataclass(frozen=True)
class AvailableFormatsResult:
    supported: list[str]
    disabled: list[DisabledFormat]
    not_implemented: list[str]


class GetAvailableFormats:
    """Reports implemented, available, and unavailable document formats."""

    NOT_IMPLEMENTED_FORMATS = (
        ".docx",
        ".xlsx",
        ".epub",
        ".csv",
    )

    def __init__(self, loader_resolver: LoaderResolver):
        self.loader_resolver = loader_resolver

    def execute(self) -> AvailableFormatsResult:
        disabled_extensions = self.loader_resolver.disabled_extensions()

        return AvailableFormatsResult(
            supported=sorted(self.loader_resolver.supported_extensions()),
            disabled=[
                DisabledFormat(extension=extension, reason=reason)
                for extension, reason in sorted(
                    disabled_extensions.items()
                )
            ],
            not_implemented=sorted(
                self.NOT_IMPLEMENTED_FORMATS
            ),
        )