"""Environment-specific Flask configuration and production safety checks."""

import os

from dotenv import load_dotenv

load_dotenv()


def _env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Shared defaults. Use a named subclass for each runtime environment."""

    APP_ENV = "development"
    SECRET_KEY = os.getenv("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///clinic.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", False)
    BEHIND_PROXY = _env_bool("BEHIND_PROXY", False)

    WTF_CSRF_ENABLED = True
    ALLOW_RESERVED_TLD_EMAILS = _env_bool("ALLOW_RESERVED_TLD_EMAILS", True)
    # Seeding known demo accounts is opt-in outside the test profile.
    ALLOW_DEMO_SEED = _env_bool("ALLOW_DEMO_SEED", False)

    MAX_FAILED_LOGIN_ATTEMPTS = 5
    LOGIN_LOCK_MINUTES = 15


class DevelopmentConfig(Config):
    """Local development: convenient SQLite defaults, never production-safe."""

    APP_ENV = "development"
    DEBUG = True
    TESTING = False


class TestingConfig(Config):
    """Isolated in-memory database and disabled CSRF for route test clients."""

    APP_ENV = "testing"
    DEBUG = False
    TESTING = True
    SECRET_KEY = "test-secret-key-not-for-production"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = False
    ALLOW_RESERVED_TLD_EMAILS = True
    ALLOW_DEMO_SEED = True


# Keep the historical import used by the existing test suite and local callers.
TestConfig = TestingConfig


class ProductionConfig(Config):
    """Production defaults fail closed; secrets and a non-SQLite DB are required."""

    APP_ENV = "production"
    DEBUG = _env_bool("DEBUG", False)
    TESTING = _env_bool("TESTING", False)
    SECRET_KEY = os.getenv("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", True)
    SESSION_COOKIE_HTTPONLY = _env_bool("SESSION_COOKIE_HTTPONLY", True)
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    WTF_CSRF_ENABLED = _env_bool("WTF_CSRF_ENABLED", True)
    ALLOW_RESERVED_TLD_EMAILS = _env_bool("ALLOW_RESERVED_TLD_EMAILS", False)
    ALLOW_DEMO_SEED = False


CONFIGURATIONS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def config_for_environment(environment=None):
    """Return a named configuration, using APP_ENV (development by default)."""

    name = (environment or os.getenv("APP_ENV", "development")).strip().lower()
    try:
        return CONFIGURATIONS[name]
    except KeyError as exc:
        valid = ", ".join(sorted(CONFIGURATIONS))
        raise ValueError(f"Unknown APP_ENV {name!r}; choose one of: {valid}.") from exc


def validate_production_config(config):
    """Reject production configurations that would weaken session/data safety."""

    secret_key = config.get("SECRET_KEY")
    if not isinstance(secret_key, str) or not secret_key.strip():
        raise RuntimeError("SECRET_KEY is required and must be a non-empty production value.")

    normalized_secret = secret_key.strip().lower()
    obvious_placeholders = {
        "secret",
        "changeme",
        "change-me",
        "replace-with-a-long-random-secret",
        "test-secret-key-not-for-production",
    }
    if (
        secret_key != secret_key.strip()
        or len(secret_key.encode("utf-8")) < 32
        or normalized_secret in obvious_placeholders
        or len(set(secret_key)) < 8
        or "<" in secret_key
        or ">" in secret_key
        or any(
            marker in normalized_secret
            for marker in ("replace-me", "replace-with", "your-secret", "change-me", "placeholder")
        )
    ):
        raise RuntimeError(
            "Production SECRET_KEY must be a strong random value of at least 32 bytes."
        )

    database_uri = config.get("SQLALCHEMY_DATABASE_URI")
    if not isinstance(database_uri, str) or not database_uri.strip():
        raise RuntimeError("Production requires DATABASE_URL for a persistent database.")

    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import ArgumentError, NoSuchModuleError

    try:
        parsed_url = make_url(database_uri)
        database_backend = parsed_url.get_backend_name()
        parsed_url.get_dialect()
    except (ArgumentError, ImportError, NoSuchModuleError, TypeError, ValueError) as exc:
        raise RuntimeError(
            "Production DATABASE_URL is invalid or its driver is unavailable."
        ) from exc
    if database_backend == "sqlite":
        raise RuntimeError("SQLite is not allowed for production; configure a server database.")
    if not parsed_url.host or not parsed_url.database:
        raise RuntimeError("Production DATABASE_URL must include a database host and name.")
    if not parsed_url.username or not parsed_url.password:
        raise RuntimeError("Production DATABASE_URL must include database credentials.")
    placeholder_parts = {
        "user",
        "username",
        "password",
        "changeme",
        "change-me",
        "example",
        "host",
        "database",
        "db_name",
        "your-user",
        "your-password",
    }
    url_parts = (
        parsed_url.username,
        parsed_url.password,
        parsed_url.host,
        parsed_url.database,
    )
    if any(
        part.lower() in placeholder_parts or part.startswith("<") or part.endswith(">")
        for part in url_parts
    ):
        raise RuntimeError("Production DATABASE_URL must not contain placeholder values.")

    if config.get("DEBUG") or config.get("TESTING"):
        raise RuntimeError("DEBUG and TESTING must both be disabled in production.")
    if config.get("SESSION_COOKIE_SECURE") is not True:
        raise RuntimeError("Production requires SESSION_COOKIE_SECURE=True.")
    if config.get("SESSION_COOKIE_HTTPONLY") is not True:
        raise RuntimeError("Production requires SESSION_COOKIE_HTTPONLY=True.")
    same_site = str(config.get("SESSION_COOKIE_SAMESITE", "")).lower()
    if same_site not in {"lax", "strict"}:
        raise RuntimeError("Production SESSION_COOKIE_SAMESITE must be 'Lax' or 'Strict'.")
    if config.get("WTF_CSRF_ENABLED") is not True:
        raise RuntimeError("Production requires WTF_CSRF_ENABLED=True.")
    if config.get("ALLOW_RESERVED_TLD_EMAILS") is not False:
        raise RuntimeError("Production must reject reserved test-domain email addresses.")
    if config.get("ALLOW_DEMO_SEED") is not False:
        raise RuntimeError("Production must disable demo seed accounts.")
