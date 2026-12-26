"""Native folder chooser for first-run setup."""

from __future__ import annotations

from pathlib import Path


def native_folder_dialog(
    title: str = "Choose the folder SparklVC should watch",
    initial: object = None,
) -> str | None:
    """Ask for a local folder using the native chooser, pre-filled if given."""
    import tkinter
    from tkinter import filedialog

    root = tkinter.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
    except tkinter.TclError:
        pass
    try:
        kwargs: dict[str, object] = {"title": title}
        if initial is not None and Path(str(initial)).is_dir():
            kwargs["initialdir"] = str(initial)
        selected = filedialog.askdirectory(**kwargs)
    finally:
        root.destroy()
    return selected or None
