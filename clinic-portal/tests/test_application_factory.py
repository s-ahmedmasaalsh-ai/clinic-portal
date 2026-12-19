import pytest
from sqlalchemy import inspect

from src import create_app
from src.config import DevelopmentConfig, ProductionConfig, TestingConfig
from src.extensions import db


class LocalDevelopmentConfig(DevelopmentConfig):
    SECRET_KEY = "local-development-key"


class SafeProductionConfig(ProductionConfig):
    SECRET_KEY = "8e9af23b04a44b0f9b2d0209aa6f3b45b603d8bb" * 2
    SQLALCHEMY_DATABASE_URI = (
        "mysql+pymysql://clinic:unit_test_secret_7f3a@localhost/clinic_portal"
    )


def production_config(**overrides):
    return type("CustomProductionConfig", (SafeProductionConfig,), overrides)


def test_named_configs_separate_development_testing_and_production_defaults():
    development = create_app(LocalDevelopmentConfig)
    testing = create_app(TestingConfig)
    production = create_app(SafeProductionConfig)

    assert development.config["APP_ENV"] == "development"
    assert development.config["DEBUG"] is True
    assert development.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:")

    assert testing.config["APP_ENV"] == "testing"
    assert testing.config["TESTING"] is True
    assert testing.config["SQLALCHEMY_DATABASE_URI"] == "sqlite:///:memory:"
    assert testing.config["WTF_CSRF_ENABLED"] is False

    assert production.config["APP_ENV"] == "production"
    assert production.config["DEBUG"] is False
    assert production.config["SESSION_COOKIE_SECURE"] is True
    assert production.config["WTF_CSRF_ENABLED"] is True
    assert production.config["ALLOW_RESERVED_TLD_EMAILS"] is False


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"SECRET_KEY": None}, "SECRET_KEY is required"),
        ({"SECRET_KEY": "too-short"}, "strong random value"),
        ({"SECRET_KEY": "x" * 64}, "strong random value"),
        ({"SECRET_KEY": "<at-least-32-bytes-of-random-secret>"}, "strong random value"),
        ({"SQLALCHEMY_DATABASE_URI": None}, "requires DATABASE_URL"),
        ({"SQLALCHEMY_DATABASE_URI": "not-a-database-url"}, "DATABASE_URL is invalid"),
        (
            {"SQLALCHEMY_DATABASE_URI": "mysql+pymysql://clinic:unit_test_secret_7f3a@localhost"},
            "host and name",
        ),
        (
            {"SQLALCHEMY_DATABASE_URI": "mysql+pymysql://user:password@localhost/clinic"},
            "placeholder values",
        ),
        (
            {"SQLALCHEMY_DATABASE_URI": "mysql+pymysql://clinic@localhost/clinic"},
            "database credentials",
        ),
        ({"SQLALCHEMY_DATABASE_URI": "sqlite:///clinic.db"}, "SQLite is not allowed"),
        ({"DEBUG": True}, "DEBUG and TESTING"),
        ({"TESTING": True}, "DEBUG and TESTING"),
        ({"SESSION_COOKIE_SECURE": False}, "SESSION_COOKIE_SECURE=True"),
        ({"SESSION_COOKIE_SECURE": "false"}, "SESSION_COOKIE_SECURE=True"),
        ({"SESSION_COOKIE_HTTPONLY": False}, "SESSION_COOKIE_HTTPONLY=True"),
        ({"SESSION_COOKIE_HTTPONLY": "false"}, "SESSION_COOKIE_HTTPONLY=True"),
        ({"SESSION_COOKIE_SAMESITE": "None"}, "SESSION_COOKIE_SAMESITE"),
        ({"WTF_CSRF_ENABLED": False}, "WTF_CSRF_ENABLED=True"),
        ({"WTF_CSRF_ENABLED": "false"}, "WTF_CSRF_ENABLED=True"),
        ({"ALLOW_RESERVED_TLD_EMAILS": True}, "reserved test-domain"),
        ({"ALLOW_RESERVED_TLD_EMAILS": "false"}, "reserved test-domain"),
    ],
)
def test_production_rejects_missing_or_unsafe_configuration(overrides, message):
    with pytest.raises(RuntimeError, match=message):
        create_app(production_config(**overrides))


def test_factory_rejects_missing_secret_in_nonproduction_too():
    class MissingDevelopmentSecret(DevelopmentConfig):
        SECRET_KEY = None

    with pytest.raises(RuntimeError, match="SECRET_KEY is required"):
        create_app(MissingDevelopmentSecret)


def test_two_app_instances_have_independent_database_and_policy_state():
    first = create_app(
        {
            "APP_ENV": "testing",
            "TESTING": True,
            "SECRET_KEY": "first-test-app-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "ALLOW_RESERVED_TLD_EMAILS": True,
        }
    )
    second = create_app(
        {
            "APP_ENV": "testing",
            "TESTING": True,
            "SECRET_KEY": "second-test-app-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "ALLOW_RESERVED_TLD_EMAILS": False,
        }
    )

    with first.app_context():
        db.create_all()
        first_tables = set(inspect(db.engine).get_table_names())
        first_engine = db.engine
    with second.app_context():
        second_tables = set(inspect(db.engine).get_table_names())
        second_engine = db.engine

    assert "users" in first_tables
    assert second_tables == set()
    assert first_engine is not second_engine
    assert first.config["SECRET_KEY"] != second.config["SECRET_KEY"]
    assert first.extensions["email_validation_strategy"] is not second.extensions[
        "email_validation_strategy"
    ]
    assert type(first.extensions["email_validation_strategy"]).__name__ == (
        "DemoEmailValidationStrategy"
    )
    assert type(second.extensions["email_validation_strategy"]).__name__ == (
        "PublicEmailValidationStrategy"
    )


def test_existing_domain_blueprints_and_route_endpoints_remain_registered():
    app = create_app(TestingConfig)
    rules = {(rule.rule, rule.endpoint) for rule in app.url_map.iter_rules()}

    assert {"auth", "appointment", "clinical", "pharmacy"}.issubset(
        app.blueprints.keys()
    )
    assert ("/auth/login", "auth.login") in rules
    assert ("/appointments/book", "appointment.book") in rules
    assert ("/admin/schedule", "appointment.admin_schedule") in rules
    assert (
        "/clinical/consultation/<int:appointment_id>",
        "clinical.consultation",
    ) in rules
    assert ("/pharmacy/prescriptions", "pharmacy.queue") in rules
    assert ("/dashboard", "dashboard") in rules


def test_factory_accepts_named_testing_environment():
    app = create_app("testing")
    assert app.config["APP_ENV"] == "testing"


def test_production_mapping_accepts_database_url_alias():
    app = create_app(
        {
            "APP_ENV": "production",
            "SECRET_KEY": SafeProductionConfig.SECRET_KEY,
            "DATABASE_URL": SafeProductionConfig.SQLALCHEMY_DATABASE_URI,
        }
    )
    assert (
        app.config["SQLALCHEMY_DATABASE_URI"]
        == SafeProductionConfig.SQLALCHEMY_DATABASE_URI
    )
