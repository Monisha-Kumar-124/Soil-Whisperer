"""Soil Whisperer Flask application factory."""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime

try:
    import sqlite3  # noqa: F401
except ImportError:
    import pysqlite3  # type: ignore

    sys.modules["sqlite3"] = pysqlite3
    sys.modules["sqlite3.dbapi2"] = pysqlite3.dbapi2

from flask import Flask, render_template
from flask_login import current_user
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, login_manager, migrate
from config import CONFIG_MAP


def _configure_logging(app: Flask) -> None:
    if not app.debug and not app.testing:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("[%(asctime)s] %(levelname)s in %(module)s: %(message)s")
        )
        app.logger.addHandler(handler)
        app.logger.setLevel(logging.INFO)


def create_app(config_name: str | None = None) -> Flask:
    env_name = (config_name or os.environ.get("FLASK_ENV", "development")).lower().strip()
    config_cls = CONFIG_MAP.get(env_name, CONFIG_MAP["default"])
    if hasattr(config_cls, "validate"):
        config_cls.validate()

    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_cls)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    _configure_logging(app)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db)

    # Import models so SQLAlchemy / Alembic discover all tables
    from app import models  # noqa: F401

    # Register blueprints
    from app.agriculture import agriculture_bp
    from app.auth import auth_bp
    from app.dashboard import dashboard_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(agriculture_bp, url_prefix="/agriculture")

    # Create tables automatically on first launch for zero-friction local SQLite setup
    with app.app_context():
        db.create_all()
        if app.config.get("AUTO_SEED_DEMO") and models.User.query.count() == 0:
            try:
                from scripts.seed_demo_data import seed_demo_records

                seed_demo_records()
            except Exception as exc:  # pragma: no cover - defensive preview guard
                db.session.rollback()
                app.logger.warning("Auto-seeding demo account skipped: %s", exc)

    @app.context_processor
    def inject_globals() -> dict:
        unread_count = 0
        recent_notifications = []
        if current_user.is_authenticated:
            from app.models import Notification

            unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
            recent_notifications = (
                Notification.query.filter_by(user_id=current_user.id)
                .order_by(Notification.created_at.desc())
                .limit(5)
                .all()
            )
        return {
            "app_name": "Soil Whisperer",
            "app_tagline": "Listen to Your Soil. Grow a Better Future.",
            "current_year": datetime.now().year,
            "unread_notifications_count": unread_count,
            "header_notifications": recent_notifications,
        }

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_err):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    return app
