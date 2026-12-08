# Contributing Guide

How to extend the framework: add pages, components, workflows, version
overrides, environments, and tests.

Before extending anything, **read
[INTENTIONAL_DECISIONS.shared.md](INTENTIONAL_DECISIONS.shared.md)** — it captures
the non-obvious rules (inline `Locator` getters, the thin-`BasePage`
toolkit kept lean to only the cross-cutting native helpers, web-first
navigation via `wait_for_url`, the strict POM layer contract, the
seconds + `_ms()` timeout convention, dialog handling pre-action) that
the existing code relies on.

This framework is **native Playwright**: page objects own their
locators as native Playwright `Locator` `@property` getters
(`return self.page.locator("#id")` / `self.page.locator("[data-testid='…']")`)
and call them directly (`.click()` / `.fill()` / `.inner_text()`) plus
web-first `expect(locator).to_be_visible()`.  Locators are defined
**inline on the page object** — there is no separate locator layer or
selector-translation step — see
[Inline `Locator` getters on the page object](INTENTIONAL_DECISIONS.shared.md#1-inline-locator-getters-on-the-page-object).

Throughout this guide we walk a hypothetical `RecommendationsPage`
(`/account/recommendations`) and its companions — a `Breadcrumbs`
component, a `RecommendationsWorkflow`, a `test_recommendations.py`, and a
future `pages/versions/v3/`.  **None of these exist in the repo**; they are
teaching examples, so a path under those names will not resolve.  Every
other path and class name quoted is real and resolves under the current
layout.

## Contents

1. [Adding a New Page Object](#1-adding-a-new-page-object)
2. [Adding a New App Version](#2-adding-a-new-app-version)
3. [Adding a New Component](#3-adding-a-new-component)
4. [Adding a New Workflow](#4-adding-a-new-workflow)
5. [Writing a New Test](#5-writing-a-new-test)
6. [Adding a New Environment](#6-adding-a-new-environment)
7. [Locator Conventions](#7-locator-conventions)
8. [Layer Contract](#8-layer-contract)
9. [Pre-Commit Checklist](#9-pre-commit-checklist)
10. [Common Pitfalls](#10-common-pitfalls)
11. [Adopting the framework for your SUT](#11-adopting-the-framework-for-your-sut)

**See also:** [README.md](README.md) for the architecture overview and the
`FW_*` knob reference, [RUNNING.md](RUNNING.md) for how to run the suite and
read the reports, and [INTENTIONAL_DECISIONS.shared.md](INTENTIONAL_DECISIONS.shared.md) for
*why* a convention is what it is — check it before proposing to change one.

---

## 1. Adding a New Page Object

Two steps: define the page class (locator getters + readiness + actions)
→ (optionally) register a v2 override.  There is no separate locator
file — locators live on the page object as getters.

### Step 1 — Create the page object: `pages/recommendations_page.py`

```python
"""Customer recommendations — ``/account/recommendations``.

Locators are native Playwright ``Locator``s exposed as ``@property``
getters; a v2 override (if any) redefines only the getters whose
markup changed.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator, Page, expect

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import named, reader_step
from pages.components.customer_navbar import CustomerNavbar
from pages.components.flash_messages import FlashMessages
from utils.selector_escape import css_string


class RecommendationsPage(BasePage):
    """Read-only list of personalised product recommendations."""

    PATH = "/account/recommendations"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        # Annotate: PageFactory.create resolves through a registry, so inference
        # through it is unreliable — without these, page.navbar.… goes unresolved.
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)

    # ── Locators ─────────────────────────────────────────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("#recommendations-title")

    @property
    def _empty(self) -> Locator:
        return self.page.locator("#recommendations-empty")

    @property
    def _cards(self) -> Locator:
        return self.page.locator("[data-recommendation-sku]")

    @property
    def _card_add_button_css(self) -> str:
        # Row-relative CSS template — declared as an overridable getter so
        # the v2 markup (data-testid) can swap it in without touching the
        # action methods below.
        return "[data-action='add-from-recommendation']"

    def _card_for_sku(self, sku: str) -> Locator:
        # Runtime value -> selector ALWAYS goes through utils/selector_escape.
        # named(..., owner=self) gives the log a readable label.
        return named(
            self.page.locator(
                f"[data-recommendation-sku='{css_string(sku)}']"
            ),
            f"recommendation card {sku}", owner=self)

    # ── Readiness ────────────────────────────────────────────
    def is_page_loaded(self) -> bool:
        # Anchor on a page-unique element.  ``self._title`` is unique to
        # this page; ``input[name=email]`` would NOT discriminate (it also
        # lives on /login and /register).
        return self._title.is_visible()

    def wait_until_loaded(self) -> "RecommendationsPage":
        # The BLOCKING twin of is_page_loaded, on the same anchor:
        # navigate_to_and_wait and every action landing here return the page
        # through it, so a client-rendered title is waited for, not raced.
        expect(self._title).to_be_visible()
        return self

    # ── Queries (return data — never ``assert``) ─────────────
    def is_empty(self) -> bool:
        # Instant snapshot — the template renders EITHER the grid OR the
        # placeholder, never both, so ``count()`` is correct and fast.
        return self._empty.count() > 0

    @reader_step("Get visible recommendation SKUs")
    def get_visible_skus(self) -> list[str]:
        """Return every ``data-recommendation-sku`` value, in DOM order.

        Waits (web-first) for the grid or the empty-state marker before
        reading.  Playwright re-resolves the Locator on every call, so a
        single ``.all()`` is deterministic.

        No ``is_empty()`` guard after the settle: this reader is anchored on
        CARDS, and ``.all()`` simply yields nothing on the empty branch.  The
        row readers in INTENTIONAL_DECISIONS.shared.md's *Either-branch readiness for list readers*
        snippet do carry one, because they read a sub-locator per row and need
        to know WHICH branch rendered.
        """
        self._cards.or_(self._empty).first.wait_for(state="visible")
        return [
            sku
            for card in self._cards.all()
            if (sku := card.get_attribute("data-recommendation-sku"))
        ]

    def has_recommendation(self, sku: str) -> bool:
        """True if a recommendation card for *sku* is present."""
        return self._card_for_sku(sku).count() > 0

    # ── Actions ──────────────────────────────────────────────
    @allure.step("Add recommendation to cart")
    def add_to_cart(self, sku: str) -> "RecommendationsPage":
        add = self._card_for_sku(sku).locator(self._card_add_button_css)
        # The grid can scroll past the fold on users with long histories;
        # Playwright auto-scrolls on click, but the explicit hint documents
        # intent and survives viewport changes.
        add.scroll_into_view_if_needed()
        add.click()
        # Server flashes "Added to cart" on the redirect; web-first wait on
        # the flash so callers don't race the POST → 302 → GET.
        self.flash.wait_for_success()
        return self
```

**Key rules:**

- Inherit `BasePage` (single inheritance — there is no locator mixin).
- Locators are **native `Locator` `@property` getters** returning
  `self.page.locator(...)` / `self.page.locator("[data-testid='…']")` /
  `self.page.get_by_role(...)`.  Underscore-prefixed and private to the
  page object — the test layer never sees them
  ([strict POM layer contract](INTENTIONAL_DECISIONS.shared.md#6-strict-pom-layer-contract--tests-assert-on-page-object-snapshots)).
  You get **named action logs for free**: `BasePage.__init_subclass__`
  auto-tags every `@property` `Locator` getter with a label derived from
  its variable name and prefixed by the owning class
  (`_title` → `RecommendationsPage.title`), so a read of it logs
  `Read text [RecommendationsPage.title] #…`
  instead of a bare selector.  The prefix is the **runtime** class, so an
  inherited getter logs under the v2 subclass the factory resolved, not
  under the base that declared it.  See
  [Locator Conventions](#7-locator-conventions) for the `named()` escape
  hatch used by dynamic (parameterised) locators.
- Implement `is_page_loaded()` anchored on a **page-unique** element —
  in this repo almost always `self._title.is_visible()` (not a shared
  `input[name=email]`).  *(There is no getter literally named `_anchor`;
  "anchor" is the role a getter plays, not a naming convention.)*
- Every page a test can land on — with or without a `PATH` — also
  implements `wait_until_loaded()`, the **blocking** twin on the **same**
  anchor: `expect(self._title).to_be_visible(); return self`.
  `is_page_loaded()` is a snapshot (true or false right now);
  `wait_until_loaded()` waits up to the expect timeout
  (`FW_ASSERTION_TIMEOUT`) and fails with a readable message.  The
  `BasePage` stub raises `NotImplementedError`, and
  `tests/test_readiness_contract.py` fails on a `PATH` page without one,
  and on any page whose two methods anchor on different elements.
- `PATH = "/..."` if the page is **directly addressable**: `base_url + PATH`
  renders it on its own.  A route that only exists with an id or a required
  query string (`/product/<id>`, `/account/orders/<id>`) gets no `PATH` —
  `navigate_to` would open a page that cannot render — and names its route in a
  comment instead.  One carve-out: a step behind session state (the v2 checkout
  wizard's delivery / payment / review) keeps its `PATH`, because the step
  before it syncs on it with `wait_for_url`; opened directly without the
  earlier steps it redirects to step 1, which
  `test_v2_wizard_step_opened_out_of_order_returns_to_shipping` pins.
- A reader that answers "which of these are shown" **waits**; it never asks
  `is_visible()`, which is a snapshot.  `is_visible()` is right only where a
  wait already guaranteed THAT element rendered (`is_page_loaded()` behind
  `wait_until_loaded()`); a collective reader waits once for the container or
  its first row and then reads the column in one call
  (`OrdersPage.get_visible_order_numbers`), or waits per element on the probe
  tier when "absent" is a legal answer.
- Compose components (`navbar`, `flash`) via `PageFactory.create` in
  `__init__` so v2 overrides swap them automatically.
- Drive elements with **native Locator calls** — `.click()`, `.fill()`,
  `.inner_text()`, `.is_visible()`, `.count()`,
  `.select_option(value=)`, `.scroll_into_view_if_needed()` — and
  assert readiness internally with **web-first `expect(loc).to_be_visible()`**.
- State-query methods return data — **never `assert`**.
- Action methods carry `@allure.step("…")`; `get_*` readers carry
  `@reader_step("…")` (from `infrastructure.action_logging`) — the same
  step, but only while `FW_ALLURE_READ_STEPS` is on, so turning that knob
  off really leaves an actions-only report.  Both take a plain string (no
  `{arg.attr}` resolution — Allure 2.15+ can misbind).  `is_*` / `has_*`
  boolean predicates carry **neither**: they are instant snapshots already
  covered by the automatic read trail.  `tests/unit/test_reader_steps_units.py`
  fails on a `get_*` in `pages/` with a bare `@allure.step` or no
  `@reader_step`.
- For per-row / per-SKU lookups, build the row Locator in a private
  helper (`_card_for_sku`) and reach controls inside it with a
  **row-relative CSS getter** (`_card_add_button_css`) declared as an
  overridable property — the v2 override swaps the selector, the action
  method stays untouched.

> ⚠️ **Easy mistake — silent `is_page_loaded` fallback.** `BasePage`'s
> default `is_page_loaded()` returns `True`, so a forgotten override makes
> every `is_page_loaded()` readiness check silently pass — the page reports
> "ready" without verifying its own DOM.  (`navigate_to_and_wait` never
> calls `is_page_loaded()`; it confirms the URL and then calls
> `wait_until_loaded()`, whose `BasePage` stub RAISES instead of passing —
> so that half cannot fail silently.)  Symptom: intermittent flake when a
> slow render coincides with a redirect.
>
> The framework emits a **`UserWarning` via `warnings.warn`** at
> class-definition time (`__init_subclass__`) if a subclass declares its
> own `PATH` but doesn't override `is_page_loaded` — and a second one,
> with the same shape and its own opt-out
> (`__skip_wait_until_loaded_check__`), if it doesn't override
> `wait_until_loaded`.  It is `warnings.warn`
> — **not** `logger.warning` — because the sweep runs during the eager
> `import pages.versions` before any logging handler is attached, so a log
> record would be swallowed.  The warning lands in **pytest's warnings
> summary** (and, under `-W error`, **fails the run**).  Look for:
>
> ```
> pages.recommendations_page.RecommendationsPage defines
>   PATH='/account/recommendations' but does not override is_page_loaded(),
>   so nothing anchors this page's readiness on the DOM. Override
>   is_page_loaded() to anchor on a page-unique element, or set
>   __skip_is_page_loaded_check__ = True on this class to suppress this
>   warning.
> ```
>
> A class without a `PATH` of its own (an abstract parent page, a
> component) is never swept, so it needs no opt-out.  The flags
> `__skip_is_page_loaded_check__` / `__skip_wait_until_loaded_check__ = True`
> silence the warning on a `PATH`-marked stub that is not a real page (a
> test double); `tests/test_readiness_contract.py` still requires
> `wait_until_loaded()` of every `PATH` page in `pages/` — no flag exempts a
> real page from that.  See
> [`__init_subclass__` readiness sweep + `PATH` sentinel](INTENTIONAL_DECISIONS.shared.md#5-__init_subclass__-readiness-sweep--path-sentinel).

> ⚠️ **Easy mistake — forgotten `PATH`.** The `BasePage.PATH` default
> is an empty-string sentinel; a forgotten `PATH = "/your/route"` on a
> directly addressable page raises `RuntimeError` at the first `navigate_to()`
> call instead of silently opening the SUT root.  Detail-style pages
> without a stable URL (`/product/<id>`, `/admin/orders/<id>`)
> intentionally skip `PATH` and are reached via clicks — no error there
> because `navigate_to` is never called.

### Step 2 — (Optional) Add a v2 override

If recommendations exists on v2 only **or** uses `data-testid` instead
of `id` selectors, redefine **only the getters whose markup changed**:

```python
# pages/versions/v2/recommendations_page.py
"""v2 customer recommendations — data-testid markers + sort dropdown.

v2 moved page chrome from ``id`` to ``data-testid`` and dropped the
``data-action`` attribute on per-card Add links.  Only the changed
getters are redefined here; everything else is inherited.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator

from core.page_factory import version_page
from core.types import AppVersion
from pages.recommendations_page import RecommendationsPage


@version_page(RecommendationsPage, AppVersion.V2)
class V2RecommendationsPage(RecommendationsPage):
    """v2: data-testid markers + sort by score/recency."""

    # ── v2 moved page chrome from id to data-testid ──────────
    @property
    def _title(self) -> Locator:
        return self.page.locator("[data-testid='recommendations-title']")

    @property
    def _card_add_button_css(self) -> str:
        return "[data-testid='recommendation-add-btn']"

    # ── v2-only locator + method ─────────────────────────────
    @property
    def _sort_dropdown(self) -> Locator:
        return self.page.locator("[data-testid='recommendations-sort']")

    # Plain string, no ``{criterion}`` placeholder — see Key rules above.
    # Attach the value instead when the report needs it.
    @allure.step("Sort recommendations")
    def sort_by(self, criterion: str) -> "V2RecommendationsPage":
        """v2-only: pick 'score' or 'recency' from the sort dropdown."""
        allure.attach(criterion, name="criterion", attachment_type=allure.attachment_type.TEXT)
        self._sort_dropdown.select_option(value=criterion)
        return self
```

**Override mechanics:**

- `@version_page(RecommendationsPage, AppVersion.V2)` registers the
  subclass in the global registry (validated at decoration time — the
  first arg must subclass `BasePage`, and the decorated class must
  subclass it).
- `pages/versions/__init__.py` auto-imports all version modules via
  `pkgutil.walk_packages` (triggered by `import pages.versions` in
  `tests/conftest.py`).
- At runtime, `PageFactory.create(RecommendationsPage, page)` returns
  a `V2RecommendationsPage` instance when
  `Settings.app_version == AppVersion.V2`, else the base class.
- **Override only the getters that changed** — inherited getters and
  methods are reused as-is.  Because the actions call getters (not raw
  selectors), redefining a getter automatically reroutes every action
  that uses it.

> ⚠️ **Easy mistake — silent fallback.** If you forget
> `@version_page(BaseClass, AppVersion.V2)` on a v2 subclass, the class
> is **never** registered.  `PageFactory.create` silently returns the
> v1 base — your v2-specific overrides are unused.  Symptom: tests on
> `--env=shopmock_v2` see v1 markup behaviour.
>
> The autodiscovery sanity sweep
> ([PageFactory + `@version_page` + autodiscovery + sanity sweep](INTENTIONAL_DECISIONS.shared.md#3-pagefactory--version_page--autodiscovery--sanity-sweep))
> catches this during the eager `import pages.versions` with a
> **`UserWarning` via `warnings.warn`** naming the offending
> `module.class`.  Look for:
>
> ```
> pages.versions.v2.recommendations_page.V2RecommendationsPage subclasses
>   BasePage but is NOT in the PageFactory registry — did you forget
>   @version_page(BaseClass, AppVersion.X)?
> ```
>
> It is `warnings.warn` — **not** `logger.warning` — for the same reason
> as the `is_page_loaded` sweep above: this sweep (in
> `pages/versions/__init__.py`) also runs during the eager import, before
> any logging handler is attached, so a log record would be swallowed
> (the same reason `core/page_factory.py`'s duplicate-registration check
> uses `warnings.warn`).  The warning lands in **pytest's warnings
> summary** (and, under `-W error`, **fails the run**).  A class that is
> *deliberately* an un-registered base/helper in a versioned module opts
> out with `__skip_version_check__ = True` (the version-side parallel of
> `__skip_is_page_loaded_check__`).
>
> Belt-and-braces: a one-liner grep before committing catches it even
> earlier:
>
> ```powershell
> Get-ChildItem pages/versions/v2/*.py -Exclude __init__.py |
>   Where-Object { -not (Select-String -Path $_ -Pattern "@version_page" -Quiet) }
> ```
>
> Should return **zero files** — every v2 module must apply the
> decorator.  (`-Exclude __init__.py` drops the package marker; the
> per-file `-not (… -Quiet)` keeps only modules where `@version_page` is
> absent.  A bare `-NotMatch` would filter non-matching *lines*, not
> files — hence the per-file `-Quiet` form.)

---

## 2. Adding a New App Version

The framework currently targets V1 and V2 of ShopMock.  If you
introduce V3 (e.g., a new SUT or a major rework):

1. **Add to `core/types.py`:**

   ```python
   class AppVersion(StrEnum):
       V1 = "1.0"
       V2 = "2.0"
       V3 = "3.0"
   ```

2. **Create `pages/versions/v3/__init__.py`** (can be empty — the
   autodiscovery picks up any `.py` modules inside).

3. **Add v3 page overrides** as needed using
   `@version_page(BaseClass, AppVersion.V3)`, redefining only the
   getters whose markup changed.

4. **Register a new environment** in `config/environments.json`.
   `APP_VERSION` must match the new enum member's VALUE exactly — the
   deselection hook compares the two as strings:

   ```json
   "shopmock_v3": {
       "APP_VERSION": "3.0",
       "APP_URL": "http://localhost:5003",
       "USER_EMAIL": "customer@shopmock.io",
       "USER_NAME": "John Doe",
       "USER_PASSWORD": "__SET_VIA_TEST_PASSWORD_ENV_VAR__"
   }
   ```

5. **Add a `v3_only` marker** in `pytest.ini` + a deselection branch in
   `tests/conftest.py::pytest_collection_modifyitems` to mirror the
   existing v1/v2 auto-deselect pattern.  Not optional in practice: that
   chain is `if V1 … elif V2 … else: warn`, so a third version falls
   through to the `else` and runs with version deselection OFF — the
   `UserWarning` you get at collection is telling you to add the branch.

   **A third version also forces a shape change, not just a branch.**
   `unwanted_marker` is a single string today, and that works only because
   two versions deselect one marker each (V1 → `v2`, V2 → `v1_only`).  A V3
   run has to deselect **both** `v2` and `v1_only`, and the V1/V2 runs now
   have to deselect `v3_only` as well — so the scalar must become a
   collection, and its two consumers move with it: the
   `unwanted_marker in cli_marker_expr` opt-out (which becomes per-marker
   rather than all-or-nothing) and the `item.get_closest_marker(...)`
   deselect test (which becomes an `any(...)`).  Budget for that edit —
   mirroring the existing branch alone will not work.
   See
   [`destructive` / `parallel_safe` markers + two-phase CI](INTENTIONAL_DECISIONS.shared.md#9-destructive--parallel_safe-markers--two-phase-ci).

**Never** keep legacy enum entries "just in case" — once a version is
unused, delete it.  Ghost versions invite new code to depend on them.

---

## 3. Adding a New Component

Extract a UI fragment into a component when it is **cohesive** — one root,
one set of locators, behaviour that makes sense on its own (top navbar,
breadcrumbs, flash messages, modal dialog, shared search bar).  Appearing on
two or more pages is the usual sign, not the criterion: a self-contained
panel or form body used by one page is still worth extracting when it would
otherwise swamp that page.  A component is just a `BasePage` subclass with no
`PATH` (it never navigates) — so the `__init_subclass__` readiness
sweep and the `PATH`-sentinel `RuntimeError` stay invisible to it.

### Step 1 — Component class: `pages/components/breadcrumbs.py`

```python
"""Breadcrumbs component — shared across catalog / product / category pages.

Locators are native ``Locator`` getters.  Cross-page navigation waits
on the destination's ``PATH`` via ``wait_for_url`` so the component
never reaches into another page's internals.
"""
from __future__ import annotations

import allure
from playwright.sync_api import Locator

from core.base_page import BasePage
from core.page_factory import PageFactory
from infrastructure.action_logging import named, reader_step
from utils.selector_escape import css_string


class Breadcrumbs(BasePage):
    """The page's breadcrumb trail: read it, or follow it back to the catalog."""

    @property
    def _root(self) -> Locator:
        return self.page.locator("[data-testid='breadcrumbs']")

    @property
    def _items(self) -> Locator:
        return self.page.locator("[data-testid='breadcrumbs'] [data-crumb]")

    def _crumb(self, label: str) -> Locator:
        # A runtime value going into a selector ALWAYS goes through
        # utils/selector_escape (a label like "Women's Shoes" would otherwise
        # break the selector), and named(..., owner=self) keeps the action log
        # readable.  See "Locator Conventions" below — escaping is mandatory.
        return named(
            self._root.locator(f"[data-crumb='{css_string(label)}']"),
            f"crumb {label}",
            owner=self,
        )

    def is_visible(self) -> bool:
        return self._root.is_visible()

    @reader_step("Get visible breadcrumb labels")
    def get_labels(self) -> list[str]:
        # Settle once on the first crumb, then read: ``.all()`` on a trail that
        # has not rendered yet would quietly answer "no crumbs".
        self._items.first.wait_for(state="visible")
        return [
            label
            for el in self._items.all()
            if (label := el.get_attribute("data-crumb"))
        ]

    # Plain string — the `named()` label above already puts the crumb
    # into the action log, so the report loses nothing.
    @allure.step("Click breadcrumb")
    def click_to_catalog(self) -> "CatalogPage":
        from pages.catalog_page import CatalogPage
        self._crumb("Catalog").click()
        self.page.wait_for_url(f"**{CatalogPage.PATH}")
        return PageFactory.create(CatalogPage, self.page).wait_until_loaded()
```

### Step 2 — Compose into a page

```python
class CatalogPage(BasePage):
    PATH = "/catalog"

    def __init__(self, page: Page, timeout: float | None = None) -> None:
        super().__init__(page, timeout=timeout)
        # Annotate: PageFactory.create resolves through a registry, so inference
        # through it is unreliable — without these, page.navbar.… goes unresolved.
        self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
        self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)
        self.breadcrumbs: Breadcrumbs = PageFactory.create(Breadcrumbs, page, timeout=timeout)
```

Tests then read `catalog.breadcrumbs.get_labels()` without duplicating
the locator/logic across every page that has breadcrumbs.

**Always compose components through `PageFactory.create`:**

- **`PageFactory.create(SomeComponent, page, timeout=timeout)`** is the
  rule for **every** factory-compatible component — whether or not it has
  a v2 override registered *today*.  The construction guard
  (`tests/test_no_direct_page_construction.py`) rejects direct
  `SomeComponent(page, …)` construction of any factory-compatible BasePage
  subclass (one whose `__init__` is `(page, <optional-only>…)`), so the
  factory is not optional.  `CustomerNavbar` and `AdminNavbar` are the
  version-varying cases: `pages/versions/v2/customer_navbar.py` registers
  `@version_page(CustomerNavbar, AppVersion.V2)` to add the wishlist +
  change-password navigation, and `pages/versions/v2/admin_navbar.py`
  registers `@version_page(AdminNavbar, AppVersion.V2)` because v2 dropped
  the `id` attributes from the nav items and added a Categories link.  In
  both cases the factory hands back the right subclass per
  `Settings.app_version` — so an edit to either base component needs the
  same edit in its v2 twin.
- **`FlashMessages` has no v2 override at all** — there is no
  `pages/versions/v2/flash_messages.py`.  It is *still* composed as
  `PageFactory.create(FlashMessages, page, timeout=timeout)` (all 25 real
  pages do this) so the one contract holds uniformly and the guard stays
  green.  When no override is registered, `create` simply returns the
  base class — the registry lookup is cheap, and routing everything
  through it means adding a v2 override later needs **zero** edits at the
  call sites.

---

## 4. Adding a New Workflow

Create a workflow when a flow spans **two or more pages** and is
reused across multiple tests.  Workflows live in `workflows/` and
follow strict rules:

- **Never assert** — return page objects / data, the test asserts on it.
- **Never touch Playwright directly** (`page.locator`, `page.goto`) —
  compose `PageFactory.create()` + page-object methods.
- Use `@allure.step` to create readable report hierarchies.

URL construction goes through `BasePage.navigate_to(base_url)` /
`navigate_to_and_wait(base_url)`, which use each page's `PATH` class
attribute — workflows never hardcode URL paths.

> **Navigation fails loudly on a broken route.** `open()` (reached via
> `navigate_to` / `navigate_to_and_wait`) checks the response after
> `goto(...)` and raises **`NavigationHTTPError`** (a `RuntimeError`
> subclass, defined in `core/base_page.py`) when the status is `>= 400`,
> naming the URL and exact status.  Without it a `404`/`500` body would
> be treated as a successful navigation and surface two steps later as a
> confusing `is_page_loaded` / locator timeout.  Because it subclasses
> `RuntimeError`, broad handlers still catch it, but a dedicated subclass
> lets a caller distinguish an **environment** failure (SUT down / route
> removed) from a plain programmer-contract `RuntimeError` (e.g. the
> missing-`PATH` guard).  Don't catch-and-swallow it — a raised
> `NavigationHTTPError` means the SUT or the `PATH` is wrong.

### Example — `workflows/recommendations_workflow.py`

```python
"""RecommendationsWorkflow — sign in → open recommendations → add picks."""
from __future__ import annotations

import allure
from playwright.sync_api import Page

from config.env_model import Environment
from core.page_factory import PageFactory
from pages.recommendations_page import RecommendationsPage
from workflows.auth_workflow import AuthWorkflow


class RecommendationsWorkflow:
    """Orchestrates the customer recommendations flow."""

    def __init__(self, page: Page) -> None:
        self.page = page

    @allure.step("Open recommendations as customer")
    def open_as_customer(self, env: Environment) -> RecommendationsPage:
        """Sign in, THEN open the page.  For a test with no login fixture."""
        AuthWorkflow(self.page).login_as_customer(env)
        return self.open_for_signed_in_customer(env)

    @allure.step("Open recommendations for an already signed-in customer")
    def open_for_signed_in_customer(self, env: Environment) -> RecommendationsPage:
        """Open the page WITHOUT signing in — for a test whose fixture already did.

        Signing in twice is not harmless: ``login_as_customer`` opens ``/login``,
        which the SUT redirects to ``/catalog`` for an authenticated session, so
        ``navigate_to_and_wait`` fails with ``Navigation landed on '/catalog',
        expected '/login'``.  Offer both entry points and let the test pick.
        """
        recs = PageFactory.create(RecommendationsPage, self.page)
        # ``navigate_to_and_wait`` opens base_url + PATH and web-first
        # waits (``wait_for_url``) until the URL settles past any pending
        # redirect.  See INTENTIONAL_DECISIONS.shared.md — Web-first navigation.
        return recs.navigate_to_and_wait(env.app_url)

    @allure.step("Add all currently-visible recommendations")
    def add_all_visible(self, recs: RecommendationsPage) -> list[str]:
        skus = recs.get_visible_skus()
        for sku in skus:
            recs.add_to_cart(sku)
        return skus
```

### Post-navigation sync (web-first)

A navigator that lands on a *new* page must hand a **ready** page object
back to the caller.  Two web-first patterns, depending on whether the
destination has a stable URL — and they do **not** live in the same layer,
so read the layer note on each before copying it:

- **Destination has a `PATH`** — after the click, wait on the URL, then
  hand the page back through its own readiness wait:

  ```python
  self._cart_link.click()
  cart = PageFactory.create(CartPage, self.page)
  self.page.wait_for_url(f"**{cart.PATH}")   # native, no retry loop
  return cart.wait_until_loaded()            # the right URL is not a rendered page
  ```

  This is exactly what every navbar navigator does
  (`CustomerNavbar.click_cart` / `click_catalog` / `click_sign_out`,
  the v2 `click_wishlist`, …), and `tests/test_readiness_contract.py`
  fails on a bare `return cart` anywhere after such a `wait_for_url`.
  `LoginPage.sign_in`, `AdminLoginPage.sign_in` and `RegisterPage.submit`
  are the deliberate exception, and only in their timeout handler: they
  give the redirect the probe tier and return the destination even when it
  never arrives (a rejection, or a redirect slower than the probe), so the
  caller decides from the URL or the flash.  On success they return
  through `wait_until_loaded()` like everything else.

- **Destination has no `PATH`** (dynamic-id detail page, or a panel
  that swaps in without a URL change) — there is no URL to wait for, so
  hand it back through its own readiness wait straight away:

  ```python
  self._view_button.click()
  detail = PageFactory.create(OrderDetailPage, self.page)
  return detail.wait_until_loaded()   # waits on the detail page's own anchor
  ```

  The PATH-less page therefore implements `wait_until_loaded()` too, on
  the same anchor as its `is_page_loaded()`.  The navigator never waits on
  the destination's private elements itself (`expect(detail._number)`):
  the destination is the one place that knows its anchor, and a v2
  override that moves it then fixes every navigator at once.
  `tests/test_readiness_contract.py` fails on such a reach-in.

Why this is needed: `PageFactory.create(NextPage, page)` is a Python
object instantiation, not a Playwright action — Playwright auto-waits
on the *next* locator action but cannot auto-wait on a navigation that
has not been driven yet.  See
[Web-first navigation via `wait_for_url`](INTENTIONAL_DECISIONS.shared.md#4-web-first-navigation-via-wait_for_url--the-path-less-wait_until_loaded-fallback).

> **Import the destination class INSIDE the navigator method, not at module
> top.**  Navigator pairs reference each other — `AdminCategoriesPage` opens
> `AdminCategoryFormPage`, which navigates back — so a module-level import is a
> circular import that fails at **collection time**, taking the whole suite with
> it, not just your test.  The function-scoped import breaks the cycle:
>
> ```python
> def click_new(self) -> "AdminCategoryFormPage":
>     from pages.admin_category_form_page import AdminCategoryFormPage
>     ...
> ```
>
> The repo applies this at **40 navigator sites across 22 files**; the return
> type stays a string annotation so the signature needs no *runtime* import.
> This is the one sanctioned exception to top-of-module imports.

> **…and re-declare the destination under `if TYPE_CHECKING:`.**  The
> function-scoped import fixes the runtime cycle but leaves the name invisible
> to static analysis: `-> "NextPage"` is then just a string, and your IDE cannot
> tell what a navigator returned.  The symptom is concrete — "Find Usages" on
> `CartPage.get_total_value` lists every same-named method on all five page
> objects that define one, instead of only the call sites that actually reach
> yours.
>
> Adding the name back under `TYPE_CHECKING` costs nothing at runtime (the block
> is never executed, so no cycle is created) and makes Go-to-Declaration,
> autocomplete, Rename and type checkers exact:
>
> ```python
> from typing import TYPE_CHECKING
>
> if TYPE_CHECKING:
>     from pages.admin_category_form_page import AdminCategoryFormPage
> ```
>
> **Annotate composed components too.**  `PageFactory.create` is generic, but it
> resolves its class through a registry and carries a `# type: ignore` on the
> return, so inference through it is unreliable.  Say the type outright —
> otherwise every `page.navbar.…` chain goes unresolved and the usages above
> come back as "dynamic":
>
> ```python
> self.navbar: CustomerNavbar = PageFactory.create(CustomerNavbar, page, timeout=timeout)
> self.flash: FlashMessages = PageFactory.create(FlashMessages, page, timeout=timeout)
> ```
>
> Applied repo-wide: **22 page objects** carry a `TYPE_CHECKING` block and **49**
> component attributes are annotated, so all **85** navigator return annotations
> resolve statically.

### Existing workflows (real examples)

| File                              | Purpose                                                                                |
|-----------------------------------|----------------------------------------------------------------------------------------|
| `workflows/auth_workflow.py`      | `login_as_customer(env)`, `login_as_admin(env)`, `login_with_credentials(env, email, password)`, `register_new_customer(env, ...)`, `logout(page_with_navbar)` |
| `workflows/catalog_workflow.py`   | `add_to_cart_and_view_cart(catalog_page, sku, quantity=1)` shortcut composing catalog → product → cart |
| `workflows/admin_workflow.py`     | Admin product CRUD: `create_product`, `edit_product`, `delete_product`, `try_create_product_expecting_failure` |
| `workflows/checkout_workflow.py`  | `complete_checkout(cart_page, *, shipping, card, delivery_method)` (keyword-only after `cart_page`) — version-aware: v1 single-page + v2 four-step (`shipping → delivery → payment → review`) checkout |

`AuthWorkflow._open` is the canonical thin wrapper: `PageFactory.create`
then `navigate_to_and_wait` — every method that opens a page goes
through it so they all return a ready page object.

One documented exception: `login_as_admin` navigates with raw
`navigate_to` instead, because the SUT bounces an already-authenticated
admin from `/admin/login` to `/admin/`, and `navigate_to_and_wait` would
raise on exactly those runs — inside the cleanup that undoes destructive
admin mutations, leaking shared state. It reads `page.url`
and branches instead. See INTENTIONAL_DECISIONS.shared.md, *Web-first
navigation via `wait_for_url`* → "When to use raw `navigate_to`".

---

## 5. Writing a New Test

### Required elements per test class

- `@allure.epic("ShopMock")`
- `@allure.feature("<area>")`  (e.g., `"v2: Wishlist"`, `"Customer Catalog & Cart"`)
- Optional `@allure.tag("v2")` on v2-only classes

### Required elements per test method

- `@allure.story("<one-line scenario>")`
- `@allure.severity(allure.severity_level.<LEVEL>)`
  (`CRITICAL` / `NORMAL` / `MINOR` / `TRIVIAL` / `BLOCKER`) — exactly one,
  on the function; `tests/test_marker_taxonomy.py` enforces it

  > **Severity is the blast radius of a FAILURE, not the polarity of the
  > test.** These are two different questions and it is easy to answer the
  > wrong one: `smoke` / `regression` says *which suite runs this*, severity
  > says *how bad is it if this goes red*. A negative test is not
  > automatically `MINOR` — ask what is true about the product when it fails.
  >
  > - **`CRITICAL`** — a security boundary is open: unauthorised access, data
  >   exposed across accounts, an authentication or authorisation bypass. Also
  >   a money path that is completely unavailable. Most of these are negative
  >   tests: `test_customer_cannot_view_another_customers_order` red means
  >   customers read each other's orders.
  > - **`NORMAL`** — a functional defect: wrong data, wrong arithmetic, a
  >   feature that misbehaves. Money that is merely *wrong* (an expired coupon
  >   still honoured) lands here, not in `CRITICAL`.
  > - **`MINOR`** — cosmetic or convenience, or admin-side data-integrity
  >   validation where the blast radius stops at one admin's form submission.
  >
  > The trap this rule closes: severity used to track the marker
  > mechanically, so a rejection-path test defaulted to `MINOR`. That put
  > six authn/authz boundary tests — including an IDOR and two privilege-
  > escalation checks — at the LOWEST triage rank, next to "reset filters",
  > and a seventh — a blocked account still able to sign in — only one rank
  > above. A reviewer working a red report top-down would have reached the
  > security failures last.
- At least one **run marker** — `@pytest.mark.smoke` or `@pytest.mark.regression`
  today (several are fine); `destructive` / `parallel_safe` / `v2` do not
  count, they say how a test runs, not which suite picks it up
- `@pytest.mark.v2` if the test exercises v2-only features
- `@pytest.mark.v1_only` if the test relies on v1 markup that v2
  removed
- `@pytest.mark.destructive` if the test mutates shared seeded state
  (or `@pytest.mark.parallel_safe` if it mutates only unique entities)
- `@allure.testcase("SM-TC-NNN")` if the test automates a manual case in
  `test-cases/`, and that case's **Automated by:** line set to the test's
  node id — both or neither, one test per case. The report renders the id as
  a link to the case file; `tests/test_test_case_corpus.py` fails when the
  two sides disagree, or when the case's Suite, Mutates or Version contradict
  the markers above

### Tests assert on page-object methods — **never on locators**

This is the load-bearing rule of the layer contract
([strict POM layer contract](INTENTIONAL_DECISIONS.shared.md#6-strict-pom-layer-contract--tests-assert-on-page-object-snapshots)).
The page objects are web-first **internally** (they call
`expect(locator).to_be_visible()` and `wait_for_url(...)` before
returning), so by the time a method returns, the state is settled and
the test can assert on the **return value** with a plain `assert`:

```python
# ✅ Correct — assert on what the page object returns (a snapshot)
assert cart.get_item_count() == 2
assert cart.has_row_for_sku(SKU_WIRELESS_MOUSE)
assert catalog.is_page_loaded()

# ❌ Wrong — never reach a locator into the test layer
assert cart.page.locator("#summary-items").inner_text() == "2"
expect(cart.page.locator("#summary-items")).to_have_text("2")
```

`expect(locator)` is the **right** tool — but it belongs *inside* the
page object, not the test.  Using it in a test leaks a locator (and
the page's internal markup) into the test layer, which is exactly what
the page-object boundary exists to prevent.

### An assertion that can fail

`tests/test_assertion_strength.py` rejects the mechanical shapes — no
assertion, presence only, a reading compared with itself. It cannot see an
assertion that is merely too weak to catch the defect the test exists for.
Three rules for that:

1. **Action + reset = baseline does not prove the action works.** A filter that
   does nothing passes "after the filter `count <= before`, after the reset
   `count == before`". Where the semantics guarantee a change, demand it
   strictly — `test_can_reset_filters` requires the search to leave `[]`, then
   requires named products back after **Reset**. Keep a weak inequality only
   where "no change" is a legal outcome, with a comment saying why, so nobody
   later "tightens" it into a false failure.
2. **Take the exact expectation from an independent reading of the same
   surface** — the same widget before and after the action, a total
   recomputed from the rows it sums, the CSV export against the table it
   exports. Do not compare labels across two widgets that format them
   differently (the admin order list shows the customer's e-mail, the order
   page the full name); their values are not guaranteed equal.
3. **Calibrate a tightening on data, not intuition.** Before turning `<=` into
   `<` or `>=` into `==`, check the new assertion against the values a green
   run recorded on EVERY version — the `ASSERT OK … => …` lines in
   `reports/run_<timestamp>_<env>/test.log` carry them. And under `-n` an exact
   count or list of shared data is a race: parallel-safe tests add and delete
   catalog products while yours runs, which is why the reset test names
   seeded products instead of comparing the whole list.

An absolute value beats a relative one for the same reason: `== 2` catches a
reader that is off by one, `== count_before + 1` reads the same wrong number on
both sides and stays green (the v2 review canary, README → "Seeded defects").

### Test file template — `tests/e2e/test_recommendations.py`

```python
"""Customer recommendations — visibility + add-to-cart from recommendations."""
from __future__ import annotations

import allure
import pytest

from test_data.products import SKU_COFFEE_MUG, SKU_WIRELESS_MOUSE
from workflows.recommendations_workflow import RecommendationsWorkflow


@allure.epic("ShopMock")
@allure.feature("v2: Recommendations")
@allure.tag("v2")
@pytest.mark.v2
class TestV2Recommendations:
    """Verify the v2 personalised recommendations grid."""

    @allure.story("Recommendations show the seeded products in ranking order")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.regression
    def test_recommendations_grid_renders(self, page, env):
        workflow = RecommendationsWorkflow(page)
        recs = workflow.open_as_customer(env)

        # An exact, independent expectation (the seed), not "at least one
        # card": a grid that renders the wrong products must fail this.
        with allure.step("The grid lists the seeded recommendations, in order"):
            assert recs.get_visible_skus() == [SKU_WIRELESS_MOUSE, SKU_COFFEE_MUG]

    @allure.story("Add to cart from the recommendations grid")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    # ``destructive``, NOT ``parallel_safe``: the cart belongs to the SHARED
    # seeded customer, so this mutation outlives the test and would collide
    # with any other cart test running concurrently.  ``parallel_safe`` is
    # only for mutations scoped to a UNIQUE entity (unique_sku / unique_email
    # / a throw-away account) — and it silences the missing-marker heuristic,
    # so choosing it wrongly hides the warning that would have caught this.
    @pytest.mark.destructive
    def test_add_to_cart_from_recommendation(
        self, request, page, env, customer_with_empty_cart,
    ):
        workflow = RecommendationsWorkflow(page)
        # ``customer_with_empty_cart`` already signed in (via
        # ``logged_in_catalog`` → ``AuthWorkflow.login_as_customer``), so use the
        # signed-in entry point.  Calling ``open_as_customer`` here would sign in
        # a SECOND time: that opens ``/login``, which the SUT redirects to
        # ``/catalog`` for an authenticated session, and ``navigate_to_and_wait``
        # then raises ``Navigation landed on '/catalog', expected '/login'``.
        recs = workflow.open_for_signed_in_customer(env)

        def empty_the_cart() -> None:
            # Idempotent: leaves an already-empty cart untouched, so it is
            # safe both after a pass and after a mid-test crash.
            with allure.step("Cleanup: empty the cart"):
                recs.navbar.click_cart().clear_all_items()
        request.addfinalizer(empty_the_cart)

        with allure.step(f"Add {SKU_WIRELESS_MOUSE} from recommendations"):
            recs.add_to_cart(SKU_WIRELESS_MOUSE)

        with allure.step("Flash success + cart shows the item"):
            assert recs.flash.has_success()
            cart = recs.navbar.click_cart()
            assert cart.has_row_for_sku(SKU_WIRELESS_MOUSE)
```

### Destructive tests need a cleanup finalizer **AND** the `destructive` marker

If a test mutates seeded data (blocks a user, edits a profile, creates
an admin entity that will outlive the test, changes cart contents that
persist across logout), do **two** things — with the exceptions on the
cleanup half spelled out in section 9 and in
[Cleanup in a finalizer + pre-test reset for destructive tests](INTENTIONAL_DECISIONS.shared.md#14-cleanup-in-a-finalizer--pre-test-reset-for-destructive-tests),
which is why only 5 of the 25 shipped `@destructive` tests register one:

1. **Register an idempotent cleanup with `request.addfinalizer(...)`** on the
   line right before the mutation (or right after the record it removes is
   named), plus a defensive pre-test reset.  Not `try/finally`: an exception
   raised in a `finally` replaces the one in flight, so a cleanup that also
   fails becomes the test's reported verdict (Allure: **broken**, with the
   cleanup's error), while a finalizer's failure is reported as a separate
   teardown error and the test's own assertion stays the verdict. See
   `tests/e2e/test_catalog_and_cart.py::TestCatalogAndCart::test_cart_survives_logout_login`.

2. **Apply `@pytest.mark.destructive`** on the test (or on the class
   if every test in it is destructive).  CI runs destructive tests
   serial and everything else in parallel via `pytest-xdist` — without
   the marker your test races on shared seeded state and produces
   non-deterministic failures.  See
   [`destructive` / `parallel_safe` markers + two-phase CI](INTENTIONAL_DECISIONS.shared.md#9-destructive--parallel_safe-markers--two-phase-ci).

```python
@allure.story("Admin can block a customer and unblock them")
@allure.severity(allure.severity_level.CRITICAL)
@pytest.mark.regression
@pytest.mark.destructive    # ← required for the two-phase parallel CI
def test_admin_can_toggle_block_for_customer(self, request, v2_env, admin_at_dashboard):
    users = admin_at_dashboard.navbar.open_users()
    # 1. Defensive pre-test reset (idempotent)
    if users.is_blocked(CUSTOMER_JANE.email):
        users.toggle_block_for(CUSTOMER_JANE.email)

    # 2. Restore — idempotent, registered BEFORE the mutation
    def unblock_jane() -> None:
        if users.is_blocked(CUSTOMER_JANE.email):
            users.toggle_block_for(CUSTOMER_JANE.email)
    request.addfinalizer(unblock_jane)

    # 3. Body
    assert users.is_active(CUSTOMER_JANE.email)
    users.toggle_block_for(CUSTOMER_JANE.email)
    assert users.is_blocked(CUSTOMER_JANE.email)
```

Three cleanup shapes beyond that, all decided by *what would undo this if my
test died right here?*:

- **A cleanup that must run mid-test**, before a later step of the same test,
  cannot wait for teardown. It goes in a `finally`, and then the tidy-up —
  never a step whose outcome the test asserts — sits inside
  `with contextlib.suppress(Exception):`, so it cannot replace the verdict.
- **`destructive` with no cleanup at all** is right in exactly two cases:
  something re-establishes the baseline before the next reader (a clean-start
  fixture such as `customer_with_empty_cart`), or nothing can undo the
  mutation — then the marker is the whole contract.
- **A test that changes nothing gets no axis-2 marker** — neither
  `destructive` nor `parallel_safe`; `parallel_safe` is for a test that mutates
  only what it created.

### Flaky-test policy: one automatic rerun

The suite runs with `--reruns=1 --reruns-delay=2` (pytest-rerunfailures,
in `pytest.ini` `addopts`), so a test that fails is retried **once**
after a 2 s pause — enough to absorb a single transient hiccup without
masking a real regression.  **This is not a licence to ship flaky
tests:** a test that only passes on the retry is a bug to fix, not
tolerate.  Playwright artefacts are captured **on failure only** —
`--tracing=retain-on-failure`, `--screenshot=only-on-failure`,
`--video=retain-on-failure` — and the failure-artefact hook is
**rerun-aware**: each attempt's screenshot / page source / console log
is suffixed with `report.when` + `attempt{n}` + the nodeid, so a retry
never overwrites the first attempt's evidence.

### Available fixtures (excerpt)

| Fixture                            | Scope     | Description                                                                  |
|------------------------------------|-----------|------------------------------------------------------------------------------|
| `page`                             | function  | Playwright `Page` from the framework's own `context` fixture, with the console buffer attached and the action + navigation timeouts from Settings |
| `env`                              | session   | Typed `Environment` with `.app_url`, `.user_email`, `.admin_email`, …        |
| `settings`                         | session   | Validated framework config (Pydantic singleton)                              |
| `logged_in_catalog`                | function  | Customer signed-in on `/catalog`                                             |
| `admin_at_dashboard`               | function  | Admin signed-in on the dashboard                                             |
| `customer_with_empty_cart`         | function  | Customer signed-in + cart cleared (incl. v2 coupon)                          |
| `customer_with_empty_wishlist`     | function  | (v2) Customer signed-in + wishlist cleared                                   |
| `customer_with_one_item_in_cart`   | function  | Customer signed-in with one `SKU_WIRELESS_MOUSE` on `/cart`                  |
| `v2_env`                           | function  | `env` (skipped on v1) — defensive safety net for positional v2 selection     |

The full list lives in `tests/conftest.py`.

---

## 6. Adding a New Environment

1. **Add to `config/environments.json`** (gitignored — adopters
   create from `environments.example.json`):

   ```json
   "staging_v2": {
       "APP_VERSION": "2.0",
       "APP_URL": "https://staging.shopmock.example.com",
       "USER_EMAIL": "qa-customer@shopmock.example.com",
       "USER_NAME": "QA Customer",
       "USER_PASSWORD": "__SET_VIA_TEST_PASSWORD_ENV_VAR__",
       "ADMIN_EMAIL": "qa-admin@shopmock.example.com",
       "ADMIN_NAME": "QA Admin",
       "ADMIN_PASSWORD": "__SET_VIA_TEST_ADMIN_PASSWORD_ENV_VAR__"
   }
   ```

   Both checks now happen at **session start**, on the controller, before any
   test is scheduled: `pytest_sessionstart` loads the file — a missing file,
   malformed JSON or an unknown `--env` ends the run right there with one
   `pytest.UsageError` and exit 4 — and then runs the selected entry through
   `Environment.from_dict` (required keys present, `APP_URL` a real http(s)
   URL, emails well-formed), which fails the same way.  The entry check used to
   arrive at the first test's fixture setup; it was moved precisely so a typo
   costs one readable line instead of a mid-run surprise.

   One field escapes that validation by design: `APP_VERSION` is typed
   as a bare `str`, so `from_dict` accepts any non-empty value.  It must
   still equal an `AppVersion` member exactly (`"1.0"` / `"2.0"`), because
   `pytest_collection_modifyitems` compares it character for character to
   decide version deselection.  A near-miss is reported first by a
   `UserWarning` at collection; every test then ERRORS at `settings` fixture
   setup with a pydantic `ValidationError` — see
   [`destructive` / `parallel_safe` markers + two-phase CI](INTENTIONAL_DECISIONS.shared.md#9-destructive--parallel_safe-markers--two-phase-ci).

2. **Run with:**

   ```powershell
   $env:TEST_PASSWORD       = '<...>'
   $env:TEST_ADMIN_PASSWORD = '<...>'
   pytest --env=staging_v2
   ```

   Passwords are injected from `TEST_PASSWORD` /
   `TEST_ADMIN_PASSWORD` env vars (the JSON only holds the sentinel) —
   never commit real secrets.  In diagnostics they are wrapped in
   `utils/secret.py::Secret`, which masks them as `****` in the
   `Environment` repr, logs, and `@allure.step` params while the real
   value still fills forms (an empty password renders blank, no stars).
   The one channel `Secret` cannot close is your own `assert`: a passing
   assert is written to `test.log` with the values it compared (RUNNING.md
   §2), so never `assert` on a secret's value.
   The whole session skips with a clear message if `TEST_PASSWORD` is
   unset — and because a fully-skipped session would otherwise exit 0 and
   pass for a green build, the run then exits **4** instead, and its error
   lists the skip reasons that actually fired rather than assuming
   `TEST_PASSWORD` (see
   [A run that executes nothing must not exit 0](INTENTIONAL_DECISIONS.shared.md#36-a-run-that-executes-nothing-must-not-exit-0)).
   A missing `TEST_ADMIN_PASSWORD` skips only the admin tests
   (lazily, via the function-scoped `require_admin_credentials` fixture) —
   a customer-only run still executes.  Set
   `FW_REQUIRE_AUTHENTICATION_DATA=false` for a login-less SUT (SSO /
   anonymous), which skips the credential gate entirely.

   > **The flag skips the CREDENTIAL GATE, not the `environments.json`
   > schema.**  `Environment.from_dict` still requires all five keys to be
   > present, and all of them except `USER_PASSWORD` to be **non-empty** —
   > `USER_EMAIL` must additionally match the email validator.  So a
   > login-less entry keeps the user block and empties only the password:
   >
   > ```json
   > {
   >   "APP_URL": "https://sso.internal.example.com",
   >   "APP_VERSION": "2.0",
   >   "USER_EMAIL": "sso-user@example.com",
   >   "USER_NAME": "SSO User",
   >   "USER_PASSWORD": ""
   > }
   > ```
   >
   > Dropping `USER_EMAIL` / `USER_NAME` fails at load with
   > `Environment config missing required keys: …`, and blanking them fails
   > with `… has empty values for: …`.

   > **Rule — declare the gate wherever you sign in as admin.**  Because
   > that gate is *lazy*, it only fires for tests that actually request it.
   > `admin_at_dashboard` already depends on it, so a test using that
   > fixture is covered.  A test that instead calls
   > `AuthWorkflow(page).login_as_admin(env)` directly **must list
   > `require_admin_credentials` in its own signature** — otherwise a
   > missing `TEST_ADMIN_PASSWORD` makes it submit an empty password and
   > die on a dashboard-URL timeout instead of skipping cleanly.

If the env targets a new app version, add it to `AppVersion` in
`core/types.py` first (see Section 2 above).  Framework knobs (browser,
headless, timeouts, viewport, slow-mo) come from the **process**
environment under the `FW_` prefix — either exported (`$env:FW_...` /
`export FW_...`) or written to the repo-root `.env`, which
`tests/conftest.py` loads into that environment at import.  The file is
deliberately not bound to `Settings` via `env_file=`: that source ignores
`env_prefix` and would hand a non-`FW_` key (`TEST_PASSWORD`) to the model,
tripping `extra='forbid'`.  For what belongs in `.env` versus
`config/environments.json`, and where each kind of typo surfaces, see
[README — Which file does what](README.md#which-file-does-what--the-practical-answer).
They are
validated by Pydantic `Settings` (`extra="forbid"`) — but note
`extra="forbid"` does **not** catch a mistyped `FW_*` var from the
process env: pydantic-settings' env source silently drops unknown
`FW_`-prefixed keys, so as far as **Pydantic** is concerned
`FW_BROWSEER=chromium` is ignored, not rejected.  `forbid` only guards
stray keys passed programmatically / via init.

That gap is closed separately: `config/settings.py::assert_known_env_vars()`
scans the process environment at `tests/conftest.py` import time and raises
`RuntimeError: Unknown FW_* environment variable(s): FW_BROWSEER`, aborting the
run before a single test collects.  So a typo **does** fail loudly — just not
through `extra="forbid"`.  Pinned by `tests/unit/test_env_sweep_units.py`.  See
[Pydantic Settings `extra="forbid"`](INTENTIONAL_DECISIONS.shared.md#8-pydantic-settings-extraforbid).

The third flank — code that skips `Settings` and reads `os.environ` itself —
has its own guard: `tests/unit/test_env_var_inventory.py` keeps a hand-written
ledger of the four deliberate raw reads (`TEST_PASSWORD`, `TEST_ADMIN_PASSWORD`,
`PYTEST_XDIST_WORKER`, `PYTEST_DEBUG_TEMPROOT`) and fails on a new one nobody
documented, or a documented one nothing reads any more.  A new variable goes
through `Settings`; if it genuinely cannot (a secret, a value the runner sets),
extend the ledger and name the variable in the docs in the same change.

### Timeout tiers (`FW_*`, seconds → ms at the `BasePage` boundary)

There is **not** a single timeout.  `BasePage` stores three **named
tiers** (all defaults in **seconds**, converted to ms once via the
private `_ms()` helper).  Page objects reference the named attribute —
`self._probe_timeout`, `self._page_load_timeout` — instead of
hardcoding a raw ms literal, so every wait stays tunable:

| Env var | Attribute | Default | Tier |
|---|---|---|---|
| `FW_PROBE_TIMEOUT`      | `self._probe_timeout`      | `2.0` s  | shortest — optional / expected-absent probes |
| `FW_DEFAULT_TIMEOUT`    | `self._timeout`            | `5.0` s  | ordinary actions only (per-page `set_default_timeout`) |
| `FW_PAGE_LOAD_TIMEOUT`  | `self._page_load_timeout`  | `30.0` s | `goto` / `wait_for_url` upper bound |

The `probe` tier is genuinely consumed — e.g. `pages/login_page.py`
(`wait_for_url(..., timeout=self._ms(self._probe_timeout))`) and
`core/base_page.py::navigate_to_and_wait` (the brief post-goto landing
grace).  (A `grid_load` and an `async_job` tier existed earlier but were
removed — they had zero consumers in ShopMock.)

> A fourth tier, `FW_ASSERTION_TIMEOUT` (30 s), governs `expect(...)`
> assertions.  It is bound **once per session** in conftest (not a
> `BasePage` attribute), which is why it is absent from the per-page table
> above but appears in the ordering rule below.

`Settings` **validates the ordering at startup** (a `ValueError` if you
break it): `probe ≤ default ≤ assertion ≤ page_load`.  For the rare call that must
hand an explicit timeout to a **native** Playwright API, use the
read-only `page_load_timeout_ms` property (the page-load tier in ms) so
the site names the tier and stays tunable via `FW_PAGE_LOAD_TIMEOUT`
rather than embedding a literal.

### Action & locate logging knobs (`FW_*`)

The framework logs a Selenium-style action / locate / read trail over
the native Playwright API.  Six knobs tune it — five default `True`, and
`FW_MASK_PERSONAL_DATA` defaults `False`:

- **`FW_LOG_ACTIONS`** — master switch.  Wraps the native mutating
  actions (`click` / `fill` / `press` / `check` / …) plus `wait_for`, and
  the page-level `goto` / `reload` / `wait_for_url`, so each emits **one**
  INFO line (inside an `allure.step`) before delegating.  The **Locator** calls
  add a second line at **WARNING** when the delegated call raises, carrying the
  elapsed time and the first line of the error, after which the exception is
  re-raised untouched; `Keyboard.press` and the page-level `goto` / `reload` / `wait_for_url` wrappers log intent only.  Also gates the `expect()` assertion-logging proxy below.
- **`FW_LOG_LOCATES`** — the read/query trail (`is_visible` / `count` /
  `inner_text` / `get_attribute` / …) at **DEBUG**.  **Auto-suppressed
  under `pytest-xdist`** (`PYTEST_XDIST_WORKER` set) to keep parallel
  worker logs readable.
- **`FW_LOG_LOCATE_VALUES`** — when `True`, value-returning reads and
  `fill` / `type` payloads show the **actual** value (obvious secrets —
  password / token / cvv / … — masked); when `False`, every value is
  redacted to length only (`<N chars>`).  This is the blunt instrument:
  it removes *all* diagnostic value from the trail, not just the private
  parts.
- **`FW_MASK_PERSONAL_DATA`** (default **`False`** — the only knob in this
  family that is off by default).  ⚠️ **This is the targeted privacy
  control.**  Secrets (password / token / the qualified card tokens — see
  `_SECRETS`; a bare `card` is deliberately NOT one) are keyword-masked
  *always*, regardless of any knob — with one carve-out: an element carrying a
  MESSAGE rather than a value (`_MESSAGE_ELEMENTS`: `text-danger` /
  `invalid-feedback` / `form-text`) is never masked, because a keyword landing
  in a validation string is not a secret.  Personal data — email, name,
  address, phone — is visible by default, because the seeded shop data is
  fabricated and masking `'Doe'` to `'****'` would cost real diagnostic
  value.  Point this at an environment carrying **real** customer data
  and set `FW_MASK_PERSONAL_DATA=true`: PII is masked while the rest of
  the trail stays readable.  Prefer it over
  `FW_LOG_LOCATE_VALUES=false`, which blinds the whole trail to solve a
  narrower problem.
- **`FW_ALLURE_READ_STEPS`** — controls **only** whether the read/query
  trail — and the page objects' `@reader_step` "Get …" steps — also
  become **Allure steps**.  The DEBUG `.log` line is emitted either way,
  so `FW_ALLURE_READ_STEPS=false` gives an actions-only Allure report
  without losing the forensic text trail.
- **`FW_ALLURE_ASSERT_STEPS`** — turns each `expect(locator)` matcher into an
  Allure step of its own (the `.log` line is written either way).

`expect(locator)` assertions are logged too, via an `_ExpectProxy`
installed in `tests/conftest.py` (gated on `FW_LOG_ACTIONS`): it wraps the
assertion object, so each matcher call logs `Expect [Owner.field] to …` when
it runs, and it forwards every other attribute (including `set_options`).  It **must** patch
`playwright.sync_api.expect` **before** the eager `import pages.versions`
in conftest, because page modules do `from playwright.sync_api import
expect` by name at import time — patch after, and they would already
hold a reference to the unwrapped original.

### Reporting layout (`FW_REPORT_PER_RUN_DIR`)

`FW_REPORT_PER_RUN_DIR` (default `True`) groups **all** artefacts of one
run under a single `reports/run_<ts>_<env>/` folder (log + Allure results +
HTML + Playwright traces); set to `False`, each artefact stays flat as
`reports/<artefact>_<ts>` — the layout to pick when something downstream
addresses an artefact by name.  Under `pytest-xdist`, `pytest_configure_node`
hands every worker the **controller's** timestamp so controller and
workers land in the **same** run folder, and each worker writes its own
`…_<workerid>.log` so they don't contend on one file.

---

## 7. Locator Conventions

Locators are **native Playwright `Locator`s** declared as
underscore-prefixed `@property` getters on the page object.  There is
no separate locator class and no `By` / strategy enum — you call the
Playwright locator factory directly.

### Getter shape

```python
@property
def _checkout_button(self) -> Locator:
    return self.page.locator("#checkout-btn")

@property
def _title(self) -> Locator:
    return self.page.locator("[data-testid='cart-title']")
```

- **Name by purpose, underscore-private:** `_title`, `_submit_button`,
  `_cart_badge`, `_filter_search`, `_continue_shopping_button`.  The
  leading underscore signals "internal to this page object — not for
  the test layer"
  ([strict POM layer contract](INTENTIONAL_DECISIONS.shared.md#6-strict-pom-layer-contract--tests-assert-on-page-object-snapshots)).
- **Return a `Locator`** (lazy — Playwright re-resolves it on every
  action, so getters are cheap and never go stale).
- **Parameterised lookups** (per-row / per-SKU) are **methods**, not
  properties: `_card_for_sku(sku)`, `_row_for_sku(sku)`.
- **Row-relative control selectors** that the v2 override must swap are
  declared as **string getters** (`_row_remove_button_css`,
  `_card_view_link_css`) so the action method stays version-agnostic:

  ```python
  def remove_item(self, sku: str) -> "CartPage":
      remove_btn = self._row_for_sku(sku).locator(self._row_remove_button_css)
      remove_btn.scroll_into_view_if_needed()
      remove_btn.click()
      expect(self._title).to_be_visible()
      return self
  ```

### Naming: auto-tag + `named()`

Action and locate logs carry the element's **variable name** prefixed by
the class that owns it, not just a raw selector, so a report reads
`Click [CartPage.checkout button] #checkout-btn` instead of
`Click #checkout-btn`.  The prefix is the **runtime** class, as
[Adding a New Page Object](#1-adding-a-new-page-object) explains.  You
get this for free — with one exception you must handle by hand:

- **`@property` `Locator` getters are auto-tagged.**
  `BasePage.__init_subclass__` sweeps every subclass at import time and
  wraps each `property` getter so a returned `Locator` gets
  `_fw_name = "<label>"`, where the label is the attribute name stripped
  of underscores with `_` → spaces (`_add_to_cart_button` → `add to cart
  button`, `_title` → `title`).  Nothing to do — just name the getter
  well.  The name also rides through `.first` / `.last` / `.nth(...)` /
  `.filter(...)` / `.locator(...)` / `.get_by_*` / `.or_()` / `.and_()`
  derivations.
- **Dynamic (parameterised) locators need `named()`.** A per-row / per-SKU
  Locator built in a **method** (not a `@property`) is outside the sweep,
  so it logs the bare selector unless you wrap it:

  ```python
  from infrastructure.action_logging import named
  from utils.selector_escape import xpath_literal

  def _row_for_sku(self, sku: str) -> Locator:
      return named(
          self.page.locator(
              f"xpath={self._row_by_sku_xpath.format(sku=xpath_literal(sku))}"
          ),
          f"cart row {sku}",
          owner=self,
      )
  ```

  Pass `owner=self`: it stamps the owning class into the label, so the trail
  reads `Click [CartPage.cart row SKU-001]` rather than a bare element name.
  All 13 builder call sites in the repo pass it.

  `named(loc, label, owner)` sets `loc._fw_name = label` and returns the **same**
  Locator unchanged (transparent pass-through; it no-ops silently if
  Playwright ever slots `Locator`).  It is the documented escape hatch for
  exactly the builder-method case the `@property` auto-tag cannot reach —
  the repo uses it in 13 such spots (e.g. `_card_for_sku`,
  `_row_for_email`, `_status_button_for`).

### Locator strategy priority

Prefer the strategy highest in this list that fits the element:

| Priority | Strategy                          | When to use                                                       | Example                                              |
|:--------:|-----------------------------------|-------------------------------------------------------------------|------------------------------------------------------|
| 1        | `page.locator("[data-testid=…]")` | v2 markers — purpose-built for tests, survive markup churn.  **This is the house form** (see note) | `self.page.locator("[data-testid='cart-empty']")`    |
| 2        | `page.get_by_role(..., name=...)` | User-facing elements (button, link, heading) with accessible name | `self.page.get_by_role("button", name="Submit")`     |
| 3        | `page.get_by_label(...)`          | Form fields with a bound `<label>`                                | `self.page.get_by_label("Email address")`            |
| 4        | `page.locator("#id")`             | Stable IDs (v1 markup)                                            | `self.page.locator("#cart-empty")`                   |
| 5        | `page.get_by_test_id(...)`        | Same marker via the semantic getter — equivalent, but not the form used here | `self.page.get_by_test_id("cart-empty")`             |
| 6        | `page.locator("input[name=…]")`   | Semantic attributes (`name`, `type`, `aria-*`)                    | `self.page.locator("input[name='email']")`           |
| 7        | `page.locator("section … input")` | Scoping inside a container                                        | `self.page.locator("[data-section='profile'] input")`|
| 8        | `page.locator("xpath=…")`         | Text-based / table-cell-by-content / complex OR-AND lookups       | row-by-SKU XPath (see below)                          |

> **House form for `data-testid`.**  `get_by_test_id("x")` and
> `locator("[data-testid='x']")` resolve identically, but every page class that
> builds a `data-testid` selector — 23 of the 43 shipped classes: all 15 v2
> overrides plus the 8 base pages whose v1 markup already carries the marker;
> the rest key on `#id` — uses the **CSS attribute form**.  `get_by_test_id`
> appears zero times in `pages/`.  Two reasons it stays that way: the row-relative `_..._css` string
> templates a v2 override swaps in must be CSS anyway, so one form keeps a page
> object internally consistent; and `get_by_test_id` depends on
> `testIdAttribute` being configured, an extra coupling this project has no need
> of.  Match the surrounding code — a reviewer will ask why yours differs.

> ⚠️ **Playwright locators are STRICT — this is the rule that surprises people
> coming from Selenium.**  `find_element` quietly returns the first match; a
> Playwright `Locator` that resolves to **more than one** element raises the
> moment you act on it or read a single value from it:
>
> ```
> strict mode violation: locator(".card") resolved to 3 elements:
>     1) <div class="card">…</div> aka get_by_role("article").first
>     2) …
> ```
>
> It is not a timeout and no amount of waiting fixes it — the selector is
> ambiguous and Playwright refuses to guess which element you meant.  A getter
> is therefore expected to identify **exactly one** element, and the plural
> getters (`_row_any`, `_product_cards`) exist to be counted and iterated, never
> clicked directly.
>
> Four ways out, in order of preference: tighten the selector; scope it inside a
> container; `.filter(has_text=…)`; and only then `.first` / `.nth(i)` when the
> markup genuinely repeats and any match will do.  Measured across `pages/`:
> `.first` at 10 call sites, `.nth()` at none.
>
> The Step-1 example above uses `.first`, and there it is load-bearing for a
> second reason: `a.or_(b)` produces a union that matches BOTH branches, so
> `.first` is what collapses it to a single handle — see
> INTENTIONAL_DECISIONS.shared.md, *Either-branch readiness for list readers*.
> Deleting it is the most likely way to break a copy-pasted reader.

The v1 pages key on `#id`; the v2 overrides redefine the chrome getters
to `data-testid` (compare `pages/cart_page.py` with
`pages/versions/v2/cart_page.py`).  XPath is reserved for genuinely
text-driven lookups — e.g. finding the cart row that *contains* a SKU:

```python
from infrastructure.action_logging import named
from utils.selector_escape import xpath_literal

@property
def _row_by_sku_xpath(self) -> str:
    # NOTE the slot is NOT hand-quoted: xpath_literal() supplies the quotes.
    return (
        "//tr[contains(@class, 'cart-row')]"
        "[.//div[normalize-space(text())={sku}]]"
    )

def _row_for_sku(self, sku: str) -> Locator:
    return named(
        self.page.locator(
            f"xpath={self._row_by_sku_xpath.format(sku=xpath_literal(sku))}"
        ),
        f"cart row {sku}", owner=self)
```

**Escaping is mandatory, and the two helpers differ.**  Every runtime value
interpolated into a selector goes through `utils/selector_escape.py`
(INTENTIONAL_DECISIONS.shared.md, *`named()` + name propagation*; the repo does this at 13 builder sites and
pins it with 10 unit tests):

| Helper | For | Slot in the template |
|---|---|---|
| `xpath_literal(v)` | XPath | **De-quoted** — the helper returns `'v'`, `"v"`, or a `concat(...)` when the value holds both quote kinds |
| `css_string(v)` | CSS attribute selectors | **Keeps its quotes** — the helper only escapes `\`, `"` and `'` inside them |

Skip them and the builder does not merely fail to match: a value containing an
apostrophe (`O'Brien`, `75" TV`) produces a **selector parse error**, which
reads nothing like "element not found".

Prefer `get_by_role` / `get_by_label` / a `data-testid` marker for new
user-facing locators — they survive markup churn far better than CSS or
XPath.

---

## 8. Layer Contract

| Layer            | Location              | May call                                                          | Never does                                    |
|------------------|-----------------------|-------------------------------------------------------------------|-----------------------------------------------|
| **Test**         | `tests/e2e/test_*.py` | `assert` on page-object return values, fixtures, workflows, page objects via `PageFactory.create`, `@allure.*`.  **One exception:** a direct-URL authorization probe may use `page.goto(...)` + `page.content()` | Build locators — `expect(locator)`, `page.locator(...)`, `get_by_*` |
| **Workflow**     | `workflows/*.py`      | `PageFactory.create()` for any page, return page objects, `@allure.step`; **narrow exception** — `page.url` / `wait_for_url` where the orchestration itself must sequence on navigation (2 call sites, each commented in place) | `assert`, building locators (`page.locator(...)`, `get_by_*`), `expect(locator)` |
| **Page Object**  | `pages/*.py`          | Own `Locator` getters, native Locator actions, `expect(locator)`, `wait_for_url`, `PageFactory.create` for the next page, `@allure.step` on actions | `assert`, orchestrate >1 page |
| **Shared helpers** | `utils/*.py`, `infrastructure/*.py` | Pure, cross-cutting functions imported BY the layers above (`css_string` / `xpath_literal`, `named`, `reader_step`, `parse_money`, `is_token_in_text`, `Secret`) | Import `pages/` or `workflows/`; hold page state |
| **Component**    | `pages/components/*.py` | Same as page object (also inherits `BasePage`)                  | Same as page object                            |
| **Version override** | `pages/versions/vXX/*.py` | Redefine changed getters + add v2-only methods, register via `@version_page` | Duplicate unchanged base-class logic           |
| **BasePage**     | `core/base_page.py`   | Navigation + readiness + the curated native toolkit (dialogs / tabs / refresh / the two `wait_for_*` / `current_url` / downloads via `_download_via` + `keep_downloaded_*`) | `assert`, page-specific logic                  |

Key points:

- **Tests are the only layer that asserts**, and they assert on
  page-object **return values** (snapshots), never on locators.  The
  page objects are web-first internally, which is *why* tests do not
  use `expect(locator)` directly — that would leak a locator into the
  test layer (see
  [strict POM layer contract](INTENTIONAL_DECISIONS.shared.md#6-strict-pom-layer-contract--tests-assert-on-page-object-snapshots)).
- **Page objects own their locators** (as getters) and are the only
  layer that builds `self.page.locator(...)`.  Workflows and tests
  never do.

> ⚠️ **Untested carryover — part of the `BasePage` native toolkit.**
> `refresh()`, `wait_for_page_load()` / `wait_for_network_idle()`, the
> dialog helpers (`expect_dialog_accept` / `expect_dialog_dismiss`) and
> the window/tab helpers (`window_count` / `switch_to_window` /
> `close_current_window_and_switch`) are kept as a generic, documented
> toolkit, but ShopMock's single-context, single-tab SUT never exercises
> them — so there is **no e2e test covering them**.  Two of the three do
> carry a unit pinning: `tests/unit/test_navigation_timeout_tier_units.py::TestNavigationTimeoutTier::test_window_switch_reapplies_both`
> asserts that `switch_to_window` and `close_current_window_and_switch`
> re-apply BOTH page-level timeout defaults to the page they land on (the
> assertion default is session-global, bound once in conftest, and needs no
> re-apply).  The tab flow and its bounds-checking are pinned too, by
> `tests/unit/test_base_page_units.py::TestCloseCurrentWindowAndSwitch`
> (`test_closes_and_adopts_the_remaining_window` and
> `test_bad_index_raises_without_closing`).  What remains genuinely unproven is
> `refresh()` / `wait_for_page_load()` / `wait_for_network_idle()`, the dialog
> helpers, and `window_count`, which has no coverage of any kind.  If you build on one of those for your SUT, **add a test
> alongside your use** — don't assume the helper is proven just because it is
> documented here.

Verified by greps:

```powershell
# Must return 0 — page objects and workflows never assert.
# NOTE -Recurse: PowerShell's ** in -Path is NOT recursive (it behaves like a
# single *), so `pages/**/*.py` would silently skip pages/versions/v2/ entirely.
Get-ChildItem -Recurse -Filter *.py pages, workflows |
    Select-String -Pattern "^\s+assert "

# Must return 0 — only page objects/components build locators;
# workflows + tests never reach into page.locator(...) or expect(locator)
Get-ChildItem -Recurse -Filter *.py workflows, tests/e2e |
    Select-String -Pattern "^\s+(self\.)?page\.locator\(|^\s+expect\("
```

The greps are a fast manual smoke check, but the contract is also
enforced by **real pytest guard tests** at the top of `tests/` (they are
browser-free — no SUT needs to be running).  Run them alongside your
change:

```powershell
# All ten guards, plus the browser-free unit suite:
pytest -m framework
```

- **`tests/test_no_direct_page_construction.py`** — AST-walks `pages/`,
  `workflows/` and `tests/` and fails on any direct construction
  (`SomePage(page, …)` / `pkg.SomePage(page, …)`) of a factory-compatible
  page or component; everything must go through `PageFactory.create`.
  This is what makes the "always compose through the factory" rule in
  §3 non-negotiable.  A genuinely-needed exception is opted out
  line-by-line with an `allow-direct-construct` marker comment.
- **`tests/test_versioning.py`** — proves `@version_page` registration
  and `PageFactory.create` version selection (V1 → base class, V2 →
  registered override, and a `'v2-typo'` string raises `TypeError`
  instead of registering silently).
- **`tests/test_marker_taxonomy.py`** — asserts every `tests/e2e/`
  `test_*` carries **at least one run marker** (today `smoke` /
  `regression`; a newly registered run marker joins `_TAXONOMY`), that every
  e2e test declares exactly one `@allure.severity` on the function, and that
  every programmatically added marker is registered in `pytest.ini`
  (required under `--strict-markers`).
- **`tests/test_named_timeout_tiers.py`** — AST-walks `pages/`, `workflows/`,
  `core/`, `utils/` and `tests/e2e/`, and fails on a raw numeric literal (a
  negative one too) handed to `timeout=` / `…_timeout=` / `timeout_ms=`, to
  `_ms(...)`, or as the duration of `wait_for_timeout` / `set_default_timeout`
  (a hard sleep by another name), and on a literal in a `…timeout` /
  `…settle` parameter DEFAULT (`def read(self, timeout: float = 5.0)`), which
  pins every caller that omits the argument; every explicit timeout must name
  a tier (`self._ms(self._probe_timeout)`).  This is what keeps the
  seconds-at-the-boundary convention from eroding one call site at a time.
  Line-level opt-out: an `allow-raw-timeout` marker comment.
- **`tests/test_no_inline_selectors.py`** — AST-walks `pages/` and `workflows/`
  and fails on a public, non-property method — or an `__init__` — that writes
  a selector itself (`.locator("…")` / `get_by_*("…")` with a literal, an
  f-string, or one built with `+`, `%` or `.format()`, positional or
  `selector=`).  Selectors
  live in named `@property` getters, and a value-dependent one in a private
  builder (`_row_for(name)`).  No baseline: the starter met it at zero.
  Line-level opt-out: an `allow-inline-selector` marker with the reason beside
  it.
- **`tests/test_assertion_strength.py`** — AST-walks `tests/e2e/` and fails a
  test that cannot fail: no assertion at all, nothing asserted but a
  widget's presence (`assert x.count() > 0` and its spellings — next to real
  assertions it is a legal precondition), or a reading compared with itself
  (the same expression twice, or a value copied on the line before).  Two
  different readings of one page object are a cross-surface check and stay
  legal.  It is why a new e2e test must prove an *effect* rather than the
  presence of a control.
- **`tests/test_wiring_contract.py`** — one check per defect that shipped
  green elsewhere, all sharing a shape where a mechanism keeps reporting
  success while no longer doing its job: a directory under `pages/` /
  `workflows/` without `__init__.py` (the pkgutil sweeps skip it), a guard scan
  root that no longer exists (its `rglob` checks nothing), a read of a
  `Settings` attribute that does not exist — chained (`get_settings().x`),
  through a local (`cfg = get_settings()`), or off a `settings: Settings`
  fixture parameter — and an environment entry without `APP_URL` /
  `APP_VERSION`.  Nothing speculative goes in here.
- **`tests/test_readiness_contract.py`** — imports every page class and
  fails if one with a `PATH` (v2 overrides included) falls through to the
  raising `BasePage.wait_until_loaded`, or if any page waits on a different
  element than its `is_page_loaded()` reads; then AST-walks `pages/` and
  fails on a bare `return x` anywhere in a method that waited for `x.PATH`
  (the three post-submit methods may do it only in their timeout handler)
  and on `expect(other_page._anchor)` — where `return x.wait_until_loaded()`
  belongs.  Its detectors carry self-tests.
- **`tests/test_test_case_corpus.py`** — reads `test-cases/` and fails on a
  case header off the format of `test-cases/README.md`, a **Story:** line
  naming a criterion its story lacks, and a case and a test that do not name
  each other: the **Automated by:** node id must exist and carry
  `@allure.testcase("SM-TC-NNN")` back (both or neither, one test per case),
  with **Suite**, **Mutates** and **Version** matching the test's markers.
  The index table in `test-cases/README.md` is checked too.
- **`tests/test_layer_contract.py`** — AST-walks `pages/`, `workflows/` and
  `core/` and fails on any `assert`, then `workflows/` + `tests/e2e/` and fails on any
  `.locator(...)` / `get_by_*(...)` / `expect(...)`.  A third rule enforces an
  import allowlist over `pages/` — `_PAGES_IMPORT_ALLOWLIST` in that file is the
  authoritative list: a page may
  reach `core/`, the named leaf helpers and the `test_data/` parameter types,
  and nothing else — so it can never import a workflow, not even lazily inside a
  method.  (The Shared-helpers row above names `Secret` too; no page object
  imports it, and none should — it wraps CONFIGURED credentials, which reach a
  page as ordinary parameters.  Add it to the allowlist if that ever changes.)  This guard is what makes the layer rules invariants rather
  than conventions.  Line-level opt-out: an `allow-layer-breach` marker comment.

---

## 9. Pre-Commit Checklist

Before opening a PR:

- [ ] `pytest tests/e2e/<your_new_test>.py --env=shopmock_v2` passes
- [ ] `pytest tests/ --env=shopmock_v2 -m smoke` still passes
- [ ] `pytest -m framework` passes — every browser-free framework test: the
  unit suite under `tests/unit/` **and** the architecture guards under
  `tests/` (no SUT, no credentials, well under a minute).  **This line is not covered by any
  other**: the framework tests are OPT-IN, so neither `-m smoke` nor a plain
  `pytest` selects them.  They join a run only when the command line asks —
  `-m framework`, or a path inside `tests/unit/` or a `tests/test_*.py` guard.
  `-k` does **not** count: it filters what was selected rather than widening it,
  so `pytest -k my_new_unit_test` finds nothing until you add `-m framework`.
  A run that leaves them out says so in the collection log
- [ ] A new test under `tests/unit/` asserts against DEFAULTS, not against your
  shell: framework tests run with every `FW_*` variable stripped, so a bare
  `Settings()` really is the default.  Need one set? `monkeypatch.setenv`
- [ ] No `assert` in `pages/` or `workflows/`
- [ ] No `time.sleep()` anywhere in `pages/`, `workflows/`, `tests/`
  (use web-first `expect(...)` / `wait_for_url(...)` instead)
- [ ] No `from selenium` import in any file
- [ ] Every new locator is a native `Locator` getter
  (`self.page.locator(...)` / `self.page.get_by_*`)
- [ ] Every new page has `is_page_loaded()` anchored on a page-unique
  element (usually `self._title.is_visible()`)
- [ ] Every new directly addressable page has `PATH = "/..."` and a
  `wait_until_loaded()` on the same anchor
- [ ] Every navigator that lands on a new page syncs web-first before
  returning — `self.page.wait_for_url(f"**{next_page.PATH}")` then
  `return next_page.wait_until_loaded()` for a page with a `PATH`, and
  `return next_page.wait_until_loaded()` alone for a PATH-less one (which
  therefore implements `wait_until_loaded()` too)
- [ ] Tests assert on page-object methods, **not** on locators (no
  `expect(locator)` / `page.locator(...)` in `tests/`)
- [ ] A test that mutates a **shared seeded entity** carries
  `@pytest.mark.destructive`, and registers an idempotent cleanup with
  `request.addfinalizer` **unless a clean-start fixture already re-establishes
  that baseline** for the next test — the decision test is "which fixture would
  undo this if my test died right here?".  That includes tests built on a clean-start
  fixture such as `customer_with_empty_cart`: the fixture gives you a known
  *starting* state, but the cart still belongs to the shared seeded
  customer, so the marker stays mandatory — all **14** tests using that fixture
  are `destructive` (5 via a marker on the method, 9 via a class-level one), and
  most of them lean on the fixture rather than on a cleanup of their own.
  Only a test whose mutation is scoped to an entity **it created**
  (`unique_email` / `unique_sku` / a throw-away account) is
  `@pytest.mark.parallel_safe` and needs no restoring cleanup — see
  INTENTIONAL_DECISIONS.shared.md, *Cleanup in a finalizer + pre-test reset for
  destructive tests*
- [ ] Every dialog-triggering action registers the handler **before**
  the action — `expect_dialog_accept(action)` /
  `expect_dialog_dismiss(action)`, or pre-override `window.confirm` via
  `self.page.evaluate(...)` for `onsubmit`-confirm forms
- [ ] If you introduced a non-obvious architectural decision, add a
  section to `INTENTIONAL_DECISIONS.shared.md`

`scripts/pre-commit-checklist.sh` runs the static half of this list — compileall,
pyflakes against the three known side-effect imports, `pytest --collect-only`
and `pytest -m framework` — and refuses the commit on a failure. Install it once
per clone with `cp scripts/pre-commit-checklist.sh .git/hooks/pre-commit`
(Windows: Git Bash runs it as-is). It needs `pyflakes` from `requirements.txt`.
Working with an AI agent, `.cursor/hooks/check_python_edit.py` reports the same
classes of mistake after every edit; `.cursor/README.md` describes it.

---

## 10. Common Pitfalls

Top five to remember:

1. **Reading the DOM straight after navigation.**
   `PageFactory.create(NextPage, page)` is a Python object
   instantiation, not a Playwright action — Playwright auto-waits on
   the *next* locator action but cannot auto-wait on a navigation that
   has not been driven yet.  After a click that changes page, sync
   web-first: `self.page.wait_for_url(f"**{next_page.PATH}")` then
   `return next_page.wait_until_loaded()` (PATH page), or the
   `wait_until_loaded()` alone (PATH-less).  See
   [Web-first navigation via `wait_for_url`](INTENTIONAL_DECISIONS.shared.md#4-web-first-navigation-via-wait_for_url--the-path-less-wait_until_loaded-fallback).

2. **Dialog handler registered *after* the action.** Playwright fires
   the `dialog` event *during* the click; a raw `page.on("dialog", ...)`
   and the `expect_dialog_accept(action)` helper **must** be set up
   *before* the action that triggers it.  For Bootstrap `<form onsubmit="return
   confirm(...)">` forms, prefer the in-page override (`self.page`
   exposes `evaluate` directly — there is no `BasePage.evaluate`
   wrapper):

   ```python
   self.page.evaluate("() => { window.confirm = () => true; }")
   self._delete_button.click()
   expect(self._title).to_be_visible()
   ```

   The `expect(...)` on the last line is a cheap "the page still renders"
   anchor, **not** the synchronisation: `_title` renders identically before and
   after, so it is satisfiable against the pre-navigation document.  What
   actually synchronises this is `click()` waiting for the navigation it
   initiated — see the comment in
   `pages/admin_products_page.py::click_delete_for`.  If your SUT deletes in
   place with no navigation, replace it with a real settle on a post-delete
   signal.

   See
   [Dialog handling pattern](INTENTIONAL_DECISIONS.shared.md#12-dialog-handling-pattern--pre-action-handler-vs-in-page-windowconfirm-override).

3. **Asserting on a locator from a test.** Use the page object's
   query methods (`cart.get_item_count()`,
   `cart.has_row_for_sku(sku)`); keep `expect(locator)` inside the page
   object.  See
   [strict POM layer contract](INTENTIONAL_DECISIONS.shared.md#6-strict-pom-layer-contract--tests-assert-on-page-object-snapshots).

4. **`@allure.step("Sign in as {env.user_email}")` resolution bug.**
   Allure 2.15+ resolves attribute access in step titles at the call
   site and can mis-bind on positional args.  Use plain strings and
   attach context inside the body:

   ```python
   @allure.step("Sign in as customer")
   def login_as_customer(self, env: Environment) -> CatalogPage:
       allure.attach(env.user_email, name="email", attachment_type=allure.attachment_type.TEXT)
       ...
   ```

5. **`PageFactory.create(SomePage, page)` without ever importing
   `pages.versions`.** The autodiscovery only fires on
   `import pages.versions`, which `tests/conftest.py` does eagerly.
   In a one-off script outside pytest, add the import yourself or
   v2 overrides will silently fall back to v1 classes.

---

## 11. Adopting the framework for your SUT

This repo is a **template** plus a worked ShopMock example.  Adopting
it for a different SUT is a delete-and-replace operation, not a
patch-and-extend.  Keep the framework backbone; replace the
SUT-scoped layers.

1. **Drop the mock app + point at the real SUT.**
   ```powershell
   Remove-Item -Recurse -Force mock_app/
   # ...and take mock_app out of SOURCES in scripts/pre-commit-checklist.sh,
   # or its compileall/pyflakes steps refuse every commit over the missing path.
   # ONLY if absent, so a config you already edited is never clobbered —
   # same guarded form README and RUNNING.md use.
   if (-not (Test-Path config\environments.json)) {
       Copy-Item config\environments.example.json config\environments.json
   }
   # Edit config/environments.json: set APP_URL to your SUT's URL,
   # APP_VERSION to the VALUE of the AppVersion member your @version_page
   #   decorators key on -- copied exactly, e.g. "2.0" and not "v2" or "2",
   #   since the deselection hook compares the two as plain strings,
   # and USER_EMAIL / ADMIN_EMAIL to seeded accounts.
   ```

   > **If your SUT does not have a login form, stop here and read
   > [README — Authenticating against SSO / certificate
   > SUTs](README.md#authenticating-against-sso--certificate-suts) first.**  This
   > is the single most common surprise when porting a Selenium/RobotFramework
   > suite: that rig drove the machine's own browser and therefore inherited the
   > OS certificate store, so a single-sign-on on a client certificate logged in
   > silently.  Playwright launches a **throw-away profile** by design, so the
   > same SUT either shows a login form the tests must now fill, or a native
   > certificate dialog automation cannot click.
   >
   > The framework ships three switches for it, all off by default:
   > `FW_USE_BROWSER_PROFILE` (persistent profile — sign in once, like
   > Selenium), `FW_USE_CLIENT_CERT` (hand Playwright the certificate — for CI),
   > `FW_USE_STORAGE_STATE` (replay a captured session).  A password-less SUT
   > also wants `FW_REQUIRE_AUTHENTICATION_DATA=false`, otherwise the credential
   > gate skips the whole suite.
   >
   > Two consequences for the layers you are about to write: the workflow layer
   > has **no login step** to write (authentication happens before the first
   > navigation), and a persistent profile carries session state **between
   > runs** — the opposite of what clean-start fixtures assume, so pick one
   > model per suite rather than mixing them.

2. **Replace SUT-scoped layers (size lean to the current SUT).**
   - `pages/` (+ `pages/versions/v2/` if you target multiple SUT
     versions) — delete ShopMock pages; add yours following Section 1,
     with native `Locator` getters.  The `pages/versions/` **package**
     itself stays even for a single-version SUT — see the box under step 3.
   - `pages/components/` — delete `customer_navbar.py` /
     `admin_navbar.py` / `flash_messages.py` only if your SUT lacks
     equivalents; otherwise replace their getters.
   - `workflows/` — delete ShopMock orchestrations
     (`admin_workflow.py`, `catalog_workflow.py`,
     `checkout_workflow.py`); keep `auth_workflow.py` as a reusable
     scaffold and adapt it.
   - `test_data/` — replace `users.py`, `products.py`,
     `categories.py`, `coupons.py`, `checkout_data.py`, `checkout_types.py` with your
     seeded entities + your own `unique_*()` factories.
   - `tests/constants/` — replace `messages.py`, `order_status.py`,
     `user_roles.py` with your SUT's text constants.
   - `tests/e2e/` — delete ShopMock tests; write yours.
   - `tests/conftest.py` — **the composite fixtures ARE ShopMock-shaped.**
     `logged_in_catalog`, `customer_with_empty_cart`,
     `customer_with_one_item_in_cart`, `customer_with_empty_wishlist` and
     `admin_at_dashboard` are built out of ShopMock workflows and page objects —
     some through function-scoped imports (`from workflows.auth_workflow import
     AuthWorkflow`), some through navbar methods on ShopMock page objects
     (`catalog.navbar.click_cart()`). Because none of it is imported at module
     level, collection still succeeds after you delete
     `workflows/catalog_workflow.py` in step 2 — the breakage surfaces later, in
     fixture setup on your first test, as a `ModuleNotFoundError` or an
     `AttributeError` on a navbar that no longer has that button. Delete or
     rewrite the five alongside your own flows. One more line is SUT-scoped:
     `pytest_addoption` registers `--env` with `default="shopmock_v1"` and a help
     string naming both ShopMock environments — re-point both at your own
     environment key, or a bare `pytest` fails with a `UsageError` for a name you
     never chose. Everything else in the file (the remaining hooks,
     `env`/`settings`, the guards' plumbing) is SUT-agnostic.
   - `tests/` architecture guards — **three to re-point, one to retire or
     refill.**
     - `tests/test_layer_contract.py`'s rule-3 allowlist names
       `test_data.checkout_types` (the module holding the frozen parameter types
       page objects accept). If you replace that module, put your own module's
       name in `_PAGES_IMPORT_ALLOWLIST` — otherwise your page objects importing
       their own parameter types are reported as layer breaches.
     - `tests/test_readiness_contract.py` names ShopMock in two places:
       `_RETURNS_DESTINATION_ON_TIMEOUT` lists the three post-submit methods
       (`LoginPage.sign_in`, `AdminLoginPage.sign_in`, `RegisterPage.submit`) and
       fails while one of them no longer exists, and
       `test_the_sweep_found_the_navigable_pages` expects `CatalogPage`,
       `LoginPage` and `CartPage`. Put your own methods and pages in both.
     - `tests/test_test_case_corpus.py` checks the ShopMock cases in
       `test-cases/` (and `SM-TC-001.md` by name in its link test). Write your
       own cases there in the same format, or delete the folder together with
       the guard — and with `.cursor/skills/test-cases-from-story/`, which is
       calibrated on that corpus. `.cursor/skills/bug-report/` is
       ShopMock-specific too.

     The rest name no concrete ShopMock class in executable code (docstrings use
     `CatalogPage` / `CartPage` as examples, which costs nothing):
     `test_versioning.py` builds its own synthetic page pair,
     `test_no_direct_page_construction.py` imports the `pages` package only, and
     the others parse the tree with `ast`.  Expect a handful of SKIPS rather than
     failures once they are re-pointed — guards standing down when the thing
     they police is absent, the autodiscovery check (no `pages/versions/` layer)
     among them.  A skip there is the design; a red is not.

     > **One requirement, though: keep at least one page object.** The
     > browser-free suite needs `pages/` to contain at least one importable
     > `BasePage` subclass — see the box below. Write your first page object
     > before you run `pytest -m framework`, not after.

> **The browser-free suite needs one page object to exist.**
> `tests/test_no_direct_page_construction.py` walks `pages/` and `workflows/` to
> build the list of classes whose construction it then polices. With `pages/`
> emptied it collects nothing, and rather than pass silently — a guard that
> polices an empty list polices nothing — it fails, saying so.
>
> That is deliberate, and it is a requirement rather than a bug because the state
> is transient: writing a page object is the first thing you do (Section 1), so
> the window in which `pages/` is empty is the window before you have started.
> If you hit it, the fix is to write your first page object, not to change the
> guard. Two others refuse an empty `pages/` for the same reason: rule 3 of
> `tests/test_layer_contract.py` needs at least one `.py` file (keeping
> `pages/__init__.py` is enough), and `tests/test_readiness_contract.py`'s
> sweep check fails until your PATH pages exist and are named in it (step 2).

3. **Keep the framework backbone (never delete).**
   - `core/` (`base_page.py`, `page_factory.py`, `types.py`) — keep
     the **thin** `BasePage` and its curated native toolkit (dialogs,
     tabs, `refresh`, the two `wait_for_*`, `current_url`,
     `page_load_timeout_ms`, the download helpers `_download_via` /
     `keep_downloaded_text` / `keep_downloaded_bytes`), the
     PageFactory + `@version_page` decorator + registry, and the
     `AppVersion` / `Browser` enums.  This base is deliberately lean:
     it does **not** carry a generic `evaluate` / `frame` / cookie /
     web-storage / `title` toolkit — those were removed as speculative
     infrastructure with no call site (see
     [Thin `BasePage`](INTENTIONAL_DECISIONS.shared.md#2-thin-basepage--only-the-cross-cutting-native-toolkit-nothing-speculative)).
     If your SUT genuinely needs one of those, reach through `self.page`
     / `self.page.context` directly (`self.page.context.add_cookies(...)`,
     `self.page.frame_locator(...)`, `self.page.title()`) at the page
     object that needs it — or add a focused, called helper back **then**,
     not pre-emptively.
   - `pages/versions/__init__.py` — keep the **package**, even for a SUT
     with a single version.  Only its `vXX/` subpackages are SUT-scoped;
     the `__init__.py` is the autodiscovery walk itself.

     > **Deleting it breaks collection, not just versioning.**
     > `tests/conftest.py` runs a bare `import pages.versions` eagerly at
     > import time — that import is what fires the `pkgutil.walk_packages`
     > autodiscovery and the registration sanity sweep — and it is **not**
     > wrapped in a `try` / `except ImportError`.  Remove the package and the
     > whole suite stops **collecting**: one `ImportError` out of conftest,
     > which no individual test can be pointed at.  A single-version adopter
     > keeps `pages/versions/` with its `__init__.py` and simply leaves it
     > empty — the walk then finds no modules, the sweep has nothing to
     > flag, and collection proceeds exactly as before.
   - `infrastructure/browser_manager.py` — keep Chromium dialog args +
     Firefox prefs as-is; extend if your SUT triggers a new dialog
     category not already suppressed.
   - `infrastructure/action_logging.py` — **keep as-is.**
     Supplies `named()`, which every parameterised locator builder wraps
     for a readable action trail, plus the `FW_LOG_*` machinery.  Deleting
     it is an `ImportError` at collection time across `pages/`.
   - `config/settings.py` (Pydantic, `extra="forbid"`) — keep schema;
     add fields only when you need a new `FW_*` knob.
   - `utils/` — keep `screenshot.py` (Allure attach + console capture)
     and `text_match.py`.  `money.py` stays if you parse currency;
     replace with your own pure helper if not.
     **Two more are load-bearing, not SUT-scoped — do not delete either:**
     - `selector_escape.py` (13 importers) — `css_string()` /
       `xpath_literal()`, mandatory on every runtime value interpolated
       into a selector.
     - `secret.py` (**2** importers, both structural) — `Secret`, imported by
       `config/env_model.py` (masks the account passwords) and by
       `config/settings.py` (wraps the client-certificate passphrase).
       Removing it breaks configuration loading, i.e. every test — and
       dropping it "because only `env_model` needs it" would silently
       un-mask the certificate passphrase in logs and Allure parameters.

     (There used to be a `wait.py` here — a bounded poll over a Python-level
     predicate, carrying the repo's only `time.sleep`.  It had 0 importers and
     0 mentions in any document, so it was removed under the
     same YAGNI rule as the speculative `BasePage` toolkit.  If your SUT ever
     needs a condition that spans multiple reads and no `expect(...)` can
     express it, write the helper then — not before.)

4. **Extend the destructive-marker heuristic for your SUT vocabulary.**
   ```python
   # tests/conftest.py — _DESTRUCTIVE_VERBS
   _DESTRUCTIVE_VERBS = (
       "create", "edit", "update", "delete", "register", "toggle",
       ...
       # Add SUT-specific mutation verb STEMS — the -s / -ed / -ing forms
       # are generated by _inflections.  Examples:
       #   medical: "prescribe", "dispense", "discharge"
       #   finance: "debit", "credit", "settle", "reconcile"
       #   CMS:     "publish", "archive", "rename"
   )
   ```
   Without extending the list, tests like `test_can_prescribe_X` won't
   trigger the missing-marker warning and may race under `pytest -n auto`.
   `tests/unit/test_destructive_heuristic_units.py` scans `tests/e2e` and fails
   when a new stem flags a test that declares neither marker — so an over-broad
   stem shows up as a red framework run, not as a warning everyone ignores.

5. **Smoke-check.**
   - Run `pytest -m smoke --env=<your_env>`.  (`--browser chromium` picks the
     Chromium ENGINE, which since the channel default became `chrome` launches
     real Chrome — set `$env:FW_BROWSER_CHANNEL='chromium'` if you want
     Playwright's bundled build instead.)
   - Open the latest Allure run (`reports/run_<ts>_<env>/allure/`) and confirm
     screenshots + console logs land on failure.
   - Confirm the autodiscovery sanity sweep is quiet at session start
     (no "… subclasses BasePage but is NOT in the PageFactory registry"
     warnings).

The cumulative bar after these steps: a green smoke pass against your
SUT in week 1, with the native locator-getter pattern (Sections 1 / 7),
web-first post-navigation sync (Section 4), the strict layer contract
(Section 8), cleanup finalizers for destructive tests (Section 5), dialog
handling (Section 10), and parallel-marker partitioning all inherited
without re-implementation.
