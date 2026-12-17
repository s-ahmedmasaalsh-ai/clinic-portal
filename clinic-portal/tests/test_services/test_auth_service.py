import pytest

from src.exceptions import Conflict, InvalidCredentials
from src.extensions import db
from src.models.entities.user import ROLE_PATIENT, User
from src.models.services.auth_service import AuthService


def test_register_patient_hashes_password(app):
    with app.app_context():
        user = AuthService().register_patient(
            name="Test Patient",
            email="patient@example.com",
            password="StrongPassword123!",
        )

        assert user.role == ROLE_PATIENT
        assert user.password_hash != "StrongPassword123!"
        assert user.check_password("StrongPassword123!")


def test_duplicate_email_is_rejected(app):
    with app.app_context():
        service = AuthService()

        service.register_patient(
            name="First",
            email="same@example.com",
            password="StrongPassword123!",
        )

        with pytest.raises(Conflict):
            service.register_patient(
                name="Second",
                email="same@example.com",
                password="StrongPassword123!",
            )


def test_five_failed_attempts_lock_account(app):
    with app.app_context():
        service = AuthService()

        service.register_patient(
            name="Test Patient",
            email="patient@example.com",
            password="StrongPassword123!",
        )

        for _ in range(5):
            with pytest.raises(InvalidCredentials):
                service.authenticate(
                    email="patient@example.com",
                    password="wrong-password",
                )

        user = db.session.execute(
            db.select(User).where(User.email == "patient@example.com")
        ).scalar_one()

        assert user.failed_login_attempts == 5
        assert user.locked_until is not None

        # حتى الباسورد الصحيح يُرفض أثناء مدة القفل.
        with pytest.raises(InvalidCredentials):
            service.authenticate(
                email="patient@example.com",
                password="StrongPassword123!",
            )
