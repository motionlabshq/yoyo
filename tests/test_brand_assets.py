from __future__ import annotations

import struct
from pathlib import Path

from PIL import Image

from yoyo.web import app as web_app


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def ico_sizes(path: Path) -> list[tuple[int, int]]:
    data = path.read_bytes()
    count = struct.unpack_from("<H", data, 4)[0]
    sizes: list[tuple[int, int]] = []
    for index in range(count):
        width, height = struct.unpack_from("<BB", data, 6 + 16 * index)
        sizes.append((width or 256, height or 256))
    return sizes


def test_original_logo_and_derived_assets_exist() -> None:
    assets = repo_root() / "assets"
    with Image.open(assets / "yoyo-logo.png") as logo:
        assert logo.size == (1600, 1000)
    with Image.open(assets / "yoyo-mark.png") as mark:
        assert mark.size == (512, 512)
    for name in ("yoyo-banner-light.png", "yoyo-banner-dark.png"):
        with Image.open(assets / name) as banner:
            assert banner.size == (720, 360)


def test_readme_and_docs_use_theme_aware_banner() -> None:
    for relative in ("README.md", "docs/README.md"):
        text = (repo_root() / relative).read_text(encoding="utf-8")
        assert '<source media="(prefers-color-scheme: dark)"' in text
        assert '<source media="(prefers-color-scheme: light)"' in text
        assert "yoyo-banner-light.png" in text
        assert "yoyo-banner-dark.png" in text


def test_platform_icons_use_yoyo_mark() -> None:
    platform = repo_root() / "yoyo" / "platform"
    with Image.open(platform / "icon-256.png") as icon:
        assert icon.size == (256, 256)
    with Image.open(platform / "icon-64.png") as icon:
        assert icon.size == (64, 64)
    assert (16, 16) in ico_sizes(platform / "yoyo.ico")
    assert (256, 256) in ico_sizes(platform / "yoyo.ico")


def test_web_ui_references_brand_assets() -> None:
    static = web_app.static_dir()
    html = (static / "index.html").read_text(encoding="utf-8")
    assert '<link rel="icon" type="image/x-icon" href="/static/favicon.ico" />' in html
    assert '<img class="brand-mark" src="/static/yoyo-mark.png"' in html
    assert (static / "favicon.ico").is_file()
    assert (static / "yoyo-mark.png").is_file()
