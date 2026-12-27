"""Version machinery — proves PageFactory + @version_page are wired.

Browser-free by construction: no ``page`` fixture is requested, so no SUT or
browser is launched.  Each test uses a ``MagicMock`` as the Playwright page (page
objects only *store* it at construction time) and drives the version-resolution
seam directly, so the whole module runs in milliseconds.

This is the regression net for the property the framework guarantees — *"add an
override to V2 and it just starts working"*: register a ``@version_page``
override, set ``app_version = V2``, and ``PageFactory.create`` returns the V2
subclass with **no** call-site change.

**Why the pair is SYNTHETIC.**  This module used to import ``CatalogPage`` and
``V2CatalogPage`` by name — the only place in the whole browser-free suite that
knew a concrete ShopMock class.  That coupling was measured to be fatal for an
adopter: replacing ShopMock with a different application (two page objects, a
workflow, an e2e test — a perfectly ordinary starting point) made this module
raise ``ModuleNotFoundError`` at COLLECTION, so ``pytest -m framework`` exited 2
and ran *nothing at all* — not one of the other 384 tests.  And Section 9 of
CONTRIBUTING makes that command a mandatory pre-commit check.

Defining the pair here removes the coupling without losing coverage, because the
machinery is what these tests are about: a base, an override, the real decorator,
the real registry, the real factory.  Nothing about it needs a page that exists
in some particular application.

The other half — *did autodiscovery actually walk and register the overrides this
repo ships?* — is checked at the bottom, from evidence rather than from names, so
it holds for any application and stays quiet for one that has no version layer.
"""
from __future__ import annotations

import ast
import pathlib
from unittest.mock import MagicMock

import pytest

# Eager import → autodiscovery walks pages/versions/** and runs every @version_page,
# populating the registry (exactly what tests/conftest.py does for the real run).
import pages.versions
from config.settings import Settings, get_settings, override_settings
from core.base_page import BasePage
from core.page_factory import _REGISTRY, PageFactory, version_page
from core.types import AppVersion

# The first and the last version this application lists; the same one if it has one.
V1, V2 = (list(AppVersion)[i] for i in (0, -1))
_two_versions = pytest.mark.skipif(V1 is V2, reason="this application has one version")

_VERSIONS_DIR = pathlib.Path(__file__).resolve().parents[1] / "pages" / "versions"


@pytest.fixture
def registry_sandbox():
    """Snapshot and restore ``_REGISTRY`` around a test.

    The synthetic registrations below go through the REAL decorator, so they land
    in the real module-level registry.  Restoring by ``clear() + update(snapshot)``
    rather than deleting known keys also undoes a test that *overwrites* an
    existing entry, which deleting would not.

    An earlier version of this docstring argued the restore was mere hygiene —
    that a leaked entry is keyed by a class object which died with the test, so
    nothing could ever resolve it.  The first half is true and the conclusion was
    wrong: ``test_autodiscovery_actually_walked`` used to assert only that the
    registry was NON-EMPTY, so a leaked entry could satisfy the very guard that
    exists to catch autodiscovery never running.  That guard is now specific
    about WHERE a registration came from, and this fixture is pinned below, so
    the two no longer depend on each other's good behaviour.
    """
    snapshot = dict(_REGISTRY)
    try:
        yield
    finally:
        _REGISTRY.clear()
        _REGISTRY.update(snapshot)


def test_the_sandbox_fixture_really_restores_the_registry():
    """Drive the FIXTURE ITSELF through one setup/teardown cycle.

    ``__wrapped__`` reaches the undecorated generator — the same idiom
    ``tests/unit/test_settings_knobs_units.py`` uses on the ``settings``
    fixture — so this pins the fixture the tests actually get rather than a copy
    of its body.  Both directions matter: a NEW key must vanish, and a key that
    existed BEFORE must come back with its original value, which is the half
    that a delete-known-keys implementation would get wrong.
    """

    class Probe(BasePage):
        __skip_is_page_loaded_check__ = True

    class Other(Probe):
        __skip_is_page_loaded_check__ = True

    key, newkey = (Probe, V2), (Other, V2)
    _REGISTRY[key] = Probe  # a PRE-EXISTING entry the sandbox must preserve
    try:
        gen = registry_sandbox.__wrapped__()
        next(gen)  # fixture setup
        _REGISTRY[key] = Other  # overwrite it
        _REGISTRY[newkey] = Other  # and add a new key
        with pytest.raises(StopIteration):
            next(gen)  # fixture teardown
        assert _REGISTRY[key] is Probe, "an overwritten entry was not restored"
        assert newkey not in _REGISTRY, "a new entry survived the sandbox"
    finally:
        _REGISTRY.pop(key, None)
        _REGISTRY.pop(newkey, None)


@pytest.fixture
def synthetic_pair(registry_sandbox):
    """A fresh (base, override) pair registered through the real decorator.

    Fresh CLASSES per test, deliberately: re-registering the same base emits
    ``PageFactory``'s "Overwriting registration" warning — noise here, and a
    failure under ``-W error``.  ``__skip_is_page_loaded_check__`` and
    ``__skip_wait_until_loaded_check__`` are the documented opt-outs; without
    them the ``__init_subclass__`` readiness sweep would warn about a navigable
    page with no readiness anchor and no readiness wait, which is true but
    irrelevant for a stub that never loads.
    """

    class SynthBase(BasePage):
        __skip_is_page_loaded_check__ = True
        __skip_wait_until_loaded_check__ = True
        PATH = "/synthetic"

        @property
        def _title(self):
            return self.page.locator("#synthetic-v1")

    @version_page(SynthBase, V2)
    class SynthV2(SynthBase):
        @property
        def _title(self):
            return self.page.locator("[data-testid='synthetic-v2']")

    return SynthBase, SynthV2


@pytest.fixture
def as_v2():
    """Force ``Settings.app_version = V2`` for the test, then restore the prior
    Settings exactly (not just reset-to-default) so a full-suite run is never
    contaminated by this module."""
    prior = get_settings()
    override_settings(Settings(app_version=V2))
    try:
        yield
    finally:
        override_settings(prior)


def test_version_page_registers_the_override(synthetic_pair):
    """The 'register' half: the decorator puts (base, version) → override in the
    registry."""
    base, override = synthetic_pair
    assert _REGISTRY.get((base, V2)) is override


def test_version_page_rejects_a_non_enum_version(registry_sandbox):
    """Pins the version-key contract: ``@version_page`` validates the *version*
    at decoration time. AppVersion is a StrEnum, so a plain-string typo would
    register an override that resolution never finds — a silent dead override
    instead of the loud failure this seam promises. Must raise."""

    class Base(BasePage):
        __skip_is_page_loaded_check__ = True

    with pytest.raises(TypeError, match="AppVersion"):
        @version_page(Base, "v2-typo")  # type: ignore[arg-type]
        class BogusOverride(Base):
            pass

    assert all(key[1] != "v2-typo" for key in _REGISTRY), \
        "a rejected registration must not reach the registry"


@_two_versions
def test_factory_falls_back_to_base_on_v1(synthetic_pair):
    """No V2 in play → the base class is used unchanged."""
    base, _ = synthetic_pair
    got = PageFactory.create(base, MagicMock(), version=V1)
    assert type(got) is base


def test_factory_resolves_v2_by_explicit_version(synthetic_pair):
    """Explicit ``version=V2`` → the registered override is returned."""
    base, override = synthetic_pair
    got = PageFactory.create(base, MagicMock(), version=V2)
    assert isinstance(got, override)


@_two_versions
def test_the_override_actually_changes_behaviour(synthetic_pair):
    """Type resolution alone would be a hollow guarantee.

    The promise is that a v2 override *addresses different markup* — so resolve
    both versions and prove the same getter reaches a different selector.
    """
    base, _ = synthetic_pair
    v1 = PageFactory.create(base, MagicMock(), version=V1)
    v2 = PageFactory.create(base, MagicMock(), version=V2)

    _ = v1._title
    _ = v2._title
    assert v1._page.locator.call_args != v2._page.locator.call_args, (
        "the override resolved but reads the same selector as its base — "
        "version resolution would be doing nothing visible"
    )
    v2._page.locator.assert_called_once_with("[data-testid='synthetic-v2']")


def test_factory_resolves_v2_from_settings(synthetic_pair, as_v2):
    """No explicit version → the factory reads ``Settings.app_version`` (V2 here)."""
    base, override = synthetic_pair
    got = PageFactory.create(base, MagicMock())
    assert isinstance(got, override)


def test_autodiscovery_actually_walked():
    """The wiring half, checked from EVIDENCE rather than from class names.

    The sanity sweep in ``pages/versions/__init__.py`` catches a versioned class
    that exists but was never registered.  It cannot catch the walk failing to
    run at all: with no modules imported there is nothing to sweep, so it stays
    silent while every version-aware lookup quietly falls back to the base class
    — v2 tests would then run against v1 page objects and mostly still pass.

    So: if a version package ships modules, the registry must not be empty.  No
    class name appears here, and an application with no version layer skips.
    """
    modules = [
        m
        for pkg in _VERSIONS_DIR.glob("*")
        if pkg.is_dir() and pkg.name != "__pycache__"
        for m in pkg.glob("*.py")
        if m.name != "__init__.py"
    ]
    if not modules:
        pytest.skip(
            "no versioned page modules under pages/versions/*/ — this application "
            "targets a single SUT version, so there is no autodiscovery to verify"
        )
    # Not ``assert _REGISTRY``: truthiness is satisfied by ANY entry, including
    # one this module's own synthetic pair leaked, so the guard could report a
    # healthy walk on the strength of the test suite's own litter.  Ask instead
    # whether anything registered FROM the versions package — still name-free
    # (it names the package, never a page class), strictly stronger, and equally
    # quiet for an application that ships no version layer.
    versioned = f"{pages.versions.__name__}."
    assert any(cls.__module__.startswith(versioned) for cls in _REGISTRY.values()), (
        f"{len(modules)} module(s) live under pages/versions/*/ but NOTHING "
        "registered from there — the autodiscovery walk in "
        "pages/versions/__init__.py did not run, so every version-aware lookup "
        "silently falls back to the base class and v2 tests exercise v1 page "
        "objects."
    )


def _version_classes():
    return [
        cls
        for module in pages.versions._discovered_modules
        for cls in vars(module).values()
        if isinstance(cls, type) and issubclass(cls, BasePage) and cls.__module__ == module.__name__
    ]


def test_every_versioned_page_is_registered():
    """The sweep in ``pages/versions/__init__.py`` only warns, and a warning does
    not stop the run: the v2 tests then fail later, on v1 selectors."""
    registered = set(_REGISTRY.values())
    forgotten = [
        cls.__qualname__ for cls in _version_classes()
        if cls not in registered and not cls.__dict__.get("__skip_version_check__", False)
    ]
    assert not forgotten, f"no @version_page(Base, AppVersion.X) on: {forgotten}"


def _orphans(cls, read: set[str]) -> list[str]:
    """Private names *cls* adds that no base class has and nothing reads."""
    return [
        name for name in vars(cls)
        if name.startswith("_") and not name.startswith("__") and name not in read
        and not any(name in vars(base) for base in cls.__mro__[1:])
    ]


def test_no_versioned_getter_is_a_misspelled_override():
    """``_chekout_button`` replaces nothing: the page keeps the v1 selector."""
    read = {
        node.attr
        for path in _VERSIONS_DIR.parent.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Attribute)
    }
    orphans = [f"{cls.__qualname__}.{name}" for cls in _version_classes() for name in _orphans(cls, read)]
    assert not orphans, f"overrides nothing and nothing reads it - misspelled?: {orphans}"


def test_the_orphan_detector_sees_a_misspelled_getter(synthetic_pair):
    base, _ = synthetic_pair
    misspelled = type("V2", (base,), {"_titel": property(lambda self: None), "_title": property(lambda self: None)})
    assert _orphans(misspelled, read={"_title"}) == ["_titel"]
