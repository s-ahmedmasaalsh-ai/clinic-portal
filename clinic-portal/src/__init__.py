from flask import Flask, abort, render_template_string
from flask_login import current_user, login_required

from src.config import Config
from src.extensions import csrf, db, login_manager, migrate
from src.forms.auth_forms import LogoutForm
from src.models.entities.user import User


def create_app(config_object=Config):
    """Application factory: إنشاء التطبيق وربط الإضافات والـ blueprints."""

    app = Flask(__name__)
    app.config.from_object(config_object)

    # نرفض تشغيل التطبيق بمفتاح جلسة غير مضبوط.
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY is required. Set it in .env or environment."
        )

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in first."

    @login_manager.user_loader
    def load_user(user_id):
        """Flask-Login يستخدمها لتحميل المستخدم من الـ session."""
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    # تأكد من استيراد كل موديلات الأعضاء قبل تشغيل migrations.
    # بعد استلام ملفاتهم أضيفوا imports صريحة هنا:
    #
    from src.models.entities import appointment  # noqa: F401  (شخص 3: الجدولة)
    # from src.models.entities import clinical
    # from src.models.entities import pharmacy
    #
    # لا تتركوها معلقة قبل إنشاء migration شاملة لجداولهم.

    from src.controllers.auth_controller import auth_bp

    app.register_blueprint(auth_bp)

    # بعد دمج شغل بقية الفريق، سجلوا الـ blueprints هنا:
    #
    # app.register_blueprint(appointment_bp)
    # app.register_blueprint(clinical_bp)
    # app.register_blueprint(pharmacy_bp)

    @app.route("/")
    def index():
        from flask import redirect, url_for

        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        return redirect(url_for("auth.login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        """
        صفحة مؤقتة للتأكد من عمل الدخول.

        عند دمج المشروع استبدلوها بتوجيه فعلي لكل role.
        """
        form = LogoutForm()

        return render_template_string(
            """
            <h1>Welcome, {{ user.name }}</h1>
            <p>Role: {{ user.role }}</p>
            <p>Temporary dashboard — connect the role-specific page.</p>

            <form method="post" action="{{ url_for('auth.logout') }}">
                {{ form.hidden_tag() }}
                {{ form.submit() }}
            </form>
            """,
            user=current_user,
            form=form,
        )

    @app.errorhandler(403)
    def forbidden(_error):
        return "Access denied", 403

    @app.errorhandler(404)
    def not_found(_error):
        return "Page not found", 404

    return app
