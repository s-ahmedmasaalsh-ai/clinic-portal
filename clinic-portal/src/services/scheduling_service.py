"""
SchedulingService: قواعد العمل للحجز والجدولة ومنع التعارض (FR4–FR7 + عرض FR10).

يطابق SDD Figures 4.3 و4.4:
- get_doctors(specialty_id)
- create_request(patient_id, doctor_id, reason)
- schedule(request_id, scheduled_at, admin_id)

كل الاستعلامات تمر عبر AppointmentRepository، وكل commit/rollback يحدث هنا فقط.
"""

import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError, OperationalError

from src.exceptions import (
    AccessDenied,
    ApplicationError,
    Conflict,
    DuplicateRequest,
    IllegalTransition,
    NotFound,
    SlotConflict,
    ValidationError,
)
from src.extensions import db
from src.models.entities.appointment import (
    MAX_CONSULTATION_MINUTES,
    Appointment,
    AppointmentStatus,
)
from src.models.entities.user import (
    ROLE_ADMIN,
    ROLE_DOCTOR,
    ROLE_PATIENT,
    Doctor,
)
from src.models.repositories.appointment_repository import AppointmentRepository
from src.models.repositories.user_repository import UserRepository


# التطبيق monolith بعملية واحدة في التطوير (SDD 3.2). هذا القفل المحلي يُسلسل
# خيوط العملية الواحدة على SQLite (الذي يتجاهل FOR UPDATE)، بينما قفل صف الدكتور
# في قاعدة البيانات يحمي MySQL حتى مع أكثر من worker.
_MUTEXES_GUARD = threading.Lock()
_PATIENT_MUTEXES: dict[int, threading.RLock] = {}
_DOCTOR_MUTEXES: dict[int, threading.RLock] = {}


@contextmanager
def _entity_mutex(registry: dict[int, threading.RLock], entity_id: int):
    with _MUTEXES_GUARD:
        mutex = registry.setdefault(entity_id, threading.RLock())
    with mutex:
        yield


def _format_slot(value: datetime) -> str:
    return value.strftime("%Y-%m-%d at %H:%M")


class SchedulingService:
    def __init__(self, repository=None, users=None, clock=None):
        self.appointments = repository or AppointmentRepository()
        self.users = users or UserRepository()
        self._clock = clock or datetime.utcnow

    def _now(self) -> datetime:
        return self._clock()

    @staticmethod
    def _rollback_and_raise(error: Exception):
        db.session.rollback()
        raise error

    @staticmethod
    def _handle_integrity_error(exc: IntegrityError):
        db.session.rollback()
        raise Conflict("Scheduling data conflict. Please retry.") from exc

    @staticmethod
    def _handle_operational_error(exc: OperationalError):
        db.session.rollback()
        if "lock" in str(exc).lower():
            raise Conflict(
                "The schedule is being updated concurrently. Please try again."
            ) from exc
        raise exc

    # ---------- Shared authorization / existence checks ----------

    def _require_patient(self, patient_id: int):
        patient = self.users.get_by_id(patient_id)
        if patient is None:
            raise NotFound("Patient not found.")
        if patient.role != ROLE_PATIENT:
            raise AccessDenied("Only a patient can perform this action.")
        if patient.account_status != "active":
            raise ValidationError("Patient account is not active.")
        return patient

    def _require_doctor(self, doctor_id: int):
        doctor = self.appointments.get_active_doctor(doctor_id)
        if doctor is None:
            raise NotFound("Doctor not found or unavailable.")
        return doctor

    def _require_admin(self, admin_id: int):
        admin = self.users.get_by_id(admin_id)
        if admin is None:
            raise NotFound("Admin account not found.")
        if admin.role != ROLE_ADMIN:
            raise AccessDenied("Only an admin can perform this action.")
        if admin.account_status != "active":
            raise AccessDenied("Admin account is not active.")
        return admin

    # ---------- FR4: Browse specialties & doctors ----------

    def get_specialties(self):
        return self.appointments.list_active_specialties()

    def get_doctors(self, specialty_id: int | None = None):
        """UC4: التخصصات والدكاترة النشطون فقط؛ التخصص غير الموجود يرفع NotFound."""
        if specialty_id is not None:
            specialty = self.appointments.get_active_specialty(specialty_id)
            if specialty is None:
                raise NotFound("Specialty not found or inactive.")
        return self.appointments.list_doctors(specialty_id)

    def get_directory(self, specialty_id: int | None = None, *, horizon_days: int = 14):
        """يجهز بيانات شاشة الحجز بما فيها أقرب يوم متاح لكل دكتور (WF-2)."""
        specialties = self.get_specialties()
        selected = (
            self.appointments.get_active_specialty(specialty_id)
            if specialty_id is not None
            else None
        )
        if specialty_id is not None and selected is None:
            raise NotFound("Specialty not found or inactive.")

        doctors = self.appointments.list_doctors(specialty_id)
        now = self._now()
        today = now.date()
        next_available = {}
        for doctor in doctors:
            found_day = None
            for offset in range(horizon_days + 1):
                day = today + timedelta(days=offset)
                if doctor.available_slots(day, now=now):
                    found_day = day
                    break
            next_available[doctor.user_id] = found_day

        return {
            "specialties": specialties,
            "selected_specialty": selected,
            "doctors": doctors,
            "next_available": next_available,
        }

    # ---------- FR5: Submit appointment request ----------

    def create_request(self, *, patient_id: int, doctor_id: int, reason: str | None = None):
        """
        UC5: يحفظ الطلب بحالة Requested بدون موعد، يرفض الطلب المفتوح المكرر،
        وينشئ إشعارات الأدمن والدكتور في نفس الـ transaction.
        """
        cleaned_reason = (reason or "").strip() or None
        if cleaned_reason and len(cleaned_reason) > 500:
            raise ValidationError("Reason must be at most 500 characters.")

        with _entity_mutex(_PATIENT_MUTEXES, patient_id):
            try:
                patient = self._require_patient(patient_id)
                self.appointments.lock_patient(patient_id)
                doctor = self._require_doctor(doctor_id)

                existing = self.appointments.find_open_request(patient_id, doctor_id)
                if existing is not None:
                    existing_id = existing.id
                    raise DuplicateRequest(
                        f"You already have a pending request (#{existing_id}) "
                        "with this doctor.",
                        existing_id=existing_id,
                    )

                appointment = Appointment(
                    patient_id=patient.id,
                    doctor_id=doctor.user_id,
                    status=AppointmentStatus.REQUESTED.value,
                    reason=cleaned_reason,
                )
                self.appointments.add(appointment)
                db.session.flush()

                doctor_name = doctor.user.name
                for admin_id in self.appointments.list_active_admin_ids():
                    self.appointments.add_notification(
                        user_id=admin_id,
                        title="New appointment request",
                        body=(
                            f"{patient.name} requested an appointment with "
                            f"Dr. {doctor_name} (request #{appointment.id})."
                        ),
                    )

                self.appointments.add_notification(
                    user_id=doctor.user_id,
                    title="New appointment request",
                    body=(
                        f"{patient.name} requested an appointment with you "
                        f"(request #{appointment.id})."
                    ),
                )

                self.users.add_audit(
                    user_id=patient.id,
                    action="appointment_requested",
                    entity="appointment",
                    entity_id=appointment.id,
                )
                db.session.commit()
                return appointment
            except ApplicationError as exc:
                self._rollback_and_raise(exc)
            except IntegrityError as exc:
                self._handle_integrity_error(exc)
            except OperationalError as exc:
                self._handle_operational_error(exc)

    # Alias وصفي للقراءة في بقية الموديولات.
    request_appointment = create_request

    # ---------- FR6: Admin queue, working hours & conflict-safe scheduling ----------

    def get_pending_requests(self):
        return self.appointments.list_pending_requests()

    def get_open_follow_ups(self):
        """طلبات المتابعة المنشأة من تقارير الشخص الرابع (FR10) لعرضها على الأدمن."""
        return self.appointments.list_open_follow_ups()

    def available_slots(self, doctor_id: int, day: date):
        if isinstance(day, datetime):
            day = day.date()
        if not isinstance(day, date):
            raise ValidationError("A valid calendar date is required.")
        doctor = self._require_doctor(doctor_id)
        return doctor.available_slots(day, now=self._now())

    def get_doctor_day_view(self, doctor_id: int, day: date):
        if isinstance(day, datetime):
            day = day.date()
        if not isinstance(day, date):
            raise ValidationError("A valid calendar date is required.")
        doctor = self._require_doctor(doctor_id)
        return {
            "doctor": doctor,
            "day": day,
            "working_hours": self.appointments.get_working_hours(
                doctor_id, day.weekday()
            ),
            "appointments": self.appointments.list_doctor_day(doctor_id, day),
            "available_slots": doctor.available_slots(day, now=self._now()),
        }

    @staticmethod
    def _normalize_scheduled_at(scheduled_at) -> datetime:
        if not isinstance(scheduled_at, datetime):
            raise ValidationError("A valid date and time is required.")
        if scheduled_at.tzinfo is not None:
            scheduled_at = scheduled_at.astimezone(timezone.utc).replace(tzinfo=None)
        # MySQL DATETIME الافتراضي بدون أجزاء الثانية؛ نوحّد الدقة قبل الفحص والحفظ.
        return scheduled_at.replace(second=0, microsecond=0)

    def schedule(self, *, request_id: int, scheduled_at: datetime, admin_id: int):
        """
        UC6 / G1 / NFR4: يضع الطلب على جدول الدكتور بدون موافقة الدكتور.

        داخل transaction واحدة وبعد قفل صف الدكتور:
        1) إعادة فحص أن الطلب ما زال Requested.
        2) التأكد أن الفترة كاملة داخل ساعات عمل الدكتور وليست في الماضي.
        3) رفض أي تداخل مع موعد مؤكد آخر (SlotConflict).
        4) تأكيد الموعد وإشعار المريض والدكتور وتسجيل الـ audit.
        """
        slot_start = self._normalize_scheduled_at(scheduled_at)
        if slot_start < self._now():
            raise ValidationError("Cannot schedule an appointment in the past.")

        # نقرأ doctor_id أولاً لمعرفة أي قفل دكتور نأخذ (ترتيب الأقفال ثابت).
        initial = self.appointments.get_by_id(request_id)
        if initial is None:
            raise NotFound("Appointment request not found.")
        doctor_id = initial.doctor_id

        with _entity_mutex(_DOCTOR_MUTEXES, doctor_id):
            try:
                admin = self._require_admin(admin_id)
                self.appointments.lock_doctor(doctor_id)
                appointment = self.appointments.lock_appointment(request_id)
                if appointment is None:
                    raise NotFound("Appointment request not found.")

                if appointment.status != AppointmentStatus.REQUESTED.value:
                    current_status = appointment.status
                    raise IllegalTransition(
                        f"Only Requested appointments can be scheduled "
                        f"(current status: {current_status})."
                    )

                doctor = self._require_doctor(doctor_id)
                duration = doctor.consultation_minutes or 30
                if not 1 <= duration <= MAX_CONSULTATION_MINUTES:
                    raise ValidationError("Invalid doctor consultation duration.")
                slot_end = slot_start + timedelta(minutes=duration)

                shift = self.appointments.get_working_hours(
                    doctor_id, slot_start.weekday()
                )
                if shift is None or not shift.contains_slot(slot_start, slot_end):
                    raise ValidationError(
                        f"The selected time is outside Dr. {doctor.user.name}'s "
                        "working hours."
                    )

                candidates = self.appointments.list_doctor_window(
                    doctor_id,
                    slot_start,
                    slot_end,
                    exclude_id=appointment.id,
                    lock=True,
                )
                if any(
                    candidate.overlaps_interval(slot_start, slot_end)
                    for candidate in candidates
                ):
                    raise SlotConflict(
                        f"Time already booked for Dr. {doctor.user.name} at "
                        f"{_format_slot(slot_start)}. Please choose another slot."
                    )

                appointment.confirm(
                    scheduled_at=slot_start,
                    admin_id=admin.id,
                    duration_minutes=duration,
                )

                patient = appointment.patient or self.users.get_by_id(
                    appointment.patient_id
                )
                when_text = _format_slot(slot_start)
                self.appointments.add_notification(
                    user_id=appointment.patient_id,
                    title="Appointment confirmed",
                    body=(
                        f"Your appointment with Dr. {doctor.user.name} on "
                        f"{when_text} is confirmed (#{appointment.id})."
                    ),
                )
                self.appointments.add_notification(
                    user_id=doctor.user_id,
                    title="Appointment scheduled",
                    body=(
                        f"{patient.name} is scheduled with you on {when_text} "
                        f"(appointment #{appointment.id})."
                    ),
                )
                self.users.add_audit(
                    user_id=admin.id,
                    action="appointment_scheduled",
                    entity="appointment",
                    entity_id=appointment.id,
                )
                db.session.commit()
                return appointment
            except ApplicationError as exc:
                self._rollback_and_raise(exc)
            except IntegrityError as exc:
                self._handle_integrity_error(exc)
            except OperationalError as exc:
                self._handle_operational_error(exc)

    schedule_appointment = schedule

    # ---------- FR7: View appointments (sorted & partitioned in Model layer) ----------

    @staticmethod
    def partition_appointments(appointments, *, now: datetime | None = None):
        now = now or datetime.utcnow()
        pending = []
        upcoming = []
        past = []
        for appt in appointments:
            if appt.status == AppointmentStatus.REQUESTED.value:
                pending.append(appt)
            elif (
                appt.scheduled_at is not None
                and appt.scheduled_at >= now
                and appt.status != AppointmentStatus.CANCELLED.value
            ):
                upcoming.append(appt)
            else:
                past.append(appt)

        pending.sort(key=lambda a: (a.requested_at or now, a.id))
        upcoming.sort(key=lambda a: (a.scheduled_at, a.id))
        past.sort(
            key=lambda a: (
                a.scheduled_at or datetime.min,
                a.requested_at or datetime.min,
                a.id,
            ),
            reverse=True,
        )
        return {
            "all": pending + upcoming + past,
            "pending": pending,
            "upcoming": upcoming,
            "past": past,
        }

    def get_patient_appointments(self, patient_id: int):
        self._require_patient(patient_id)
        records = self.appointments.list_for_patient(patient_id)
        return self.partition_appointments(records, now=self._now())

    def get_doctor_appointments(self, doctor_id: int):
        user = self.users.get_by_id(doctor_id)
        if user is None or user.role != ROLE_DOCTOR:
            raise NotFound("Doctor account not found.")
        if db.session.get(Doctor, doctor_id) is None:
            raise NotFound("Doctor profile not found.")
        records = self.appointments.list_for_doctor(doctor_id)
        return self.partition_appointments(records, now=self._now())

    # ---------- Notifications ----------

    def list_notifications(self, user_id: int, *, unread_only: bool = False):
        return self.appointments.list_notifications(
            user_id, unread_only=unread_only
        )

    def unread_count(self, user_id: int) -> int:
        return self.appointments.count_unread_notifications(user_id)

    def mark_notification_read(self, *, user_id: int, notification_id: int):
        notification = self.appointments.get_notification_for_user(
            notification_id, user_id
        )
        if notification is None:
            raise NotFound("Notification not found.")
        notification.mark_read()
        db.session.commit()
        return notification

    def mark_all_notifications_read(self, *, user_id: int) -> int:
        unread = self.appointments.list_notifications(user_id, unread_only=True)
        for notification in unread:
            notification.mark_read()
        db.session.commit()
        return len(unread)
