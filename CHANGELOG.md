# What a project that uses the starter will notice

Read the entries newer than your copy before you merge an update
([CONTRIBUTING.md, section 11](CONTRIBUTING.md#11-adopting-the-framework-for-your-sut),
step 7). Newest first.

## 2026-12-27

**Behaves differently**

- A run that skipped tests because `TEST_PASSWORD` or any other `TEST_…_PASSWORD` is
  not set ends with exit code 4, also when other tests passed. Leave tests out on
  purpose with `-m`.
- `--base-url`, and `PYTEST_BASE_URL` when exported, replace the `APP_URL` of the
  chosen `--env`. They were ignored.
- `--device` brings the phone's own screen. `FW_WINDOW_*` does not change it.
- `xfail` and `xpass` are counted as such, not as skipped and passed.
- An `APP_URL` with `?` or `#` is refused.
- A relative `FW_STORAGE_STATE` starts at the repository root, not at the folder
  pytest was started in.
- Secrets and tokens are `****` in every log line, Allure result and report, also in
  steps, logs and assertions of your own: a `Secret`, what is typed into a secret field,
  the value of an address parameter named like `token`, `api_key` or `signature`, a long
  `code`, any JSON Web Token. A name of your own goes into `_TOKEN_PARAMETERS` in
  `utils/secret.py`.
- Allure has new categories: the application failed, the element or page was not there
  in time, the value was wrong. Allure 3 gets them through `allurerc.mjs`.
- Python 3.11 is enough; 3.13 was required before. Tested on 3.11 to 3.15.

**To do in the merge**

- `tests/e2e/conftest.py` is new: ShopMock's sign-in fixtures and `v2_env` moved
  there from `tests/conftest.py`. It is closer to the tests, so it wins over fixtures
  of the same name in your `tests/conftest.py`. Delete it, or move yours into it.
  Tests outside `tests/e2e/` no longer find these fixtures.
- `VERSION_MARKERS` in `core/types.py` replaces the version branches of
  `pytest_collection_modifyitems`. Put your own version markers there.
- A third role needs only its fields in `Environment`: your lines in `from_dict` and
  `env_config` can go. End the name of its password with `_password` and export it as
  `TEST_<ROLE>_PASSWORD` (`manager_password`: `TEST_MANAGER_PASSWORD`).
- `scripts/pre-commit-checklist.sh` can leave out the framework tests: `git
  commit-skiptests -m "..."` (CONTRIBUTING.md, section 9). Copy it to
  `.git/hooks/pre-commit` again: git does not update an installed hook.
- Pages of a single-page application: take over `wait_until_loaded()` from the page
  template (CONTRIBUTING.md, sections 1 and 12). Without its second wait `has_…()` and
  `is_empty()` answer before the data is there.

**New findings of the guards**

- In e2e tests: a method without its `()` in an `assert`, `get_…_count() > 0` as the
  only check, `expect.soft` (in workflows too), a file, class or function name that
  pytest never collects.
- In `test-cases/`: a step without an expected result, a file nobody checks.
- In `core/`, `utils/`, `infrastructure/`, `config/`: an import from `pages/`,
  `workflows/`, `tests/` or `test_data/`.
