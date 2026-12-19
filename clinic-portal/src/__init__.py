from collections.abc import Mapping

from flask import Flask, g, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from src.controllers.forms.auth_forms import LogoutForm
from src.config import Config, config_for_environment, validate_production_config
from src.extensions import csrf, db, login_manager, migrate
from src.controllers.forms.auth_forms import LoginForm
from src.models.entities.user import (
    ROLE_ADMIN,
    ROLE_DOCTOR,
    ROLE_PATIENT,
    ROLE_LAB_TECHNICIAN,
    ROLE_EQUIPMENT_MANAGER,
    ROLE_PHARMACIST,
    User,
)


def _enable_sqlite_foreign_keys(connection, _connection_record):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_app(config_object=Config):
    """Application factory: إنشاء التطبيق وربط الإضافات والـ blueprints."""

    app = Flask(
    __name__,
    template_folder="view/templates",
    static_folder="view/static",
)
    if isinstance(config_object, str):
        config_object = config_for_environment(config_object)
    if isinstance(config_object, Mapping):
        environment = str(config_object.get("APP_ENV", "development")).lower()
        app.config.from_object(config_for_environment(environment))
        app.config.update(config_object)
    else:
        app.config.from_object(config_object)
    if app.config.get("DATABASE_URL"):
        app.config["SQLALCHEMY_DATABASE_URI"] = app.config["DATABASE_URL"]
    if app.config.get("APP_ENV") == "production":
        validate_production_config(app.config)

    if app.config.get("BEHIND_PROXY"):
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # نرفض تشغيل التطبيق بمفتاح جلسة غير مضبوط.
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY is required. Set it in .env or environment."
        )

    db.init_app(app)
    with app.app_context():
        if db.engine.dialect.name == "sqlite":
            event.listen(db.engine, "connect", _enable_sqlite_foreign_keys)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in first."

    @app.before_request
    def refresh_login_user_cache():
        # Flask test clients can keep an outer app context alive between requests.
        # Do not let Flask-Login's g-cache preserve a previous account across them.
        g.pop("_login_user", None)

    @login_manager.user_loader
    def load_user(user_id):
        """Flask-Login يستخدمها لتحميل المستخدم من الـ session."""
        try:
            user = db.session.execute(
                db.select(User).where(User.id == int(user_id)).execution_options(populate_existing=True)
            ).scalar_one_or_none()
            return user if user is not None and user.is_active else None
        except (TypeError, ValueError):
            return None

    # تأكد من استيراد كل موديلات الأعضاء قبل تشغيل migrations.
    from src.models.entities import appointment
    from src.models.entities import clinical, pharmacy

    from src.controllers import register_blueprints

    register_blueprints(app)

    from src.models.services.email_validation import email_validation_strategy

    app.extensions["email_validation_strategy"] = email_validation_strategy(
        app.config.get("ALLOW_RESERVED_TLD_EMAILS", False)
    )
    from src.models.services.lab_service import LabService
    from src.models.services.lab_results import PublishedLabResultsAdapter

    app.extensions["published_lab_results"] = PublishedLabResultsAdapter(LabService())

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
