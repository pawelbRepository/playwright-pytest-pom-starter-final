"""Version-specific page overrides — autodiscovery + registration sanity check.

Walks every submodule on import so ``@version_page`` decorators register
their classes into the PageFactory registry before any test runs.

After all imports, runs a sanity sweep: every BasePage subclass defined
in a versioned module SHOULD be in the registry — otherwise the
``@version_page`` decorator was likely forgotten and the class becomes
dead weight (PageFactory.create silently falls back to the base class
on version-aware lookups).

Each violation emits a ``UserWarning`` (lands in pytest's warnings summary;
fatal under ``-W error``) — NOT ``logger.warning``: this sweep runs during the
eager ``import pages.versions`` before any log handler is attached, so a log
record would be swallowed (the same reason ``core/page_factory.py``'s
duplicate-registration check uses ``warnings.warn``).  Opt out per class with
``__skip_version_check__ = True`` for intentional cases (abstract intermediate
classes, helper mixins).

Triggered by an eager ``import pages.versions`` in ``tests/conftest.py``.

See INTENTIONAL_DECISIONS.shared.md (PageFactory + @version_page + autodiscovery + sanity sweep) for the rationale.
"""
import importlib
import inspect
import pkgutil
import warnings

from core.base_page import BasePage
from core.page_factory import _REGISTRY

# A broken versioned subpackage MUST take the run down here, and it does — the
# ``import_module`` below is what guarantees it, not an ``onerror`` callback.
#
# ``walk_packages`` does ``yield info`` BEFORE its own ``__import__(info.name)``,
# so for every package it finds, the loop body's ``import_module`` runs first and
# an ImportError propagates out of this module.  pkgutil's own ``except
# ImportError`` — the branch an ``onerror`` hook would serve — is unreachable
# from here.  (An earlier revision passed ``onerror=_reraise`` believing the
# ordering was incidental; it is fixed by the generator protocol, so the callback
# was dead code and was removed.)
#
# What this guards is a BROKEN versioned module — one that raises on import.  Its
# decorators never run, ``@version_page`` never registers, PageFactory silently
# falls back to the base class, and every v2 test runs GREEN against v1 page
# objects.  Nothing about that is worth trading for a tidy import.
#
# It does NOT guard a MISSING subtree, and the distinction matters: delete
# ``pages/versions/v2/`` and ``walk_packages`` simply yields nothing, so there is
# no import to fail and no error to raise.  That case is deliberately survivable
# — a single-version adopter keeps this package and leaves it empty (CONTRIBUTING,
# "Adopting the framework for your SUT") — which is also why
# ``tests/test_versioning.py`` checks autodiscovery from EVIDENCE and stays quiet
# when there is no version layer to walk.
_discovered_modules = []
for _finder, _name, _ispkg in pkgutil.walk_packages(__path__, prefix=f"{__package__}."):
    _discovered_modules.append(importlib.import_module(_name))

# ── Sanity sweep ─────────────────────────────────────────────
# Every BasePage subclass defined in a versioned module should be
# registered via @version_page.  Catches the common "forgot the
# decorator" failure mode that's otherwise silent.
_registered_classes = set(_REGISTRY.values())
for _module in _discovered_modules:
    for _cls_name, _cls in inspect.getmembers(_module, inspect.isclass):
        if (
            _cls.__module__ == _module.__name__          # defined here, not imported
            and issubclass(_cls, BasePage)
            and _cls is not BasePage
            and _cls not in _registered_classes
            # ``__dict__`` not ``getattr``: the opt-out is documented for
            # "abstract intermediate classes, helper mixins" — precisely classes
            # that exist to be subclassed — so an INHERITED read would silently
            # drop every descendant from the sweep.  Mirrors the sibling flag in
            # ``core/base_page.py::__init_subclass__``.
            and not _cls.__dict__.get("__skip_version_check__", False)
        ):
            warnings.warn(
                f"{_module.__name__}.{_cls_name} subclasses BasePage but is NOT "
                "in the PageFactory registry — did you forget "
                "@version_page(BaseClass, AppVersion.X)? PageFactory will silently "
                "fall back to the base class on version-aware lookups.  See "
                "INTENTIONAL_DECISIONS.shared.md (PageFactory + @version_page + "
                "autodiscovery + sanity sweep), or set ``__skip_version_check__ = "
                "True`` on the class if this is intentional (abstract intermediate, "
                "helper mixin).",
                UserWarning,
                # stacklevel=1: emitted from module-level sweep code during the
                # eager ``import pages.versions``; stacklevel=2 would blame
                # importlib rather than this file.
                stacklevel=1,
            )
