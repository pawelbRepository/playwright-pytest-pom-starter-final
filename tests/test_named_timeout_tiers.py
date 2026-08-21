"""Guard: waiting sites name a timeout tier — never a bare numeric literal.

The framework's public timeouts are SECONDS, converted to milliseconds only at
the Playwright boundary via ``BasePage._ms`` (see INTENTIONAL_DECISIONS.shared.md,
*Seconds + `_ms` timeout convention* and *Four-tier timeout model*).  The point
of naming a tier — ``timeout=self._ms(self._probe_timeout)`` — is that the wait
stays tunable through its ``FW_*`` env var and self-documents which class of
wait it is.

A bare literal (``timeout=self._ms(2.0)``) silently opts that one call site out
of ``FW_PROBE_TIMEOUT``.  Nothing fails; the wait simply stops responding to the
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
import pathlib

_REPO = pathlib.Path(__file__).resolve().parents[1]
_SCANNED_DIRS = ("pages", "workflows", "core")
# Deliberate exception (e.g. a helper whose value genuinely is not a tier):
# put this marker on the offending line.
_ALLOW_MARKER = "allow-raw-timeout"


def _literal_timeout_sites(path: pathlib.Path) -> list[str]:
    """Find ``timeout=<number>`` and ``_ms(<number>)`` with a numeric literal."""
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines()
    out: list[str] = []

    def flag(node: ast.AST, what: str) -> None:
        line = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
        if _ALLOW_MARKER in line:
            return  # deliberate — opted out
        out.append(f"{path.relative_to(_REPO).as_posix()}:{node.lineno}  {what}")

    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        # _ms(2.0) — a literal handed to the seconds->ms converter.
        func = node.func
        is_ms = (isinstance(func, ast.Attribute) and func.attr == "_ms") or (
            isinstance(func, ast.Name) and func.id == "_ms"
        )
        if is_ms and node.args and isinstance(node.args[0], ast.Constant):
            if isinstance(node.args[0].value, (int, float)):
                flag(node, f"_ms({node.args[0].value}) — name a tier instead")
        # timeout=5000 — a literal handed straight to a native Playwright call.
        for kw in node.keywords:
            if kw.arg != "timeout" or not isinstance(kw.value, ast.Constant):
                continue
            if isinstance(kw.value.value, (int, float)):
                # Flag the VALUE node, not the enclosing call: in the repo's
                # dominant multi-line call style the ``timeout=`` argument sits
                # several lines below ``node.lineno``, so reporting the call
                # would print a line that holds no literal — and would look for
                # the opt-out marker on the wrong line, silently disabling it.
                flag(kw.value, f"timeout={kw.value.value} — name a tier instead")
    return out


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
