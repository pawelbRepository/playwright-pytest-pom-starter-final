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

Texts written by somebody else (the page source, an error of Playwright) hold the
real value, so every ``Secret`` is also remembered and :func:`hide_secrets` takes
it out of them.  A token in an address (``/reset?token=...``) works like a password,
and nobody types it, so it is known by the name of its parameter.
``infrastructure/action_logging.py::enable_secret_hiding`` runs everything through it
that goes to the log, to the report of pytest and to Allure.

See INTENTIONAL_DECISIONS.shared.md (Credential masking across diagnostic channels).
"""
from __future__ import annotations

import functools
import json
import re
from html import escape
from urllib.parse import quote

#: The raw text of every secret :func:`hide_secrets` looks for.
known_secrets: set[str] = set()
# As a password these protect nothing, and hiding them would take the names of fields and
# parameters out of every log.
_FIELD_WORDS = frozenset({"password", "passwd", "pwd", "secret", "token", "passwort", "kennwort", "hasło", "haslo"})

# From this length on a secret is no ordinary word and is hidden wherever it stands, also in
# the path of an address (``/reset/<token>``).
_LONG = 16
# A shorter one is hidden only where it stands alone, so that "admin" does not blank out
# /admin/login or admin-table.  An escape before it (``\n`` in JSON, ``\xa0`` in a repr,
# ``%3D`` in an address) is not a part of the word.
_START = (
    r"(?:(?<![\w/-])|(?<=\\[nrt])|(?<=\\x[0-9a-f]{2})|(?<=\\u[0-9A-Fa-f]{4})"
    r"|(?<=%(?!2[Ff])[0-9A-Fa-f]{2}))"
)
_END = r"(?![\w/-])"

#: Address parameters whose value works like a key.  Any letter case; the end of the name
#: is enough, so "token" is also ``access_token`` and ``resetToken``.  Add your own here.
_TOKEN_PARAMETERS = (
    "token", "token_hash", "api_key", "api-key", "apikey", "secret", "signature", "sig",
    "password", "passwd", "pwd", "oobcode", "samlresponse", "jsessionid",
)
# An address stands in a text as it is, in HTML (``&amp;``), in JSON or JavaScript
# (``\u0026``, ``\x26``) or inside another address, encoded once or more (``%3Ftoken%3D``).
_SEPARATOR = r"(?:[?&#;]|\\u0026|\\x26|%(?:25)*(?:3F|26|23))"
_EQUALS = r"(?:=|\\u003d|\\x3d|&#x3D;|%(?:25)*3D)"
_CHAR = r"""[^&#?;\s"'<>\\]"""


def _parameter(names: str, value: str) -> re.Pattern[str]:
    return re.compile(rf"({_SEPARATOR}(?:{names}){_EQUALS}){value}", re.IGNORECASE)


_TOKENS = (
    _parameter(rf"[\w.-]*(?:{'|'.join(map(re.escape, _TOKEN_PARAMETERS))})", f"{_CHAR}+"),
    # These have an everyday meaning too (the ``code`` of a coupon), but not with 20
    # characters: a sign-on, a reset link, an API key.
    _parameter(r"code|ticket|[\w.-]*key", f"{_CHAR}{{20,}}"),
    # https://user:password@host, up to the last @
    re.compile(r"""(://[^/\s:@"'<>]*:)[^/\s"'<>]+(?=@)"""),
)
# A JSON Web Token, wherever it stands on its own; an escape before it is not a part of it.
_JWT = re.compile(
    r"eyJ(?:(?<![\w-]eyJ)|(?<=\\[nrt]eyJ)|(?<=\\u[0-9A-Fa-f]{4}eyJ)|(?<=%[0-9A-Fa-f]{2}eyJ))"
    r"[\w-]{10,}(?:\.[\w-]*){2,4}"
)


def remember_secret(value: str) -> None:
    """Have :func:`hide_secrets` hide *value* from now on.

    Not up to three characters: a "123" (the CVV of a card) stands alone in any text.
    """
    if len(value) > 3 and value.lower() not in _FIELD_WORDS:
        known_secrets.add("".join(value))  # str() or an f-string of a Secret gives ****


@functools.cache
def _spellings(char: str) -> str:
    """A pattern for *char* as text, HTML, JSON and a URL write it: ``&``, ``&amp;``, ``%26``."""
    ways = {char, escape(char), json.dumps(char)[1:-1], quote(char, safe="")}
    ways |= {" ": {"+"}, "\xa0": {"&nbsp;"}, "'": {"\\'"}}.get(char, set())    # the last one in a repr
    return f"(?:{'|'.join(map(re.escape, ways))})" if len(ways) > 1 else re.escape(char)


@functools.lru_cache(maxsize=1)     # built anew only when another secret is known
def _pattern(secrets: frozenset[str]) -> re.Pattern[str]:
    # The longest first, because one password can be the beginning of another.
    longest_first = sorted(secrets, key=len, reverse=True)
    anywhere = ["".join(map(_spellings, secret)) for secret in longest_first if len(secret) >= _LONG]
    alone = ["".join(map(_spellings, secret)) for secret in longest_first if len(secret) < _LONG]
    if alone:
        anywhere.append(f"{_START}(?:{'|'.join(alone)}){_END}")
    return re.compile("|".join(anywhere))


# pytest colours the values of a failed ``==``, with ``-n`` always.  A colour code before a
# secret, or in the middle of it, would keep the patterns from finding it.
_TERMINAL_CODE = re.compile(r"\x1b\[[0-?]*[A-Za-z]")


def hide_secrets(text: str) -> str:
    """*text* with ``****`` in place of every remembered secret and of tokens in addresses."""
    text = _hide(text)
    if "\x1b[" in text:
        plain = _TERMINAL_CODE.sub("", text)
        if (clean := _hide(plain)) != plain:    # only then the text loses its colours
            return clean
    return text


def _hide(text: str) -> str:
    if known_secrets:   # first: a token ends at a space or a "#", a password may hold one
        text = _pattern(frozenset(known_secrets)).sub("****", text)
    for token in _TOKENS:
        text = token.sub(r"\1****", text)
    return _JWT.sub("****", text)


class Secret(str):
    """A ``str`` whose ``repr``/``str`` render ``****`` but whose value is real.

    ``Secret("hunter2")`` fills forms with ``hunter2`` (Playwright serialises
    the raw buffer via JSON) yet shows ``****`` in every ``@allure.step``
    parameter, log line, and traceback.  Equality and hashing are inherited
    from ``str`` unchanged, so ``Secret("x") == "x"`` and dict lookups work.
    """

    __slots__ = ()

    def __new__(cls, value: str = "") -> Secret:
        secret = super().__new__(cls, value)
        remember_secret(secret)
        return secret

    def __repr__(self) -> str:
        # An empty secret has nothing to hide — render it plainly so an unset
        # password reads as '' (not a misleading '****') in logs / Allure /
        # tracebacks, which would otherwise look like a real 4-char value.
        return "'****'" if len(self) else "''"

    def __str__(self) -> str:
        return "****" if len(self) else ""

    def __format__(self, format_spec: str) -> str:
        # ``str.__format__`` reads the raw buffer once a width or an alignment is
        # given, so ``f"{password:>20}"`` used to print the password.
        return format(str(self), format_spec)
