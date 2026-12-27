# Instructions for AI agents

A Playwright + pytest page-object framework. The conventions are in
`.cursor/rules/`. Cursor loads them by itself; any other agent reads the files
below before it changes code.

- `.cursor/rules/00-repo-overview.mdc`: the repo map, how to verify a change, the traps. Always.
- `.cursor/rules/05-layer-contract.mdc`: what each layer may not do. Always.
- `.cursor/rules/page-objects.mdc`: before editing `pages/`, `workflows/` or `core/`.
- `.cursor/rules/tests.mdc`: before editing `tests/`.
- `.cursor/rules/config-settings.mdc`: before editing `config/`, `infrastructure/`,
  `tests/conftest.py` or `utils/secret.py`.

Two tasks have their own instructions: a bug report, `.cursor/skills/bug-report/SKILL.md`,
and test cases from a user story, `.cursor/skills/test-cases-from-story/SKILL.md`.

After the last change run `pytest -m framework`. It needs no browser and no application.
