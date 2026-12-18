from datetime import datetime, time, timedelta

from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from src.extensions import db
from src.models.entities.appointment import (
    BUSY_STATUSES,
    MAX_SLOT_MINUTES,
    Appointment,
    AppointmentStatus,
    Notification,
    WorkingHours,
)
from src.models.entities.user import ROLE_ADMIN, ROLE_DOCTOR, Doctor, Specialty, User
from src.models.repositories.base import BaseRepository

DONE_FOLLOW_UP_STATUSES = ("Scheduled", "Completed", "Cancelled", "Closed")


class AppointmentRepository(BaseRepository):
    def __init__(self):
        super().__init__(Appointment)

    def list_active_specialties(self):
        stmt = (
            db.select(Specialty)
            .where(Specialty.is_active.is_(True))
            .order_by(Specialty.name)
        )
        return db.session.execute(stmt).scalars().all()

    def get_active_specialty(self, specialty_id):
        stmt = db.select(Specialty).where(
            Specialty.id == specialty_id, Specialty.is_active.is_(True)
        )
        return db.session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def _active_doctors_query():
        return (
            db.select(Doctor)
            .join(Doctor.user)
            .join(Doctor.specialty)
            .where(
                User.role == ROLE_DOCTOR,
                User.account_status == "active",
                Specialty.is_active.is_(True),
            )
            .options(
                joinedload(Doctor.user),
                joinedload(Doctor.specialty),
                selectinload(Doctor.working_hours),
                selectinload(Doctor.appointments),
            )
        )

    def list_doctors(self, specialty_id=None):
        stmt = self._active_doctors_query().order_by(User.name)
        if specialty_id is not None:
            stmt = stmt.where(Doctor.specialty_id == specialty_id)
        return db.session.execute(stmt).scalars().all()

    def get_active_doctor(self, doctor_id):
        stmt = self._active_doctors_query().where(Doctor.user_id == doctor_id)
        return db.session.execute(stmt).scalar_one_or_none()

    def list_active_admin_ids(self):
        stmt = db.select(User.id).where(
            User.role == ROLE_ADMIN, User.account_status == "active"
        )
        return list(db.session.execute(stmt).scalars().all())

    @staticmethod
    def _is_sqlite():
        return db.session.get_bind().dialect.name == "sqlite"

    def lock_doctor(self, doctor_id):
        if self._is_sqlite():
            db.session.execute(
                db.update(Doctor)
                .where(Doctor.user_id == doctor_id)
                .values(specialty_id=Doctor.specialty_id)
            )
        else:
            # Use an explicit SELECT: Session.get() may return an
            # identity-mapped object without emitting FOR UPDATE.
            statement = (
                db.select(Doctor)
                .where(Doctor.user_id == doctor_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            return db.session.execute(statement).scalar_one_or_none()

    def lock_patient(self, patient_id):
        if self._is_sqlite():
            db.session.execute(
                db.update(User)
                .where(User.id == patient_id)
                .values(failed_login_attempts=User.failed_login_attempts)
            )
        else:
            # The patient may already have been loaded by _check_patient().
            # An explicit SELECT guarantees that the row lock is acquired.
            statement = (
                db.select(User)
                .where(User.id == patient_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            return db.session.execute(statement).scalar_one_or_none()

    def get_working_hours(self, doctor_id, weekday):
        stmt = db.select(WorkingHours).where(
            WorkingHours.doctor_id == doctor_id,
            WorkingHours.weekday == weekday,
        )
        return db.session.execute(stmt).scalar_one_or_none()

    def find_open_request(self, patient_id, doctor_id):
        stmt = (
            db.select(Appointment)
            .where(
                Appointment.patient_id == patient_id,
                Appointment.doctor_id == doctor_id,
                Appointment.status == AppointmentStatus.REQUESTED,
            )
            .order_by(Appointment.requested_at.desc())
            .limit(1)
        )
        return db.session.execute(stmt).scalar_one_or_none()

    def list_pending_requests(self):
        stmt = (
            db.select(Appointment)
            .where(Appointment.status == AppointmentStatus.REQUESTED)
            .options(
                joinedload(Appointment.patient),
                joinedload(Appointment.doctor).joinedload(Doctor.user),
                joinedload(Appointment.doctor).joinedload(Doctor.specialty),
            )
            .order_by(Appointment.requested_at)
        )
        return db.session.execute(stmt).scalars().all()

    def list_scheduled_appointments(self):
        stmt = (
            db.select(Appointment)
            .where(
                Appointment.status.in_(
                    (AppointmentStatus.CONFIRMED, AppointmentStatus.RESCHEDULED)
                ),
                Appointment.scheduled_at.is_not(None),
            )
            .options(
                joinedload(Appointment.patient),
                joinedload(Appointment.doctor).joinedload(Doctor.user),
            )
            .order_by(Appointment.scheduled_at)
        )
        return db.session.execute(stmt).scalars().all()

    def find_overlapping_candidates(self, doctor_id, start, end, exclude_id=None):
        stmt = (
            db.select(Appointment)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_(BUSY_STATUSES),
                Appointment.scheduled_at >= start - timedelta(minutes=MAX_SLOT_MINUTES),
                Appointment.scheduled_at < end,
            )
            .order_by(Appointment.scheduled_at)
        )
        if exclude_id is not None:
            stmt = stmt.where(Appointment.id != exclude_id)
        return db.session.execute(stmt).scalars().all()

    def list_doctor_day(self, doctor_id, day):
        day_start = datetime.combine(day, time.min)
        stmt = (
            db.select(Appointment)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_(BUSY_STATUSES),
                Appointment.scheduled_at >= day_start,
                Appointment.scheduled_at < day_start + timedelta(days=1),
            )
            .options(joinedload(Appointment.patient))
            .order_by(Appointment.scheduled_at)
        )
        return db.session.execute(stmt).scalars().all()

    def list_for_patient(self, patient_id):
        stmt = (
            db.select(Appointment)
            .where(Appointment.patient_id == patient_id)
            .options(
                joinedload(Appointment.doctor).joinedload(Doctor.user),
                joinedload(Appointment.doctor).joinedload(Doctor.specialty),
            )
        )
        return db.session.execute(stmt).scalars().all()

    def list_for_doctor(self, doctor_id):
        stmt = (
            db.select(Appointment)
            .where(Appointment.doctor_id == doctor_id)
            .options(joinedload(Appointment.patient))
        )
        return db.session.execute(stmt).scalars().all()

    def list_open_follow_ups(self):
        try:
            from src.models.entities.clinical import FollowUpRequest
        except ImportError:
            return []

        stmt = db.select(FollowUpRequest).where(
            ~FollowUpRequest.status.in_(DONE_FOLLOW_UP_STATUSES)
        )
        if hasattr(FollowUpRequest, "appointment"):
            stmt = stmt.options(
                joinedload(FollowUpRequest.appointment).joinedload(Appointment.patient),
                joinedload(FollowUpRequest.appointment)
                .joinedload(Appointment.doctor)
                .joinedload(Doctor.user),
            )
        return db.session.execute(stmt).scalars().all()

    def add_notification(self, user_id, title, body):
        note = Notification.build(user_id=user_id, title=title, body=body)
        db.session.add(note)
        return note

    def list_notifications(self, user_id, unread_only=False):
        stmt = (
            db.select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
        )
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        return db.session.execute(stmt).scalars().all()

    def count_unread(self, user_id):
        stmt = db.select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
        return db.session.execute(stmt).scalar_one()

    def get_notification(self, notification_id, user_id):
        stmt = db.select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        return db.session.execute(stmt).scalar_one_or_none()
