"""User accounts seeded by ShopMock mock_app.

Email + name are deterministic (defined in ``mock_app/v1/seed.py`` and
``mock_app/v2/seed.py``).  Passwords are injected at test time from
the ``TEST_PASSWORD`` / ``TEST_ADMIN_PASSWORD`` environment variables
via the ``env`` fixture — never hardcode them here.

These constants are convenience aliases for human-readable assertions
("``assert page.user_full_name() == CUSTOMER_FULL_NAME``") so tests
don't have to dig into the env fixture for the same string.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class SeedUser:
    """A user account that exists in the mock app's seeded database."""
    email: str
    first_name: str
    last_name: str

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


CUSTOMER_JOHN = SeedUser(
    email="customer@shopmock.io",
    first_name="John",
    last_name="Doe",
)

CUSTOMER_JANE = SeedUser(
    email="jane@shopmock.io",
    first_name="Jane",
    last_name="Smith",
)

ADMIN = SeedUser(
    email="admin@shopmock.io",
    first_name="Site",
    last_name="Admin",
)


def unique_email(prefix: str = "test") -> str:
    """Return an email guaranteed to be unique across (and within) test runs.

    The mock app DB persists between runs, so registration tests must
    use a fresh address each time — otherwise the second run hits the
    "already exists" branch and the happy-path test flips to a failure.

    Combines millisecond timestamp + a short uuid suffix to survive
    parallel test execution within a single millisecond.
    """
    suffix = uuid.uuid4().hex[:8]
    return f"{prefix}-{int(time.time() * 1000)}-{suffix}@shopmock.io"
