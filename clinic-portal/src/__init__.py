from collections.abc import Mapping

from flask import Flask, g, redirect, render_template, session, url_for
from flask_login import current_user, login_required, logout_user
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix

from src.config import (
    CONFIGURATIONS,
    DevelopmentConfig,
    config_for_environment,
    validate_production_config,
)
from src.controllers import register_blueprints
from src.controllers.forms.auth_forms import LogoutForm
from src.extensions import csrf, db, login_manager, migrate
from src.models.entities.user import (
    ROLE_ADMIN,
    ROLE_DOCTOR,
    ROLE_EQUIPMENT_MANAGER,
    ROLE_LAB_TECHNICIAN,
    ROLE_PATIENT,
    ROLE_PHARMACIST,
)
from src.models.repositories.user_repository import UserRepository
from src.models.services.email_validation import email_validation_strategy


def _enable_sqlite_foreign_keys(connection, _connection_record):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _load_config(app, config_object):
    if config_object is None:
        config_object = config_for_environment()

    if isinstance(config_object, Mapping):
        base_config = config_for_environment(config_object.get("APP_ENV"))
        app.config.from_object(base_config)
        app.config.from_mapping(config_object)
        if (
            "DATABASE_URL" in config_object
            and "SQLALCHEMY_DATABASE_URI" not in config_object
        ):
            app.config["SQLALCHEMY_DATABASE_URI"] = config_object["DATABASE_URL"]
        return

    if isinstance(config_object, str) and config_object.lower() in CONFIGURATIONS:
        config_object = CONFIGURATIONS[config_object.lower()]

    # Custom config classes conventionally inherit Config/one of its profiles;
    # these base values also make small classes and imported config paths usable.
    app.config.from_object(DevelopmentConfig)
    app.config.from_object(config_object)


def _validate_config(app):
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is required. Set it in .env or environment.")
    if str(app.config.get("APP_ENV", "")).lower() == "production":
        validate_production_config(app.config)


def _load_user(user_id):
    """Flask-Login loader; refresh the active user through its repository."""
    try:
        return UserRepository().get_by_id(int(user_id), refresh=True)
    except (TypeError, ValueError):
        return None


def create_app(config_name=None, *, config_object=None):
    """Create an app from a named profile or legacy config object/mapping.

    ``config_name`` accepts ``development``, ``testing`` or ``production``;
    passing a config class/object or mapping remains supported for existing callers.
    ``config_object`` is retained as a keyword-only compatibility alias.
    """
    if config_object is not None:
        if config_name is not None:
            raise TypeError("Pass either config_name or config_object, not both.")
        config_name = config_object

    app = Flask(
        __name__,
        template_folder="view/templates",
        static_folder="view/static",
    )
    _load_config(app, config_name)
    _validate_config(app)

    if app.config.get("BEHIND_PROXY"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # These policies are per Flask app, not mutable process-wide singletons.
    app.extensions["email_validation_strategy"] = email_validation_strategy(
        app.config.get("ALLOW_RESERVED_TLD_EMAILS", False)
    )

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in first."
    login_manager.user_loader(_load_user)

    @app.before_request
    def reject_inactive_account():
        """Refresh the session user so account suspension takes effect promptly."""
        g.pop("_login_user", None)
        if current_user.is_authenticated and not current_user.is_active:
            logout_user()
            session.clear()

    # Import every model module before migrations inspect SQLAlchemy metadata.
    from src.models.entities import appointment  # noqa: F401
    from src.models.entities import clinical, pharmacy, support, user  # noqa: F401

    with app.app_context():
        if db.engine.dialect.name == "sqlite":
            event.listen(db.engine, "connect", _enable_sqlite_foreign_keys)

    register_blueprints(app)

    @app.context_processor
    def inject_layout_context():
        unread_count = 0
        if current_user.is_authenticated:
            from src.models.services.scheduling_service import SchedulingService

            try:
                unread_count = SchedulingService().unread_count(current_user.id)
            except SQLAlchemyError:
                db.session.rollback()
        return {
            "unread_notifications_count": unread_count,
            "logout_form": LogoutForm(),
            "ROLE_ADMIN": ROLE_ADMIN,
            "ROLE_DOCTOR": ROLE_DOCTOR,
            "ROLE_PATIENT": ROLE_PATIENT,
            "ROLE_PHARMACIST": ROLE_PHARMACIST,
            "ROLE_LAB_TECHNICIAN": ROLE_LAB_TECHNICIAN,
            "ROLE_EQUIPMENT_MANAGER": ROLE_EQUIPMENT_MANAGER,
        }

    @app.route("/")
    def index():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        return redirect(url_for("auth.login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        return render_template("dashboard.html", user=current_user)

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    return app
