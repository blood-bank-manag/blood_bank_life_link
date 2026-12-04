"""
Writer: LifeLink Team

Centralised message dialogs and action error handling.
"""

from collections.abc import Callable
from tkinter import messagebox
from typing import Any

from ..core import ErrorMessage, ValidationError, error_message

APP_NAME = "LifeLink"


def show_info(message: str, title: str = APP_NAME) -> None:
    """Show an information dialog."""
    messagebox.showinfo(title, message)


def show_warning(message: str, title: str = APP_NAME) -> None:
    """Show a warning dialog."""
    messagebox.showwarning(title, message)


def show_error(message: str, title: str = "Error") -> None:
    """Show an error dialog."""
    messagebox.showerror(title, message)


def run_action(
    action: Callable[[], Any],
    refresh: Callable[[], None] | None = None,
) -> Any:
    """Run a service action and centralise validation and feedback.

    Expected failures become error dialogs, unexpected failures become a
    generic error (without crashing the window), and returned dictionaries can
    carry ``message`` and ``warnings`` values for the UI.
    """
    try:
        result = action()
    except ValidationError as exc:
        show_error(str(exc))
        return None
    except Exception as exc:  # pragma: no cover - defensive UI guard
        show_error(error_message(ErrorMessage.UNEXPECTED, detail=exc))
        return None

    if isinstance(result, dict):
        if result.get("message"):
            show_info(str(result["message"]))
        for warning in result.get("warnings", []):
            show_warning(str(warning))

    if refresh is not None:
        refresh()

    return result
