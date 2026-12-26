from importlib import import_module

MODULES = (
    "yoyo",
    "yoyo.agent",
    "yoyo.store",
    "yoyo.previews",
    "yoyo.web",
    "yoyo.export",
    "yoyo.platform",
)


def test_skeleton_modules_import() -> None:
    for module in MODULES:
        assert import_module(module) is not None
