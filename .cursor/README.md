# `.cursor/` — agent configuration

What steers an AI agent working in this repo, and why each piece exists.

## Rules (`rules/*.mdc`)

| File | Loaded | Covers |
|---|---|---|
| `00-repo-overview.mdc` | always | repo map, how to verify a change, traps that silently disable the framework |
| `05-layer-contract.mdc` | always | the ban on inventing app controls; what each layer may **not** do |
| `page-objects.mdc` | `pages/`, `workflows/`, `core/` | construction, locators, readers, readiness, timeout tiers, v2 overrides, components |
| `tests.mdc` | `tests/` | scenarios over presence checks, cleanup, markers, Allure, gating |
| `config-settings.mdc` | `config/`, conftest, `infrastructure/`, `utils/secret.py` | `FW_*`, `.env` load order, `environments.json`, `Secret`, tier ordering |

Only the first two are `alwaysApply`; the rest are glob-scoped, so a question
about `config/` does not pay for the page-object sections.

**Rules carry no test counts, file counts or line numbers.** Those go stale,
and a stale rule is worse than a missing one — the agent trusts it and "fixes"
the code to match. Where a number matters, the rule names the command that
prints it.

## Skills (`skills/`)

| Skill | Does |
|---|---|
| `test-cases-from-story` | derives manual test cases from a user story, in the format of `test-cases/`, calibrated on that corpus |
| `bug-report` | settles app defect vs automation defect vs PO question, then writes the bug in the house format |

`bug-report` starts by itself when a request matches its description.
`test-cases-from-story` never does (`disable-model-invocation: true`): type
`/test-cases-from-story` and give it the story.

Both read the repo rather than memory: the templates and routes in
`mock_app/`, the corpus in `test-cases/`, the known defects in
`mock_app/README.md`.

## Hook (`hooks/check_python_edit.py`, wired in `hooks.json`)

Runs after every write of a Python file in the source folders or at the repo
root. A rule is a hope the model remembers; a hook is a
guarantee. It reports, never blocks — it always fails open:

1. **Syntax** — `py_compile`.
2. **`pyflakes`**, with the repo's side-effect imports filtered out, so it never
   nudges anyone into deleting `import pages.versions`. Needs `pyflakes` in
   `.venv` (`requirements.txt`); without it the hook says so.
3. **The guards' own detectors, at edit time**, loaded from `tests/test_*.py`
   so the two can never disagree: the layer contract (without its import rules,
   which only the guard checks), tests that cannot fail,
   selectors built in a public page-object method, raw timeout literals.
4. **Checks no guard makes**: in `tests/e2e`, a call to a page-object method
   defined nowhere (a "ghost call"), a `Locator` in a public page-object signature, a runtime
   value interpolated into a quoted selector, an attribute that is not a
   timeout tier, a `from X import …` whose module does not exist, a side-effect
   import that was removed, and an `@allure.testcase` whose case file does not
   name the test back. The ghost-call check goes by the method's name alone: an
   invented `search()` or `sort()` passes, because a list or a regex has one.

### Baselines

The two hook-only checks that keep a baseline — ghost calls and the public
`Locator` API — keep pre-existing offenders in `baselines/*.txt`, so the hook
reports only what the current edit introduced. Both lists are empty today.

```bash
python .cursor/hooks/baseline.py --check    # report, write nothing
python .cursor/hooks/baseline.py            # rewrite after a cleanup sweep
```

**These lists should only ever shrink.** A growing baseline means debt was
recorded instead of fixed. Run `--check` first and read it: the rewrite
regenerates every list from the current tree, so a blind rewrite records new
findings as accepted debt.

## Before a commit

`scripts/pre-commit-checklist.sh` runs compileall, pyflakes (exactly the known
side-effect warnings, each by file and message — a new warning fails, and so
does a known one that disappeared), `pytest --collect-only` and
`pytest -m framework`. Install it once per clone:

```bash
cp scripts/pre-commit-checklist.sh .git/hooks/pre-commit
```

To leave out the last and longest of them: `git commit-skiptests` (CONTRIBUTING.md
section 9 sets it up).
