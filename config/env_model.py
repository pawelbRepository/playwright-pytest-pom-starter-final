"""``Environment`` — one validated entry of ``config/environments.json``.

Turns the raw JSON dict into a frozen dataclass, failing fast and by NAME on
the mistakes that are otherwise diagnosed deep inside a run: a missing or
empty required key, an ``APP_URL`` that is not an http(s) URL with a host, and
an e-mail that does not look like one.  Both passwords are wrapped in
:class:`utils.secret.Secret`, so they mask themselves in reprs, logs and Allure
parameters while still filling forms with the real value.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from utils.secret import Secret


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

# Optional admin keys (ADMIN_EMAIL / ADMIN_NAME / ADMIN_PASSWORD) are
# read individually via ``data.get(...)`` in ``from_dict`` — no tuple
# needed, the absence is the signal.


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
        if not isinstance(self.user_password, Secret):
            object.__setattr__(self, "user_password", Secret(self.user_password))
        if not isinstance(self.admin_password, Secret):
            object.__setattr__(self, "admin_password", Secret(self.admin_password))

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

        empty = [k for k in _REQUIRED_KEYS if k != "USER_PASSWORD" and not data[k]]
        if empty:
            raise ValueError(
                f"Environment config has empty values for: {', '.join(empty)}"
            )

        parsed = urlparse(data["APP_URL"])
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                f"APP_URL must be a valid http(s) URL with host — got: {data['APP_URL']!r}"
            )

        if not _EMAIL_RE.match(data["USER_EMAIL"]):
            raise ValueError(
                f"USER_EMAIL must look like an email address — got: {data['USER_EMAIL']!r}"
            )

        admin_email = data.get("ADMIN_EMAIL", "")
        if admin_email and not _EMAIL_RE.match(admin_email):
            raise ValueError(
                f"ADMIN_EMAIL must look like an email address — got: {admin_email!r}"
            )

        return cls(
            app_url=data["APP_URL"],
            app_version=data["APP_VERSION"],
            user_email=data["USER_EMAIL"],
            user_name=data["USER_NAME"],
            user_password=data["USER_PASSWORD"],
            admin_email=admin_email,
            admin_name=data.get("ADMIN_NAME", ""),
            admin_password=data.get("ADMIN_PASSWORD", ""),
        )
