"""Guard: things that LOOK wired and are silently not.

Every check here exists because the real defect shipped, passed CI and was
found by hand — in a sibling framework derived from this starter, whose guard
suite these come from.  That is the whole selection rule for this file:
nothing speculative, one test per bug that actually got through.

They share a shape: a mechanism keeps running and keeps reporting success
while no longer doing its job.  That failure mode survives a green suite
indefinitely, which is exactly why it needs a test rather than a convention.

Browser-free: pure AST + filesystem, no collection, no browser.
"""
from __future__ import annotations

import ast
import json
import pathlib

_REPO = pathlib.Path(__file__).resolve().parents[1]


# ── 1. package completeness ──────────────────────────────────────────────

# Every root that a pkgutil-based sweep walks. Kept in step with
# ``tests/test_no_direct_page_construction.py``, which walks exactly these two
# packages — the check below is worthless for a root that guard walks and this
# tuple omits.
_WALKED_ROOTS = ("pages", "workflows")


def test_every_walked_package_has_an_init() -> None:
    """A missing ``__init__.py`` blinds the AST guards to a whole directory.

    ``pkgutil.walk_packages`` does not descend into a directory that is not a
    regular package.  When ``pages/components/__init__.py`` went missing in the
    sibling framework, ``tests/test_no_direct_page_construction.py`` silently
    stopped seeing component classes — a direct ``SomeComponent(page)`` passed.
    Nothing failed; the guard just went quiet.
    """
    missing = [
        d.relative_to(_REPO).as_posix()
        for root in _WALKED_ROOTS
        for d in [_REPO / root, *sorted((_REPO / root).rglob("*"))]
        if d.is_dir()
        and d.name != "__pycache__"
        and any(f.suffix == ".py" for f in d.iterdir())
        and not (d / "__init__.py").exists()
    ]
    assert not missing, (
        "These directories hold Python modules but are not packages, so "
        "pkgutil-based sweeps skip them entirely:\n  " + "\n  ".join(missing)
        + "\n\nAdd an __init__.py (a docstring explaining why is enough)."
    )


# ── 1b. the guards' scan roots actually exist ────────────────────────────

# Every directory a sibling guard rglob()s. A guard whose root is missing does
# not fail — ``rglob`` on a non-existent path yields nothing, the offenders list
# stays empty and ``assert not offenders`` passes: the guard reports success
# because it looked at nothing. A rename that moves one of these has to break a
# test, not a scan.
_GUARD_SCAN_ROOTS = (
    "pages", "workflows", "core", "utils", "infrastructure",
    "tests/e2e", "tests/unit",
)


def test_guard_scan_roots_exist() -> None:
    """Each directory the architecture guards sweep is really there."""
    missing = [d for d in _GUARD_SCAN_ROOTS if not (_REPO / d).is_dir()]
    assert not missing, (
        "These directories are swept by the architecture guards but do not "
        "exist:\n  " + "\n  ".join(missing)
        + "\n\nrglob() over a missing path yields nothing, so every guard "
        "scanning one of these PASSES while checking zero files. Restore the "
        "directory, or drop it from the guard that names it."
    )


# ── 2. settings fields that are read but do not exist ────────────────────

# Accessor -> (module, model).  Add a second settings model here if the project
# grows one — an application-specific model with its own accessor is read the
# same way.
_SETTINGS_ACCESSORS = {
    "get_settings": ("config.settings", "Settings"),
    "current_settings": ("config.settings", "Settings"),
}
_SCANNED = ("pages", "workflows", "core", "infrastructure", "utils", "tests")


def _readable_names(module: str, cls: str) -> set[str]:
    """Fields AND the public methods/properties — ``downloads_dir()`` is a
    legitimate read that ``model_fields`` alone would report as missing."""
    import importlib

    model = getattr(importlib.import_module(module), cls)
    return set(model.model_fields) | {n for n in dir(model) if not n.startswith("_")}


def _settings_reads(tree: ast.AST, known: dict[str, set[str]]) -> list[tuple[int, str, str]]:
    """``(line, how, attr)`` for every attribute read off a settings object.

    Three shapes: a call chained directly (``get_settings().x``,
    ``Settings(...).x``), a local bound from one (``cfg = get_settings()`` …
    ``cfg.x``), and a parameter annotated with the model (``settings: Settings``
    — every fixture that receives it).  Scoped per function, so a name bound
    in one function does not leak into another.
    """
    models = {spec[1]: accessor for accessor, spec in _SETTINGS_ACCESSORS.items()}

    def source_of(value: ast.AST) -> str | None:
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
            name = value.func.id
            return name if name in known else models.get(name)
        return None

    reads = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and (accessor := source_of(node.value)):
            reads.append((node.lineno, f"{node.value.func.id}()", node.attr, accessor))
    for fn in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
        bound: dict[str, str] = {}
        for arg in fn.args.args + fn.args.kwonlyargs:
            ann = arg.annotation
            ann_name = ann.id if isinstance(ann, ast.Name) else getattr(ann, "value", None)
            if isinstance(ann_name, str) and ann_name in models:
                bound[arg.arg] = models[ann_name]
        for node in ast.walk(fn):
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and (accessor := source_of(node.value))
            ):
                bound[node.targets[0].id] = accessor
        for node in ast.walk(fn):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in bound
                and isinstance(node.ctx, ast.Load)
            ):
                reads.append((node.lineno, node.value.id, node.attr, bound[node.value.id]))
    return [
        (line, how, attr) for line, how, attr, accessor in reads
        if not attr.startswith("_") and attr not in known[accessor]
    ]


def test_no_reads_of_settings_fields_that_do_not_exist() -> None:
    """``get_settings().base_url`` on a model without that field.

    In the sibling framework this crashed every e2e test at the entry workflow
    and stayed invisible for a whole migration, because a credential gate
    skipped the suite before the line ran.  pydantic raises at ACCESS time, so
    nothing catches it until the browser is already open.
    """
    known = {name: _readable_names(*spec) for name, spec in _SETTINGS_ACCESSORS.items()}
    offenders: list[str] = []

    for directory in _SCANNED:
        for path in sorted((_REPO / directory).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except SyntaxError:                          # pragma: no cover
                continue
            for line, how, attr in _settings_reads(tree, known):
                offenders.append(
                    f"{path.relative_to(_REPO).as_posix()}:{line}  {how}.{attr} — no such field"
                )

    assert not offenders, (
        "These read settings fields that do not exist — an AttributeError at "
        "runtime, invisible until the line executes:\n  " + "\n  ".join(offenders)
        + "\n\nEither add the field to the model, or take the value from the "
        "right source (the SUT address lives in config/environments.json, not "
        "in Settings)."
    )


def test_settings_read_detector_sees_every_shape() -> None:
    """The detector on hand-written code, so a refactor cannot leave the real
    scan above passing on nothing."""
    known = {name: _readable_names(*spec) for name, spec in _SETTINGS_ACCESSORS.items()}
    source = (
        "def chained():\n    return get_settings().no_such_a\n"
        "def bound():\n    cfg = get_settings()\n    return cfg.no_such_b\n"
        "def built():\n    return Settings(headless=True).no_such_c\n"
        "def fixture(settings: Settings):\n    return settings.no_such_d\n"
        "def fine(settings: Settings):\n"
        "    return settings.headless, settings.downloads_dir, get_settings().profile_dir\n"
        "def unrelated(settings):\n    return settings.no_such_e\n"
    )
    found = sorted(attr for _, _, attr in _settings_reads(ast.parse(source), known))
    assert found == ["no_such_a", "no_such_b", "no_such_c", "no_such_d"], found


# ── 3. environment entries carry what the framework reads ────────────────

def test_environment_entries_carry_the_keys_the_framework_reads() -> None:
    """A missing ``APP_VERSION`` silently disables version deselection.

    ``pytest_collection_modifyitems`` reads the RAW json.  With the key absent
    it resolves to "", matches neither AppVersion, and deselects nothing — so a
    ``@pytest.mark.v2`` test runs on a v1 environment and reports green.  The
    default in ``env_model.py`` does not help: that builds the ``Environment``
    object, which the collection hook never sees.

    The committed template must exist (a fresh clone bootstraps from it); the
    local ``environments.json`` is checked whenever it is present.
    """
    required = {"APP_URL", "APP_VERSION"}
    problems: list[str] = []

    example = _REPO / "config" / "environments.example.json"
    if not example.exists():
        problems.append("config/environments.example.json is missing — a fresh clone cannot bootstrap")
    for path in (example, _REPO / "config" / "environments.json"):
        if not path.exists():
            continue
        for env_name, entry in json.loads(path.read_text(encoding="utf-8")).items():
            for key in sorted(required - set(entry)):
                problems.append(f"config/{path.name} :: {env_name} has no {key}")

    assert not problems, (
        "Environment wiring is incomplete:\n  " + "\n  ".join(problems)
        + "\n\nAPP_VERSION drives @version_page resolution AND marker "
        "deselection; without it both quietly stop working."
    )
