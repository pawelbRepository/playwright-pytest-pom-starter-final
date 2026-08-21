from __future__ import annotations

from pathlib import Path


class Config:
    SECRET_KEY = "shopmock-v2-not-secret"
    SESSION_COOKIE_NAME = "shopmock_v2_session"

    _db_path = Path(__file__).resolve().parent / "v2.db"
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{_db_path}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None

    APP_NAME = "ShopMock"
    APP_VERSION_LABEL = "v2.0"
