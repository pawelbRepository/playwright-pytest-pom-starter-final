"""``Environment`` — one validated entry of ``config/environments.json``.

Turns the raw JSON dict into a frozen dataclass, failing fast and by NAME on
the mistakes that are otherwise diagnosed deep inside a run: a missing, empty
or unknown key, an ``APP_URL`` that is not an http(s) URL with a host, and
a login with an ``@`` that is not an e-mail address.  Every ``*_password`` field
is wrapped in :class:`utils.secret.Secret`, so it masks itself in reprs, logs and
Allure parameters while still filling forms with the real value.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, fields
from urllib.parse import urlparse

from utils.secret import Secret, hide_secrets


# Practical email validator — not RFC 5321 perfect, but rejects the
# common typos we actually see in environments.json: missing TLD,
# single-char TLD, numeric TLDs, embedded whitespace.
#
# Local-part allows the RFC 5322 "atext" set (letters, digits, and
# ! # $ % & ' * + / = ? ^ _ ` { | } ~ . - ).
# Domain supports IDN names (Unicode letters in subdomains) thanks to
# ``re.UNICODE`` + ``\w`` — accepts ``user@münchen.de`` as well as the
# Punycode-encoded form ``user@xn--mnchen-3ya.de``.
# TLD is still required to be ≥2 ASCII letters (the common case).
# For full RFC compliance, switch to the email-validator package and
# Pydantic EmailStr.
_EMAIL_RE = re.compile(
    r"^[\w.!#$%&'*+/=?^_`{|}~\-]+@[\w\-]+(?:\.[\w\-]+)*\.[A-Za-z]{2,}$",
    re.UNICODE,
)
_REQUIRED_KEYS: tuple[str, ...] = (
    "APP_URL", "APP_VERSION", "USER_EMAIL", "USER_NAME", "USER_PASSWORD",
)

# Every other field is optional: it has a default, and an absent key leaves it.


@dataclass(frozen=True)
class Environment:
    """Typed access to environment-specific config from environments.json."""
    app_url: str
    app_version: str
    user_email: str
    user_name: str
    user_password: str
    # Optional admin account.  Empty strings when the environment has no
    # admin role (legacy dev/qa).  Populated for ShopMock environments.
    admin_email: str = ""
    admin_name: str = ""
    admin_password: str = ""

    def __post_init__(self) -> None:
        # Wrap credentials in Secret so they mask in EVERY repr/str diagnostic
        # channel (@allure.step params, logs, tracebacks) while staying real
        # strings for form fills — Playwright serialises the raw buffer via JSON,
        # so the real password is still transmitted.  frozen-safe via
        # object.__setattr__.
        #
        # The isinstance guard keeps this idempotent: without it, re-running
        # __post_init__ on an already-wrapped value (e.g. dataclasses.replace)
        # would double-wrap into Secret(Secret(pw)), whose real value collapses
        # to '****' — silently corrupting the password.
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name.endswith("_password") and isinstance(value, str) and not isinstance(value, Secret):
                object.__setattr__(self, field.name, Secret(value))

    def __repr__(self) -> str:
        # Delegate masking to Secret.__repr__ so an EMPTY password renders ''
        # (not a misleading '****') — the login-less SUT case under
        # FW_REQUIRE_AUTHENTICATION_DATA=false.  A real password still shows '****'.
        admin_repr = (
            f", admin_email={self.admin_email!r}, admin_name={self.admin_name!r}, "
            f"admin_password={self.admin_password!r}"
            if self.admin_email else ""
        )
        return (f"Environment(app_url={self.app_url!r}, app_version={self.app_version!r}, "
                f"user_email={self.user_email!r}, user_name={self.user_name!r}, "
                f"user_password={self.user_password!r}{admin_repr})")

    @property
    def has_admin(self) -> bool:
        return bool(self.admin_email)

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> Environment:
        missing = [k for k in _REQUIRED_KEYS if k not in data]
        if missing:
            raise ValueError(
                f"Environment config missing required keys: {', '.join(missing)}"
            )

        # A misspelled OPTIONAL key would otherwise look like an absent one, and an
        # environment without ADMIN_EMAIL quietly skips every admin test.
        known = {f.name.upper() for f in fields(cls)}
        unknown = [k for k in data if k not in known and not k.startswith("_")]
        if unknown:
            raise ValueError(
                f"Environment config has unknown keys: {', '.join(unknown)} "
                f"(known: {', '.join(sorted(known))})"
            )

        empty = [k for k in _REQUIRED_KEYS if k != "USER_PASSWORD" and not data[k]]
        if empty:
            raise ValueError(
                f"Environment config has empty values for: {', '.join(empty)}"
            )

        parsed = urlparse(data["APP_URL"])
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                f"APP_URL must be a valid http(s) URL with host — got: {hide_secrets(data['APP_URL'])!r}"
            )
        # Every PATH is appended to it: https://host/?token=x or https://host/# would
        # open the start page for each of them.
        if "?" in data["APP_URL"] or "#" in data["APP_URL"]:
            raise ValueError(
                "APP_URL must end before any ? or # (a route like /#/tasks goes into "
                f"PATH) — got: {hide_secrets(data['APP_URL'])!r}"
            )

        # A login may be a plain name (``jkowalski``); with an ``@`` it is an address,
        # and a typo in it is worth catching here.
        for key in sorted(k for k in known if k.endswith("_EMAIL")):
            login = data.get(key) or ""
            if "@" in login and not _EMAIL_RE.match(login):
                raise ValueError(f"{key} must look like an email address — got: {login!r}")

        return cls(**{f.name: data[f.name.upper()] for f in fields(cls) if f.name.upper() in data})
