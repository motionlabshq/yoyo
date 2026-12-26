from __future__ import annotations

from typing import Any

from sparklvc.platform import tray


class FakeIcon:
    def __init__(self, name: str, image: object, title: str, menu: list[Any]) -> None:
        self.name = name
        self.image = image
        self.title = title
        self.menu = menu
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True


def test_tray_menu_opens_the_view_and_quits_cleanly() -> None:
    opened: list[str] = []
    quit_calls: list[bool] = []

    def factory(name: str, image: object, title: str, menu: list[Any]) -> FakeIcon:
        return FakeIcon(name, image, title, menu)

    icon = tray.create_tray_icon(
        open_url=opened.append,
        on_quit=lambda: quit_calls.append(True),
        icon_factory=factory,
    )

    assert icon.name == "SparklVC"
    assert icon.title == "SparklVC"
    assert [item.text for item in icon.menu] == ["Open SparklVC", "Quit"]

    open_item = icon.menu[0]
    open_item.action(icon, open_item)
    assert opened == ["http://127.0.0.1:8765/"]

    quit_item = icon.menu[1]
    quit_item.action(icon, quit_item)
    assert quit_calls == [True]
    assert icon.stopped is True


def test_tray_shows_low_disk_warning_as_a_disabled_menu_item() -> None:
    def factory(name: str, image: object, title: str, menu: list[Any]) -> FakeIcon:
        return FakeIcon(name, image, title, menu)

    icon = tray.create_tray_icon(
        warning="Low disk space: 1.0 GB free", icon_factory=factory
    )

    assert [item.text for item in icon.menu] == [
        "Open SparklVC",
        "Low disk space: 1.0 GB free",
        "Quit",
    ]
    assert icon.menu[1].enabled is False
    assert icon.menu[0].enabled is True


def test_default_image_is_a_small_png_compatible_bitmap() -> None:
    image = tray.default_image()

    assert image.size == (64, 64)
    assert image.mode == "RGBA"
