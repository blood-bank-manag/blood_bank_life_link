"""
Writer: LifeLink Team

Shared exception types for the whole application.
"""


class ValidationError(Exception):
    """Raised when user input or a business rule is invalid.

    Every layer raises this single exception type for expected failures, so
    the UI can handle all of them in one place.
    """

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field
