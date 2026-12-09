"""
Centralised message dialogs and action error handling for the UI.

All user-facing dialogs go through these helpers so error, warning and
information messages look consistent across pages. ``run_action`` wraps a
service call in the standard try/except/feedback pattern.
"""

from collections.abc import Callable
from tkinter import messagebox
from typing import Any

from ..core import ErrorMessage, ValidationError, error_message

APP_NAME = "LifeLink"


def show_info(message: str, title: str = APP_NAME) -> None:
    """Show an information dialog.

    Args:
        message: Text to display in the dialog.
        title: Window title bar text.
    """
    messagebox.showinfo(title, message)


def show_warning(message: str, title: str = APP_NAME) -> None:
    """Show a warning dialog.

    Args:
        message: Text to display in the dialog.
        title: Window title bar text.
    """
    messagebox.showwarning(title, message)


def show_error(message: str, title: str = "Error") -> None:
    """Show an error dialog.

    Args:
        message: Text to display in the dialog.
        title: Window title bar text.
    """
    messagebox.showerror(title, message)


def run_action(
    action: Callable[[], Any],
    refresh: Callable[[], None] | None = None,
) -> Any:
    """Run a service action and centralise validation and feedback.

    Expected failures (``ValidationError``) become error dialogs. Unexpected
    failures become a generic error dialog so the window never crashes. When
    the action returns a dictionary carrying ``message`` or ``warnings`` keys,
    those are shown as info/warning dialogs. Finally, ``refresh`` is called if
    supplied.

    Args:
        action: Callable that performs the service work and returns a result.
        refresh: Optional callable invoked after a successful action to reload
            the page's data.

    Returns:
        The value returned by ``action``, or ``None`` when an exception occurs.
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
