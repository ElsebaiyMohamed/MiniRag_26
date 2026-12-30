class ProjectLifecycleError(Exception):
    """Base exception for project asset lifecycle invariant violations."""


class InvalidAssetTransitionError(ProjectLifecycleError):
    """Raised when an asset status transition violates lifecycle rules."""

    def __init__(self, current_status: int, target_status: int) -> None:
        self.current_status = current_status
        self.target_status = target_status
        super().__init__(
            f"Invalid asset status transition: {current_status} -> {target_status}."
        )
