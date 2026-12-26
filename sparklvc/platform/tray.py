"""System tray icon for the local SparklVC agent."""

from __future__ import annotations

import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

IconFactory = Callable[[str, object, str, list["TrayMenuItem"]], Any]
WEB_URL = "http://127.0.0.1:8765/"
TITLE = "SparklVC"


@dataclass(frozen=True)
class TrayMenuItem:
    text: str
    action: Callable[[Any, Any], None]
    enabled: bool = True


def icon_path() -> Path | None:
    """Return the bundled icon file when available."""
    import sys
    from pathlib import Path

    bundle = getattr(sys, "_MEIPASS", None)
    candidates = []
    if bundle:
        candidates.append(Path(bundle) / "sparklvc" / "platform" / "sparklvc.ico")
    candidates.append(Path(__file__).with_name("sparklvc.ico"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def default_image() -> object:
    """Return the branded icon image, or a simple fallback."""
    from PIL import Image, ImageDraw

    path = icon_path()
    if path is not None:
        try:
            with Image.open(path) as loaded:
                return loaded.convert("RGBA").resize((64, 64), Image.LANCZOS)
        except Exception:
            pass

    image = Image.new("RGBA", (64, 64), (16, 18, 22, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((8, 8, 56, 56), fill=(104, 167, 255, 255))
    draw.line((18, 40, 30, 26, 40, 36, 48, 22), fill=(238, 241, 246, 255), width=4)
    return image


def _pystray_icon(
    name: str, image: object, title: str, items: list[TrayMenuItem]
) -> Any:
    import pystray

    menu = [
        pystray.MenuItem(item.text, item.action, enabled=item.enabled) for item in items
    ]
    return pystray.Icon(name, image, title, menu)


def create_tray_icon(
    *,
    open_url: Callable[[str], object] | None = None,
    on_quit: Callable[[], None] | None = None,
    warning: str | None = None,
    icon_factory: IconFactory | None = None,
) -> Any:
    """Build the tray icon with Open, storage and Quit actions."""
    opener = open_url if open_url is not None else webbrowser.open

    def open_view(icon: Any, item: Any) -> None:
        opener(WEB_URL)

    def quit_agent(icon: Any, item: Any) -> None:
        if on_quit is not None:
            on_quit()
        icon.stop()

    def noop(icon: Any, item: Any) -> None:
        return None

    items = [TrayMenuItem("Open SparklVC", open_view)]
    if warning:
        items.append(TrayMenuItem(warning, noop, enabled=False))
    items.append(TrayMenuItem("Quit", quit_agent))
    factory = icon_factory if icon_factory is not None else _pystray_icon
    return factory(TITLE, default_image(), TITLE, items)
