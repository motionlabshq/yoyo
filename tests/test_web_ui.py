"""Tests for the local web UI static files."""

from __future__ import annotations

import re

from sparklvc.web import app as web_app


def static_files() -> dict[str, str]:
    directory = web_app.static_dir()
    return {
        name: (directory / name).read_text(encoding="utf-8")
        for name in ("index.html", "app.js", "style.css")
    }


def test_ui_has_comparison_status_element() -> None:
    files = static_files()
    assert 'id="compare-status"' in files["index.html"]
    assert "compare-status" in files["app.js"]


def test_ui_auto_opens_first_document_and_two_versions() -> None:
    files = static_files()
    assert "firstButton.click()" in files["app.js"]
    assert "autoSelectVersions" in files["app.js"]
    assert "loadCompare" in files["app.js"]
    assert "auto-open the first document" in files["app.js"].lower()


def test_ui_mode_buttons_have_help_titles() -> None:
    files = static_files()
    assert 'id="mode-overlay"' in files["index.html"]
    assert 'id="mode-changes"' in files["index.html"]
    assert "title=" in files["index.html"]
    assert "setModeTitle" in files["app.js"]


def test_ui_sliders_live_in_comparison_toolbar() -> None:
    files = static_files()
    html = files["index.html"]
    css = files["style.css"]
    assert "overlay-controls" in html
    assert html.index("overlay-controls") < html.index('id="overlay-pane"')
    assert html.index("highlight-opacity") < html.index('id="changes-pane"')
    assert ".toolbar-slider" in css
    assert ".slider" in css
    assert "--accent: #b9f34a" in css
    assert "backdrop-filter" not in css
    assert "linear-gradient" not in css


def test_ui_shows_restored_folder_and_open_button() -> None:
    files = static_files()
    html = files["index.html"]
    script = files["app.js"]
    assert 'id="restored-folder-path"' in html
    assert 'id="open-restored-folder"' in html
    assert "restored_folder" in script
    assert "/api/restored-folder/open" in script


def test_ui_shows_file_tree_and_tracking_controls() -> None:
    files = static_files()
    html = files["index.html"]
    script = files["app.js"]
    css = files["style.css"]
    assert 'id="file-tree"' in html
    assert 'id="watched-folder-path"' in html
    assert 'id="backup-folder-path"' in html
    assert 'id="refresh-file-tree"' in html
    assert 'id="track-selected"' in html
    assert 'id="untrack-selected"' in html
    assert '"/api/files"' in script
    assert '"/api/files/track"' in script
    assert 'item.tracked ? "Untrack" : "Track"' in script
    assert "trackSelectedFiles(true)" in script
    assert "trackSelectedFiles(false)" in script
    assert "tree-children" in css


def test_ui_script_selectors_match_html_ids() -> None:
    files = static_files()
    html_ids = set(re.findall(r'\bid="([^"]+)"', files["index.html"]))
    js_ids = set(re.findall(r'querySelector\("#([^"]+)"\)', files["app.js"]))
    assert js_ids
    assert js_ids <= html_ids, f"Missing HTML ids: {sorted(js_ids - html_ids)}"


def test_ui_tokens_and_flat_surface_rules() -> None:
    css = static_files()["style.css"]
    assert "color-scheme: light" in css
    assert "--header-h:" in css
    assert "--timeline-h:" in css
    assert "--sidebar-w:" in css
    assert "prefers-reduced-motion: reduce" in css
    assert "@import" not in css
    assert "box-shadow: 0" not in css


def test_ui_has_shared_typography_weight_hierarchy() -> None:
    css = static_files()["style.css"]
    for token in (
        "--fw-wordmark: 700",
        "--fw-doc-name: 700",
        "--fw-heading: 650",
        "--fw-button: 600",
        "--fw-file: 600",
        "--fw-version: 600",
        "--fw-meta: 500",
        "--fw-path: 500",
    ):
        assert token in css


def test_ui_theme_bootstrap_toggle_and_shared_dark_tokens() -> None:
    files = static_files()
    html = files["index.html"]
    script = files["app.js"]
    css = files["style.css"]

    assert html.index('id="toggle-theme"') < html.index('id="export-history"')
    assert 'class="theme-icon icon-sun"' in html
    assert 'class="theme-icon icon-moon"' in html
    assert html.index('localStorage.getItem("sparklvc-theme")') < html.index(
        '<link rel="stylesheet"'
    )
    assert 'window.matchMedia?.("(prefers-color-scheme: dark)")' in html
    assert 'saved === "light" || saved === "dark"' in html
    assert 'localStorage.setItem("sparklvc-theme", selected)' in script
    assert 'setTheme(rootElement.dataset.theme === "dark" ? "light" : "dark")' in script
    assert 'setAttribute("aria-pressed", String(dark))' in script
    assert ':root[data-theme="dark"]' in css
    assert "color-scheme: dark" in css
    assert "--bg: #141414" in css
    assert "--panel: #1b1b1b" in css
    assert "--panel-raised: #222222" in css
    assert "--secondary: #262626" in css
    assert "--text: #f2f2ed" in css
    assert "--muted: #a0a09a" in css
    assert "--border: #353532" in css
    assert "--hover: #2d2d2a" in css
    assert "--accent: #b9f34a" in css
    assert "--accent-text: #151515" in css
    assert "--canvas: #1a1a1a" in css
    assert "--danger: #f06a6a" in css
