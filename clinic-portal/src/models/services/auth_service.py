from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy.exc import IntegrityError

from src.exceptions import Conflict, InvalidCredentials, ValidationError
from src.extensions import db
from src.models.entities.user import ROLE_PATIENT, User
from src.models.repositories.user_repository import UserRepository


class AuthService:
    """
    قواعد التسجيل والدخول.

    الـ controller لا يحسب عدد المحاولات ولا يخزن كلمات المرور.
    كل ذلك هنا.
    """

    def __init__(self):
        self.users = UserRepository()

    @staticmethod #تتحقق من أن كلمة المرور صالحة قبل تشفيرها
    def _validate_password(password: str) -> None: 
        """
        bcrypt لا يقبل كلمات مرور تتجاوز 72 بايت.

        الحد الأدنى هنا قرار عملي للتطبيق وليس محدداً رقمياً في SRS.
        """
        if not password or len(password) < 8:
            raise ValidationError(
                "Password must be at least 8 characters."
            )

        if len(password.encode("utf-8")) > 72:
            raise ValidationError(
                "Password is too long."
            )

    def register_patient(
        self,
        *,
        name,
        email,
        password,
        phone=None,
        date_of_birth=None,
    ):
        """تسجيل مريض فقط. لا نسمح بإرسال role من الفورم."""

        name = (name or "").strip()
        email = (email or "").strip().lower()

        if not name:
            raise ValidationError("Name is required.")

        if not email:
            raise ValidationError("Email is required.")

        self._validate_password(password)

        if self.users.find_by_email(email):
            raise Conflict("Email is already registered.")

        user = User(
            name=name,
            email=email,
            role=ROLE_PATIENT,
            phone=phone,
            date_of_birth=date_of_birth,
            account_status="active",
            failed_login_attempts=0,
        )

        user.set_password(password)
        self.users.add(user)

        try:
            db.session.commit()
        except IntegrityError:
            # حتى لو طلبان سجلا نفس البريد في نفس الوقت،
            # الـ unique constraint تحمي قاعدة البيانات.
            db.session.rollback()
            raise Conflict("Email is already registered.")

        return user

    def authenticate(self, *, email, password, ip_address=None):
        """
        تسجيل الدخول.

        الرسالة للمستخدم عامة حتى لا نكشف هل الإيميل موجود أم لا.
        """
        email = (email or "").strip().lower()
        user = self.users.find_by_email(email)
        if user is not None:
            # Serialize authentication state changes for this account. The
            # refresh also picks up suspension or lock changes made meanwhile.
            user = self.users.lock_by_id(user.id)
        now = datetime.utcnow()

        if user is None:
            self.users.add_audit(
                user_id=None,
                action="login_failed",
                entity="user",
                ip_address=ip_address,
            )
            db.session.commit()
            raise InvalidCredentials("Invalid credentials or account unavailable.")

        if user.account_status != "active":
            self.users.add_audit(
                user_id=user.id,
                action="login_failed",
                entity="user",
                entity_id=user.id,
                ip_address=ip_address,
            )
            db.session.commit()
            raise InvalidCredentials("Invalid credentials or account unavailable.")

        if user.locked_until and user.locked_until > now:
            self.users.add_audit(
                user_id=user.id,
                action="login_locked",
                entity="user",
                entity_id=user.id,
                ip_address=ip_address,
            )
            db.session.commit()
            raise InvalidCredentials("Invalid credentials or account unavailable.")

        # بعد انتهاء مدة القفل نبدأ عداداً جديداً.
        if user.locked_until and user.locked_until <= now:
            user.locked_until = None
            user.failed_login_attempts = 0

        if not user.check_password(password or ""):
            user.failed_login_attempts += 1

            max_attempts = current_app.config[
                "MAX_FAILED_LOGIN_ATTEMPTS"
            ]

            if user.failed_login_attempts >= max_attempts:
                minutes = current_app.config["LOGIN_LOCK_MINUTES"]
                user.locked_until = now + timedelta(minutes=minutes)

            self.users.add_audit(
                user_id=user.id,
                action="login_failed",
                entity="user",
                entity_id=user.id,
                ip_address=ip_address,
            )

            db.session.commit()
            raise InvalidCredentials("Invalid credentials or account unavailable.")

        # دخول ناجح: نعيد ضبط العداد.
        user.failed_login_attempts = 0
        user.locked_until = None

        self.users.add_audit(
            user_id=user.id,
            action="login_success",
            entity="user",
            entity_id=user.id,
            ip_address=ip_address,
        )

        db.session.commit()
        return user
