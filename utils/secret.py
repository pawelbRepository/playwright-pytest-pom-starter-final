"""``Secret`` — a ``str`` that hides its value in text/diagnostic output.

The framework masks credentials in two diagnostic channels already —
``Environment.__repr__`` prints ``user_password='****'`` and the action log
masks fills into password-like selectors — but ``@allure.step`` captures a
decorated method's arguments and serialises them for the report.  For a
plain ``password: str`` argument that means the raw value lands verbatim in
every published Allure report (verified: allure-commons ``represent()`` uses
``str(value)`` for ``str`` instances).

``Secret`` closes that third channel.  It subclasses ``str`` and overrides
BOTH ``__repr__`` and ``__str__`` to render ``****`` — allure, logs and
tracebacks show the mask — while the underlying character buffer is intact,
so ``json``-based serialisation (how Playwright's ``Locator.fill`` sends the
value over the wire) still transmits the real password, and equality /
hashing against the plain string are preserved.

See INTENTIONAL_DECISIONS.shared.md (Credential masking across diagnostic channels).
"""
from __future__ import annotations


class Secret(str):
    """A ``str`` whose ``repr``/``str`` render ``****`` but whose value is real.

    ``Secret("hunter2")`` fills forms with ``hunter2`` (Playwright serialises
    the raw buffer via JSON) yet shows ``****`` in every ``@allure.step``
    parameter, log line, and traceback.  Equality and hashing are inherited
    from ``str`` unchanged, so ``Secret("x") == "x"`` and dict lookups work.
    """

    __slots__ = ()

    def __repr__(self) -> str:
        # An empty secret has nothing to hide — render it plainly so an unset
        # password reads as '' (not a misleading '****') in logs / Allure /
        # tracebacks, which would otherwise look like a real 4-char value.
        return "'****'" if len(self) else "''"

    def __str__(self) -> str:
        return "****" if len(self) else ""
