"""Guard: waiting sites name a timeout tier — never a bare numeric literal.

The framework's public timeouts are SECONDS, converted to milliseconds only at
the Playwright boundary via ``BasePage._ms`` (see INTENTIONAL_DECISIONS.shared.md,
*Seconds + `_ms` timeout convention* and *Four-tier timeout model*).  The point
of naming a tier — ``timeout=self._ms(self._probe_timeout)`` — is that the wait
stays tunable through its ``FW_*`` env var and self-documents which class of
wait it is.

A bare literal (``timeout=self._ms(2.0)``) silently opts that one call site out
of ``FW_PROBE_TIMEOUT``.  A literal in a SIGNATURE default
(``def read(self, timeout: float = 5.0)``) is the same defect one level up — it
pins every caller that omits the argument — so both shapes are flagged.
Nothing fails; the wait simply stops responding to the
knob the docs tell adopters to turn.  Two such sites drifted in before this
guard existed, while the written record claimed the sweep was complete — which
is exactly why the invariant is pinned in code rather than in prose.

Note this is a UNITS-INDEPENDENT invariant: were the framework ever migrated to
milliseconds end to end, ``timeout=2000`` would be the same defect, and this
guard would still be the thing that catches it.

Browser-free: pure AST. Runs in every session.
"""
from __future__ import annotations

import ast
import inspect
import pathlib

from playwright.sync_api import FrameLocator, Locator, Page

_REPO = pathlib.Path(__file__).resolve().parents[1]
# ``utils`` and ``tests/e2e`` are in scope for the same reason the page layer
# is: a scenario that passes ``timeout=3.0`` to a reader pins that one wait to a
# number no ``FW_*`` can move, and the reader's own tier default
# (``timeout=None`` -> ``self._probe_timeout``) is exactly what the argument
# overrides.  Sites of exactly that shape drifted into a sibling framework's
# scenarios while this tuple still named only the framework layer.
#
# NOT the whole of ``tests/``: ``tests/unit`` asserts ABOUT timeouts (a literal
# is the subject under test) and ``conftest`` wires the pre-flight, so both hold
# literals legitimately.
_SCANNED_DIRS = ("pages", "workflows", "core", "utils", "tests/e2e")
# Deliberate exception (e.g. a helper whose value genuinely is not a tier):
# put this marker on the offending line.
_ALLOW_MARKER = "allow-raw-timeout"


# Playwright calls whose FIRST positional argument is a duration in ms.
# ``wait_for_timeout(1000)`` is a hard sleep with a Playwright name — the same
# defect ``time.sleep`` is, and the one most often written by hand.
_POSITIONAL_TIMEOUT_CALLS = frozenset({
    "_ms", "wait_for_timeout", "set_default_timeout", "set_default_navigation_timeout",
})


# Playwright methods want MILLISECONDS and the tiers are seconds, so
# ``click(timeout=self._probe_timeout)`` waits 2 ms.  Methods of page objects take
# seconds, hence the names.
_TIERS = frozenset({"_probe_timeout", "_timeout", "_page_load_timeout"})
_PLAYWRIGHT_WAITS = frozenset(
    name for cls in (Page, Locator, FrameLocator) for name, method in vars(cls).items()
    if not name.startswith("_") and callable(method) and "timeout" in inspect.signature(method).parameters
)


def _numeric_literal(node: ast.AST) -> int | float | None:
    """The number a literal spells, ``-1`` included; None for anything else."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        inner = _numeric_literal(node.operand)
        return None if inner is None else (-inner if isinstance(node.op, ast.USub) else inner)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and not isinstance(node.value, bool):
        return node.value
    return None


def _is_timeout_name(name: str | None) -> bool:
    return bool(name) and name.endswith(("timeout", "timeout_ms", "settle"))


def _literal_timeout_sites(path: pathlib.Path) -> list[str]:
    return _sites_in_source(path.read_text(encoding="utf-8"), path.relative_to(_REPO).as_posix())


def _sites_in_source(src: str, rel: str) -> list[str]:
    """Find timeouts spelled as a numeric literal, in call arguments and in
    signature defaults."""
    lines = src.splitlines()
    out: list[str] = []

    def flag(node: ast.AST, what: str) -> None:
        line = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
        if _ALLOW_MARKER in line:
            return  # deliberate — opted out
        out.append(f"{rel}:{node.lineno}  {what}")

    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        # _ms(2.0) / wait_for_timeout(1000) — a literal as the duration argument.
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name == "sleep":
            flag(node, "sleep() — wait for the element or the URL instead")
        if name in _POSITIONAL_TIMEOUT_CALLS and node.args:
            value = _numeric_literal(node.args[0])
            if value is not None:
                flag(node.args[0], f"{name}({value}) — name a tier instead")
        # timeout=5000 / timeout_ms=5000 — a literal handed to a waiting call.
        for kw in node.keywords:
            if (
                kw.arg == "timeout" and getattr(kw.value, "attr", None) in _TIERS
                and (name in _PLAYWRIGHT_WAITS or str(name).startswith(("to_", "not_to_")))
            ):
                flag(kw.value, f"{name}(timeout=<seconds>) — Playwright wants ms: self._ms(…)")
            value = _numeric_literal(kw.value) if _is_timeout_name(kw.arg) else None
            if value is not None:
                # Flag the VALUE node, not the enclosing call: in the repo's
                # dominant multi-line call style the ``timeout=`` argument sits
                # several lines below ``node.lineno``, so reporting the call
                # would print a line that holds no literal — and would look for
                # the opt-out marker on the wrong line, silently disabling it.
                flag(kw.value, f"{kw.arg}={value} — name a tier instead")

    # def has_item(self, name, timeout: float = 5.0) — a literal in a SIGNATURE
    # default.  Not a call, so the walk above never sees it, yet it pins every
    # caller that omits the argument to a number no ``FW_*`` can move.  In the
    # sibling framework this is the shape that survived the guard for a whole
    # migration.
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        args = node.args
        positional = args.posonlyargs + args.args
        pairs = list(zip(positional[len(positional) - len(args.defaults):], args.defaults))
        pairs += [(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults) if d is not None]
        for arg, default in pairs:
            value = _numeric_literal(default) if _is_timeout_name(arg.arg) else None
            if value is not None:
                flag(default, f"{node.name}({arg.arg}={value}) — default a tier, "
                              "or take None and fall back to one")
    return out


def test_the_detector_sees_every_spelling() -> None:
    """The detector on hand-written code — a guard reporting "no offenders" is
    only worth something if it can see one."""
    source = (
        "def f(page, self):\n"
        "    page.click(timeout=5000)\n"
        "    page.click(timeout=self._ms(2.0))\n"
        "    page.wait_for_timeout(1000)\n"
        "    page.set_default_timeout(5000)\n"
        "    page.request(timeout_ms=3000)\n"
        "    page.wait_for(timeout=-1)\n"
        "    page.click(timeout=self._ms(self._probe_timeout))\n"
        "    page.wait_for_timeout(self._ms(self._probe_timeout))\n"
        "    page.click(force=True)\n"
        "    self._button.click(timeout=self._probe_timeout)\n"
        "    self._field.press_sequentially('x', timeout=self._timeout)\n"
        "    self.flash.wait_for_success(timeout=self._probe_timeout)\n"
        "    time.sleep(self._probe_timeout)\n"
        "def g(self, timeout: float = 5.0, settle=0.5, other=3):\n"
        "    pass\n"
    )
    found = sorted(hit.split("  ", 1)[1].split(" —")[0] for hit in _sites_in_source(source, "x.py"))
    assert found == sorted([
        "timeout=5000", "_ms(2.0)", "wait_for_timeout(1000)", "set_default_timeout(5000)",
        "timeout_ms=3000", "timeout=-1", "g(timeout=5.0)", "g(settle=0.5)", "sleep()",
        "click(timeout=<seconds>)", "press_sequentially(timeout=<seconds>)",
    ]), found


def test_no_bare_timeout_literals_outside_settings():
    hits: list[str] = []
    scanned = 0
    for d in _SCANNED_DIRS:
        root = _REPO / d
        # ``rglob`` on a missing directory yields nothing and raises nothing, so
        # a renamed package would turn this guard green while policing zero
        # files.  Same anti-vacuity discipline as tests/test_layer_contract.py.
        assert root.is_dir(), (
            f"{d}/ does not exist — this guard would silently scan nothing and "
            f"pass vacuously. Fix the path in _SCANNED_DIRS."
        )
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            scanned += 1
            hits.extend(_literal_timeout_sites(path))

    assert scanned > 0, "scanned no files — the guard would pass vacuously"
    assert not hits, (
        "Waiting sites must name a timeout tier so they stay tunable via FW_*. "
        "Replace the literal with the tier it means — e.g. "
        "timeout=self._ms(self._probe_timeout) / self._timeout / "
        "self._page_load_timeout — or mark a genuine exception with "
        f"'# {_ALLOW_MARKER}':\n  " + "\n  ".join(sorted(hits))
    )
