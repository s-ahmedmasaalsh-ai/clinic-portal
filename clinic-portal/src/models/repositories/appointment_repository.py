"""
AppointmentRepository: كل استعلامات SQL الخاصة بموديول الجدولة (FR4–FR7).

لا يعمل commit بنفسه؛ الـ SchedulingService هو الذي يحدد حدود الـ transaction.
"""

from datetime import datetime, time, timedelta

from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from src.extensions import db
from src.models.entities.appointment import (
    MAX_CONSULTATION_MINUTES,
    SLOT_BLOCKING_STATUSES,
    Appointment,
    AppointmentStatus,
    Notification,
    WorkingHours,
)
from src.models.entities.user import (
    ROLE_ADMIN,
    ROLE_DOCTOR,
    Doctor,
    Specialty,
    User,
)
from src.models.repositories.base import BaseRepository


CLOSED_FOLLOW_UP_STATUSES = ("Scheduled", "Completed", "Cancelled", "Closed")


class AppointmentRepository(BaseRepository):
    def __init__(self):
        super().__init__(Appointment)

    # ---------- FR4: Specialties & doctor directory ----------

    def list_active_specialties(self):
        statement = (
            db.select(Specialty)
            .where(Specialty.is_active.is_(True))
            .order_by(Specialty.name.asc())
        )
        return db.session.execute(statement).scalars().all()

    def get_active_specialty(self, specialty_id: int):
        statement = db.select(Specialty).where(
            Specialty.id == specialty_id,
            Specialty.is_active.is_(True),
        )
        return db.session.execute(statement).scalar_one_or_none()

    def list_doctors(self, specialty_id: int | None = None):
        statement = (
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
            .order_by(User.name.asc())
        )
        if specialty_id is not None:
            statement = statement.where(Doctor.specialty_id == specialty_id)
        return db.session.execute(statement).scalars().all()

    def get_active_doctor(self, doctor_id: int):
        statement = (
            db.select(Doctor)
            .join(Doctor.user)
            .join(Doctor.specialty)
            .where(
                Doctor.user_id == doctor_id,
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
        return db.session.execute(statement).scalar_one_or_none()

    def list_active_admin_ids(self):
        statement = db.select(User.id).where(
            User.role == ROLE_ADMIN,
            User.account_status == "active",
        )
        return list(db.session.execute(statement).scalars().all())

    # ---------- Row locks (MySQL InnoDB; no-op on SQLite) ----------

    def lock_patient(self, patient_id: int):
        """يمنع طلبَين متزامنين لنفس المريض من تجاوز فحص التكرار معاً."""
        statement = (
            db.select(User.id)
            .where(User.id == patient_id)
            .with_for_update()
        )
        return db.session.execute(statement).scalar_one_or_none()

    def lock_doctor(self, doctor_id: int):
        """
        قفل صف الدكتور قبل فحص التعارض (G1 / NFR4).

        قفل صفوف المواعيد المتداخلة وحدها لا يحمي من Phantom Insert عندما
        لا يوجد أي موعد سابق؛ قفل صف الدكتور يُسلسل الجدولة لنفس الدكتور.
        """
        statement = (
            db.select(Doctor.user_id)
            .where(Doctor.user_id == doctor_id)
            .with_for_update()
        )
        return db.session.execute(statement).scalar_one_or_none()

    def lock_appointment(self, appointment_id: int):
        statement = (
            db.select(Appointment)
            .where(Appointment.id == appointment_id)
            .with_for_update()
        )
        return db.session.execute(statement).scalar_one_or_none()

    # ---------- Working hours ----------

    def get_working_hours(self, doctor_id: int, weekday: int):
        statement = db.select(WorkingHours).where(
            WorkingHours.doctor_id == doctor_id,
            WorkingHours.weekday == weekday,
        )
        return db.session.execute(statement).scalar_one_or_none()

    def list_working_hours(self, doctor_id: int):
        statement = (
            db.select(WorkingHours)
            .where(WorkingHours.doctor_id == doctor_id)
            .order_by(WorkingHours.weekday.asc())
        )
        return db.session.execute(statement).scalars().all()

    # ---------- FR5 / FR6: Requests & scheduling ----------

    def find_open_request(self, patient_id: int, doctor_id: int):
        statement = (
            db.select(Appointment)
            .where(
                Appointment.patient_id == patient_id,
                Appointment.doctor_id == doctor_id,
                Appointment.status == AppointmentStatus.REQUESTED.value,
            )
            .order_by(Appointment.requested_at.desc())
            .limit(1)
        )
        return db.session.execute(statement).scalar_one_or_none()

    def get_request_with_details(self, appointment_id: int):
        statement = (
            db.select(Appointment)
            .where(Appointment.id == appointment_id)
            .options(
                joinedload(Appointment.patient),
                joinedload(Appointment.doctor).joinedload(Doctor.user),
                joinedload(Appointment.doctor).joinedload(Doctor.specialty),
            )
        )
        return db.session.execute(statement).scalar_one_or_none()

    def list_pending_requests(self):
        statement = (
            db.select(Appointment)
            .where(Appointment.status == AppointmentStatus.REQUESTED.value)
            .options(
                joinedload(Appointment.patient),
                joinedload(Appointment.doctor).joinedload(Doctor.user),
                joinedload(Appointment.doctor).joinedload(Doctor.specialty),
            )
            .order_by(Appointment.requested_at.asc())
        )
        return db.session.execute(statement).scalars().all()

    def list_doctor_window(
        self,
        doctor_id: int,
        start: datetime,
        end: datetime,
        *,
        exclude_id: int | None = None,
        lock: bool = False,
    ):
        """
        المرشحون للتداخل باستخدام الفهرس (doctor_id, scheduled_at).

        نرجع للخلف بمقدار MAX_CONSULTATION_MINUTES لضمان إحضار أي موعد
        بدأ قبل start وما زال مستمراً داخل الفترة، ثم تُحسم قاعدة التداخل
        الدقيقة عبر Appointment.overlaps_interval().
        """
        lower_bound = start - timedelta(minutes=MAX_CONSULTATION_MINUTES)
        statement = (
            db.select(Appointment)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_(SLOT_BLOCKING_STATUSES),
                Appointment.scheduled_at.is_not(None),
                Appointment.scheduled_at >= lower_bound,
                Appointment.scheduled_at < end,
            )
            .order_by(Appointment.scheduled_at.asc())
        )
        if exclude_id is not None:
            statement = statement.where(Appointment.id != exclude_id)
        if lock:
            statement = statement.with_for_update()
        return db.session.execute(statement).scalars().all()

    def list_doctor_day(self, doctor_id: int, day):
        day_start = datetime.combine(day, time.min)
        day_end = day_start + timedelta(days=1)
        statement = (
            db.select(Appointment)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_(SLOT_BLOCKING_STATUSES),
                Appointment.scheduled_at >= day_start,
                Appointment.scheduled_at < day_end,
            )
            .options(joinedload(Appointment.patient))
            .order_by(Appointment.scheduled_at.asc())
        )
        return db.session.execute(statement).scalars().all()

    # ---------- FR7: Patient & doctor appointment lists ----------

    def list_for_patient(self, patient_id: int):
        statement = (
            db.select(Appointment)
            .where(Appointment.patient_id == patient_id)
            .options(
                joinedload(Appointment.doctor).joinedload(Doctor.user),
                joinedload(Appointment.doctor).joinedload(Doctor.specialty),
            )
        )
        return db.session.execute(statement).scalars().all()

    def list_for_doctor(self, doctor_id: int):
        statement = (
            db.select(Appointment)
            .where(Appointment.doctor_id == doctor_id)
            .options(joinedload(Appointment.patient))
        )
        return db.session.execute(statement).scalars().all()

    # ---------- FR10 (admin read-only view of Person 4's follow-ups) ----------

    @staticmethod
    def _follow_up_model():
        for mapper in db.Model.registry.mappers:
            cls = mapper.class_
            if getattr(cls, "__tablename__", None) == "follow_up_requests":
                return cls
        return None

    def list_open_follow_ups(self):
        """
        يعرض طلبات المتابعة المفتوحة التي ينشئها ClinicalService (شخص 4).

        يُرجع قائمة فارغة بأمان إذا لم يُدمج موديل clinical.py بعد، حتى لا
        ينكسر موديول الجدولة قبل دمج باقي الفريق.
        """
        model = self._follow_up_model()
        if model is None:
            return []
        statement = db.select(model).where(
            ~model.status.in_(CLOSED_FOLLOW_UP_STATUSES)
        )
        appointment_rel = getattr(model, "appointment", None)
        if appointment_rel is not None and hasattr(appointment_rel, "property"):
            statement = statement.options(
                joinedload(appointment_rel).joinedload(Appointment.patient),
                joinedload(appointment_rel)
                .joinedload(Appointment.doctor)
                .joinedload(Doctor.user),
            )
        return db.session.execute(statement).scalars().all()

    # ---------- Notifications ----------

    def add_notification(self, *, user_id: int, title: str, body: str):
        notification = Notification(
            user_id=user_id,
            title=title,
            body=body,
            is_read=False,
        )
        db.session.add(notification)
        return notification

    def list_notifications(self, user_id: int, *, unread_only: bool = False):
        statement = (
            db.select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
        )
        if unread_only:
            statement = statement.where(Notification.is_read.is_(False))
        return db.session.execute(statement).scalars().all()

    def count_unread_notifications(self, user_id: int) -> int:
        statement = (
            db.select(func.count(Notification.id))
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        return db.session.execute(statement).scalar_one()

    def get_notification_for_user(self, notification_id: int, user_id: int):
        statement = db.select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        return db.session.execute(statement).scalar_one_or_none()
