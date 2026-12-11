"""The user must not be able to resize table columns with the mouse."""

import tkinter as tk

import pytest

from blood_bank.ui.theme import data_table


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("needs a display")
    window.geometry("600x300")
    yield window
    window.destroy()


def test_dragging_a_separator_keeps_column_widths(root):
    tree = data_table(root, (("a", "A", 100), ("b", "B", 100)), height=3)
    root.update()
    x = next(x for x in range(20, 580) if tree.identify_region(x, 10) == "separator")
    before = [tree.column(key, "width") for key in tree["columns"]]

    tree.event_generate("<Button-1>", x=x, y=10)
    tree.event_generate("<B1-Motion>", x=x + 80, y=10, state=256)
    tree.event_generate("<ButtonRelease-1>", x=x + 80, y=10)
    root.update()

    assert [tree.column(key, "width") for key in tree["columns"]] == before
