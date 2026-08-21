from __future__ import annotations

from pathlib import Path

from flask import Flask, redirect, url_for

from mock_app.v2.config import Config
from mock_app.v2.extensions import csrf, db, login_manager


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to continue."
    csrf.init_app(app)

    from mock_app.v2.models import User

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    from mock_app.v2.routes.account import account_bp
    from mock_app.v2.routes.admin import admin_bp
    from mock_app.v2.routes.auth import auth_bp
    from mock_app.v2.routes.shop import shop_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(shop_bp)
    app.register_blueprint(account_bp, url_prefix="/account")
    app.register_blueprint(admin_bp, url_prefix="/admin")

    @app.route("/")
    def index():
        return redirect(url_for("shop.catalog"))

    @app.context_processor
    def inject_globals():
        from mock_app.v2.models import Category

        return {
            "app_name": app.config["APP_NAME"],
            "app_version_label": app.config["APP_VERSION_LABEL"],
            "all_categories": Category.query.order_by(Category.name.asc()).all(),
        }

    with app.app_context():
        db_path = Path(app.config["SQLALCHEMY_DATABASE_URI"].replace("sqlite:///", ""))
        fresh = not db_path.exists()
        db.create_all()
        if fresh:
            from mock_app.v2.seed import seed

            seed()

    return app
