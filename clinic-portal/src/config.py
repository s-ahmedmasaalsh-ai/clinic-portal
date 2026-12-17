import os

from dotenv import load_dotenv


# يقرأ متغيرات البيئة من ملف .env أثناء التطوير.
# الملف ده ما يتحطش على Git لأنه ممكن يحتوي أسرار.
load_dotenv()


class Config:
    """
    إعدادات التطبيق الأساسية.

    في التطوير المحلي نستخدم SQLite.
    في بيئة MySQL نحدد DATABASE_URL في متغيرات البيئة.
    """

    SECRET_KEY = os.getenv("SECRET_KEY")

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "sqlite:///clinic.db",
    )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # حماية الـ session cookie.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")

    BEHIND_PROXY = os.getenv("BEHIND_PROXY", "false").lower() == "true"

    # في السيرفر الحقيقي باستخدام HTTPS خليها true في البيئة.
    SESSION_COOKIE_SECURE = (
        os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )

    # CSRF مفعّل تلقائياً بواسطة Flask-WTF.
    WTF_CSRF_ENABLED = True

    ALLOW_RESERVED_TLD_EMAILS = (
        os.getenv("ALLOW_RESERVED_TLD_EMAILS", "true").lower() == "true"
    )

    # Demo credentials must never be created accidentally in production.
    ALLOW_DEMO_SEED = os.getenv("ALLOW_DEMO_SEED", "false").lower() == "true"

    # بعد خمس محاولات دخول خاطئة يقفل الحساب مؤقتاً.
    MAX_FAILED_LOGIN_ATTEMPTS = 5
    LOGIN_LOCK_MINUTES = 15


class TestConfig(Config):
    """إعدادات منفصلة للاختبارات."""

    TESTING = True
    SECRET_KEY = "test-secret-key-not-for-production"

    # قاعدة بيانات مؤقتة داخل الذاكرة لكل تشغيل اختبارات.
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

    # نوقف CSRF في اختبارات الـ routes البسيطة.
    # لازم يبقى عندكم اختبار منفصل يتأكد أن CSRF مفعّل فعلياً.
    WTF_CSRF_ENABLED = False

    # Tests explicitly exercise the demo seed; production defaults to false.
    ALLOW_DEMO_SEED = True
