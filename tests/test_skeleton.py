from importlib import import_module

MODULES = (
    "sparklvc",
    "sparklvc.agent",
    "sparklvc.store",
    "sparklvc.previews",
    "sparklvc.web",
    "sparklvc.export",
    "sparklvc.platform",
)


def test_skeleton_modules_import() -> None:
    for module in MODULES:
        assert import_module(module) is not None
