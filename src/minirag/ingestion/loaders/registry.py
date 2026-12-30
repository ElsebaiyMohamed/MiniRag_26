from pathlib import Path

from minirag.application.errors import ApplicationError, ErrorCode
from .base import DocumentLoader


class LoaderRegistry:
    def __init__(self):
        self._loaders: dict[str, DocumentLoader] = {}
        self._disabled_extensions: dict[str, str] = {}

    def register(self, loader: DocumentLoader) -> None:
        normalized_extensions = [
            extension.lower() for extension in loader.extensions
        ]

        for extension in loader.extensions:
            if not extension.lower().startswith("."):
                raise ValueError(
                    f"Loader extensions must start with '.': {extension}"
                )

        if len(normalized_extensions) != len(set(normalized_extensions)):
            raise ValueError("A loader cannot declare the same extension twice")

        for extension in normalized_extensions:
            if extension in self._loaders:
                raise ValueError(
                    f"A loader is already registered for {extension}"
                )
            if extension in self._disabled_extensions:
                raise ValueError(
                    f"Cannot register a disabled extension: {extension}"
                )

        # Validate the complete registration before mutating the registry.
        for extension in normalized_extensions:
            self._loaders[extension] = loader

    def mark_disabled(self, extension: str, reason: str) -> None:
        normalized_extension = extension.lower()

        if not normalized_extension.startswith("."):
            raise ValueError(
                f"Loader extensions must start with '.': {extension}"
            )

        if normalized_extension in self._loaders:
            raise ValueError(
                f"Cannot disable a registered extension: {normalized_extension}"
            )

        if normalized_extension in self._disabled_extensions:
            raise ValueError(
                f"Extension is already marked disabled: {normalized_extension}"
            )

        self._disabled_extensions[normalized_extension] = reason

    def disabled_extensions(self) -> dict[str, str]:
        return dict(self._disabled_extensions)

    def for_path(self, path: Path) -> DocumentLoader:
        extension = path.suffix.lower()
        loader = self._loaders.get(extension)

        if loader is None:
            raise ApplicationError(
                ErrorCode.UNSUPPORTED_UPLOAD_TYPE,
                f"No loader registered for extension: {extension}",
            )

        return loader

    def supported_extensions(self) -> set[str]:
        return set(self._loaders.keys())

    def supported_mime_types(self) -> set[str]:
        return {
            mime_type.lower()
            for loader in self._loaders.values()
            for mime_type in loader.mime_types
        }