"""
Writer: LifeLink Team

Shared exception types for the whole application.
"""

__all__ = ("ValidationError",)


class ValidationError(Exception):
    """A user-facing error caused by invalid input or a broken business rule.

    Every layer raises this single exception type for *expected* failures, so
    the UI can handle them in one place (see ``ui.feedback.run_action``).

    Attributes:
        field: Name of the offending field (for example ``"phone"``), or
            ``None`` when the error is not tied to a single field. The current
            UI shows ``str(error)`` in a dialog; callers that need form-level
            handling can use this value.
    """

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field
