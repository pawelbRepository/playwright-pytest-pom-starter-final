#!/bin/sh
# The before-commit checklist, runnable as a git pre-commit hook and standalone
# (`sh scripts/pre-commit-checklist.sh`).
#
# TRACKED source of truth: git never versions .git/hooks, so install a copy once
# per clone:
#   cp scripts/pre-commit-checklist.sh .git/hooks/pre-commit
# On Windows it runs as-is under Git Bash's sh.exe (.gitattributes keeps it LF).
#
# Static and browser-free on purpose: no ShopMock app and no browser are needed.
# The e2e suite is a separate, deliberate run (RUNNING.md).
#
# Step 4, the framework tests, takes most of the time.  To leave it out:
#   once per clone: git config alias.commit-skiptests '-c hooks.skipFrameworkTests=true commit'
#   in one commit:  git commit-skiptests -m "..."
#   in every one:   git config hooks.skipFrameworkTests true
#                   (back on: git config --unset hooks.skipFrameworkTests)
# Then run `pytest -m framework` yourself before you push.
set -e
cd "$(git rev-parse --show-toplevel)"

PYTHON=".venv/Scripts/python.exe"
if [ ! -f "$PYTHON" ]; then
  PYTHON=".venv/bin/python"
fi
if [ ! -f "$PYTHON" ]; then
  PYTHON="python"
fi

SOURCES="pages core config workflows infrastructure utils test_data tests mock_app check_session.py"

fail() {
  echo ""
  echo "[pre-commit] $1"
  echo "[pre-commit] commit aborted — fix the above, or 'git commit --no-verify' to bypass (not recommended)."
  exit 1
}

echo "[pre-commit] 1/4 compileall..."
# shellcheck disable=SC2086  # SOURCES is a word list on purpose
"$PYTHON" -m compileall -q $SOURCES || fail "compileall FAILED"

echo "[pre-commit] 2/4 pyflakes..."
"$PYTHON" -m pyflakes --version >/dev/null 2>&1 \
  || fail "pyflakes is not installed — pip install -r requirements.txt"
# shellcheck disable=SC2086
PYFLAKES_OUT="$("$PYTHON" -m pyflakes $SOURCES 2>&1 | tr '\\' '/' || true)"
# The known warnings, all side-effect imports that register the v2 page
# overrides or anchor a guard's package sweep — pyflakes calls them unused,
# deleting them breaks the framework. Matched by file AND message, and each
# must still be present: a count alone would pass a removed side-effect import
# (the very trap these protect) and absorb one new warning in its place.
# Adding a known one means adding its pattern here.
KNOWN_WARNINGS="tests/conftest.py:[0-9]*:[0-9]*:* 'pages.versions' imported but unused
tests/test_no_direct_page_construction.py:[0-9]*:[0-9]*:* 'pages' imported but unused
check_session.py:[0-9]*:[0-9]*:* 'pages.versions' imported but unused"
UNKNOWN="$PYFLAKES_OUT"
MISSING=""
while IFS= read -r pattern; do
  if printf '%s\n' "$PYFLAKES_OUT" | grep -q -- "^$pattern"; then
    UNKNOWN="$(printf '%s\n' "$UNKNOWN" | grep -v -- "^$pattern" || true)"
  else
    MISSING="$MISSING
  ${pattern%%:*}"
  fi
done <<EOF
$KNOWN_WARNINGS
EOF
if [ -n "$UNKNOWN" ]; then
  echo "$UNKNOWN"
  fail "pyflakes reported issue(s) beyond the known side-effect imports — review them above."
fi
if [ -n "$MISSING" ]; then
  fail "a known side-effect import is gone (pyflakes no longer reports it):$MISSING
Restore it — it exists for its side effect (see the list above) — or, if it was moved on purpose, update KNOWN_WARNINGS."
fi
echo "[pre-commit] pyflakes: only the 3 known side-effect imports."

echo "[pre-commit] 3/4 pytest --collect-only..."
COLLECT_LOG="$(mktemp)"
if ! "$PYTHON" -m pytest --collect-only -q -p no:cacheprovider >"$COLLECT_LOG" 2>&1; then
  cat "$COLLECT_LOG"
  rm -f "$COLLECT_LOG"
  fail "pytest --collect-only FAILED"
fi
rm -f "$COLLECT_LOG"

if [ "$(git config --bool hooks.skipFrameworkTests || true)" = "true" ]; then
  echo "[pre-commit] 4/4 framework tests SKIPPED (hooks.skipFrameworkTests is on)."
  echo "[pre-commit] checks 1-3 passed. Before you push: pytest -m framework"
  exit 0
fi
echo "[pre-commit] 4/4 framework tests (guards + unit)..."
# `-m framework`, not a hand-written file list: the marker is applied by
# location, so a guard added tomorrow is covered the day it lands.
"$PYTHON" -m pytest -m framework -q -p no:cacheprovider \
  || fail "framework tests (guards + unit) FAILED"

echo "[pre-commit] all checks passed."
