from __future__ import annotations

from pathlib import Path


class Config:
    SECRET_KEY = "shopmock-v1-not-secret"  # mock app — fine to hardcode
    SESSION_COOKIE_NAME = "shopmock_v1_session"

    _db_path = Path(__file__).resolve().parent / "v1.db"
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{_db_path}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None  # no CSRF expiry — mock-friendly

    APP_NAME = "ShopMock"
    APP_VERSION_LABEL = "v1.0"
