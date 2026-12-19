from datetime import datetime

from sqlalchemy.exc import IntegrityError

from src.exceptions import AccessDenied, Conflict, NotFound, ValidationError
from src.extensions import db
from src.models.entities.appointment import Appointment, AppointmentStatus
from src.models.entities.user import (
    ALL_ROLES,
    ROLE_ADMIN,
    ROLE_DOCTOR,
    Doctor,
    User,
)
from src.models.repositories.user_repository import UserRepository
from src.models.services.auth_service import validate_password

MAX_CONSULTATION_MINUTES = 8 * 60
MAX_BIO_LENGTH = 2000
ACCOUNT_STATUSES = ("active", "suspended")


class UserService:
    """
    إدارة الحسابات للأدمن (FR1 و FR2) وتعديل بروفايل الدكتور (FR3).

    الأدمن هو الوحيد اللي ينشئ حسابات الموظفين والدكاترة،
    والمريض بيسجل بنفسه من صفحة التسجيل العادية.
    """

    def __init__(self, repo=None, clock=None):
        self.users = repo or UserRepository()
        self.clock = clock or datetime.now

    def _check_admin(self, admin_id):
        admin = self.users.get_by_id(admin_id)
        if admin is None:
            raise NotFound("Admin account not found.")
        if admin.role != ROLE_ADMIN or admin.account_status != "active":
            raise AccessDenied("Only an active admin can manage accounts.")
        return admin

    @staticmethod
    def _clean_name(name):
        name = (name or "").strip()
        if not name:
            raise ValidationError("Name is required.")
        return name

    @staticmethod
    def _clean_email(email):
        email = (email or "").strip().lower()
        if not email:
            raise ValidationError("Email is required.")
        return email

    def _email_taken(self, email, user_id=None):
        other = self.users.find_by_email(email)
        return other is not None and other.id != user_id

    def _check_specialty(self, specialty_id):
        specialty = self.users.get_specialty(specialty_id)
        if specialty is None or not specialty.is_active:
            raise ValidationError("Choose an active specialty for the doctor.")
        return specialty

    @staticmethod
    def _check_minutes(minutes):
        if minutes is None:
            return 30
        if type(minutes) is not int or not 1 <= minutes <= MAX_CONSULTATION_MINUTES:
            raise ValidationError(
                f"Consultation length must be between 1 and {MAX_CONSULTATION_MINUTES} minutes."
            )
        return minutes

    @staticmethod
    def _check_room(clinic_room):
        clinic_room = (clinic_room or "").strip()
        if len(clinic_room) > 20:
            raise ValidationError("Clinic room must be at most 20 characters.")
        return clinic_room or None

    @staticmethod
    def _check_status(account_status):
        if account_status not in ACCOUNT_STATUSES:
            raise ValidationError("Account status must be active or suspended.")
        return account_status

    def get_account(self, user_id):
        user = self.users.get_by_id(user_id)
        if user is None:
            raise NotFound("Account not found.")
        return user

    def list_accounts(self, role=None):
        if role and role not in ALL_ROLES:
            raise ValidationError("Unknown role.")
        return self.users.list_accounts(role)

    def specialty_choices(self):
        choices = [(0, "Choose a specialty")]
        for specialty in self.users.list_specialties():
            if specialty.is_active:
                choices.append((specialty.id, specialty.name))
        return choices

    def create_account(
        self,
        *,
        admin_id,
        name,
        email,
        password,
        role,
        phone=None,
        specialty_id=None,
        clinic_room=None,
        consultation_minutes=None,
    ):
        admin = self._check_admin(admin_id)
        name = self._clean_name(name)
        email = self._clean_email(email)

        if role not in ALL_ROLES:
            raise ValidationError("Choose a valid role for the new account.")

        validate_password(password)

        if self._email_taken(email):
            raise Conflict("Email is already registered.")

        specialty = None
        if role == ROLE_DOCTOR:
            specialty = self._check_specialty(specialty_id)
            consultation_minutes = self._check_minutes(consultation_minutes)
            clinic_room = self._check_room(clinic_room)

        user = User(
            name=name,
            email=email,
            role=role,
            phone=(phone or "").strip() or None,
            account_status="active",
            failed_login_attempts=0,
        )
        user.set_password(password)
        self.users.add(user)

        try:
            db.session.flush()

            if role == ROLE_DOCTOR:
                db.session.add(
                    Doctor(
                        user_id=user.id,
                        specialty_id=specialty.id,
                        clinic_room=clinic_room,
                        consultation_minutes=consultation_minutes,
                    )
                )

            self.users.add_audit(
                user_id=admin.id,
                action="account_created",
                entity="user",
                entity_id=user.id,
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise Conflict("Email is already registered.")

        return user

    def update_account(
        self,
        *,
        user_id,
        admin_id,
        name,
        email,
        phone,
        account_status,
        specialty_id=None,
        clinic_room=None,
        consultation_minutes=None,
    ):
        admin = self._check_admin(admin_id)
        user = self.get_account(user_id)

        name = self._clean_name(name)
        email = self._clean_email(email)
        account_status = self._check_status(account_status)

        if self._email_taken(email, user_id=user.id):
            raise Conflict("Email is already registered.")

        if (
            user.role == ROLE_ADMIN
            and user.account_status == "active"
            and account_status != "active"
            and self.users.count_active_admins() <= 1
        ):
            raise ValidationError("The last active admin cannot be suspended.")

        doctor = None
        if user.role == ROLE_DOCTOR:
            doctor = user.doctor_profile
            if doctor is None:
                raise ValidationError("This doctor account has no doctor profile.")
            specialty = self._check_specialty(specialty_id)
            clinic_room = self._check_room(clinic_room)
            consultation_minutes = self._check_minutes(consultation_minutes)

        user.name = name
        user.email = email
        user.phone = (phone or "").strip() or None
        user.account_status = account_status

        if doctor is not None:
            doctor.specialty_id = specialty.id
            doctor.clinic_room = clinic_room
            doctor.consultation_minutes = consultation_minutes

        self.users.add_audit(
            user_id=admin.id,
            action="account_updated",
            entity="user",
            entity_id=user.id,
        )

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise Conflict("Email is already registered.")

        return user

    def _open_appointments(self, doctor_id):
        statement = db.select(db.func.count(Appointment.id)).where(
            Appointment.doctor_id == doctor_id,
            Appointment.status.in_(
                (
                    AppointmentStatus.REQUESTED,
                    AppointmentStatus.CONFIRMED,
                    AppointmentStatus.RESCHEDULED,
                )
            ),
            Appointment.scheduled_at.is_(None)
            | (Appointment.scheduled_at >= self.clock()),
        )
        return db.session.execute(statement).scalar_one()

    def delete_account(self, *, user_id, admin_id):
        admin = self._check_admin(admin_id)
        user = self.get_account(user_id)

        if user.id == admin.id:
            raise ValidationError("You cannot delete your own account.")

        if (
            user.role == ROLE_ADMIN
            and user.account_status == "active"
            and self.users.count_active_admins() <= 1
        ):
            raise ValidationError("The last active admin cannot be deleted.")

        if user.role == ROLE_DOCTOR:
            pending = self._open_appointments(user.id)
            if pending:
                raise ValidationError(
                    f"This doctor still has {pending} open or upcoming "
                    "appointment(s). Cancel or reschedule them before deleting "
                    "the account."
                )

        if user.doctor_profile is not None:
            db.session.delete(user.doctor_profile)
            db.session.flush()

        db.session.delete(user)
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            raise ValidationError(
                "This account is linked to clinic records (appointments, reports, "
                "prescriptions, or requests), so it cannot be deleted. Suspend it "
                "instead."
            )

        self.users.add_audit(
            user_id=admin.id,
            action="account_deleted",
            entity="user",
            entity_id=user_id,
        )
        db.session.commit()
        return user_id

    def get_doctor_profile(self, doctor_id):
        user = self.users.get_by_id(doctor_id)
        if user is None or user.role != ROLE_DOCTOR or user.doctor_profile is None:
            raise NotFound("Doctor profile not found.")
        return user

    def update_doctor_profile(self, *, doctor_id, name, phone, bio, specialty_id):
        user = self.get_doctor_profile(doctor_id)
        name = self._clean_name(name)

        bio = (bio or "").strip()
        if len(bio) > MAX_BIO_LENGTH:
            raise ValidationError(
                f"Bio must be at most {MAX_BIO_LENGTH} characters."
            )

        user.name = name
        user.phone = (phone or "").strip() or None
        user.doctor_profile.bio = bio or None
        user.doctor_profile.specialty_id = self._check_specialty(specialty_id).id

        self.users.add_audit(
            user_id=user.id,
            action="doctor_profile_updated",
            entity="user",
            entity_id=user.id,
        )
        db.session.commit()
        return user
