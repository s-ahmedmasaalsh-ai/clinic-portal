from datetime import date, datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError, OperationalError

from src.exceptions import (
    AccessDenied,
    Conflict,
    DuplicateRequest,
    IllegalTransition,
    NotFound,
    SlotConflict,
    ValidationError,
)
from src.extensions import db
from src.models.entities.appointment import (
    MAX_SLOT_MINUTES,
    Appointment,
    AppointmentStatus,
)
from src.models.entities.user import ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT, Doctor
from src.models.repositories.appointment_repository import AppointmentRepository
from src.models.repositories.user_repository import UserRepository


class SchedulingService:
    """قواعد الحجز والجدولة. الـ controller ينادي الميثودز دي وكل commit/rollback هنا."""

    def __init__(self, repo=None, clock=None):
        self.repo = repo or AppointmentRepository()
        self.users = UserRepository()
        # clock عشان نقدر نثبت الوقت في الاختبارات
        self.clock = clock or datetime.utcnow

    # ---------- فحوصات مشتركة ----------

    def _check_patient(self, patient_id):
        patient = self.users.get_by_id(patient_id)
        if patient is None:
            raise NotFound("Patient not found.")
        if patient.role != ROLE_PATIENT:
            raise AccessDenied("Only a patient can perform this action.")
        if patient.account_status != "active":
            raise ValidationError("Patient account is not active.")
        return patient

    def _check_doctor(self, doctor_id):
        doctor = self.repo.get_active_doctor(doctor_id)
        if doctor is None:
            raise NotFound("Doctor not found or unavailable.")
        return doctor

    def _check_admin(self, admin_id):
        admin = self.users.get_by_id(admin_id)
        if admin is None:
            raise NotFound("Admin account not found.")
        if admin.role != ROLE_ADMIN or admin.account_status != "active":
            raise AccessDenied("Only an active admin can perform this action.")
        return admin

    # ---------- FR4: عرض التخصصات والدكاترة ----------

    def get_specialties(self):
        return self.repo.list_active_specialties()

    def get_doctors(self, specialty_id=None):
        if specialty_id is not None and self.repo.get_active_specialty(specialty_id) is None:
            raise NotFound("Specialty not found or inactive.")
        return self.repo.list_doctors(specialty_id)

    def get_directory(self, specialty_id=None):
        """بيجهز كل بيانات صفحة الحجز بما فيها أقرب يوم فاضي لكل دكتور."""
        selected = None
        if specialty_id is not None:
            selected = self.repo.get_active_specialty(specialty_id)
            if selected is None:
                raise NotFound("Specialty not found or inactive.")

        doctors = self.repo.list_doctors(specialty_id)
        now = self.clock()
        next_available = {}
        for doctor in doctors:
            next_available[doctor.user_id] = None
            # ندور في أول 14 يوم جايين
            for offset in range(15):
                day = now.date() + timedelta(days=offset)
                if doctor.available_slots(day, now=now):
                    next_available[doctor.user_id] = day
                    break

        return {
            "specialties": self.get_specialties(),
            "selected_specialty": selected,
            "doctors": doctors,
            "next_available": next_available,
        }

    # ---------- FR5: المريض يبعت طلب حجز ----------

    def create_request(self, *, patient_id, doctor_id, reason=None):
        reason = (reason or "").strip() or None
        if reason and len(reason) > 500:
            raise ValidationError("Reason must be at most 500 characters.")

        try:
            patient = self._check_patient(patient_id)
            # نقفل صف المريض عشان لو بعت الطلب مرتين في نفس اللحظة مايتسجلوش
            self.repo.lock_patient(patient_id)
            doctor = self._check_doctor(doctor_id)

            existing = self.repo.find_open_request(patient_id, doctor_id)
            if existing is not None:
                raise DuplicateRequest(
                    f"You already have a pending request (#{existing.id}) with this doctor.",
                    existing_id=existing.id,
                )

            appt = Appointment(
                patient_id=patient.id,
                doctor_id=doctor.user_id,
                reason=reason,
                status=AppointmentStatus.REQUESTED,
            )
            self.repo.add(appt)
            db.session.flush()  # عشان ناخد رقم الطلب قبل الإشعارات

            for admin_id in self.repo.list_active_admin_ids():
                self.repo.add_notification(
                    admin_id,
                    "New appointment request",
                    f"{patient.name} requested an appointment with Dr. {doctor.user.name} (request #{appt.id}).",
                )
            self.repo.add_notification(
                doctor.user_id,
                "New appointment request",
                f"{patient.name} requested an appointment with you (request #{appt.id}).",
            )
            self.users.add_audit(
                user_id=patient.id, action="appointment_requested", entity="appointment", entity_id=appt.id
            )
            db.session.commit()
            return appt
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict("The request could not be saved. Please try again.") from exc
        except Exception:
            db.session.rollback()
            raise

    # ---------- FR6: الأدمن يحدد الميعاد ويمنع التعارض ----------

    def get_pending_requests(self):
        return self.repo.list_pending_requests()

    def get_open_follow_ups(self):
        return self.repo.list_open_follow_ups()

    def available_slots(self, doctor_id, day):
        if isinstance(day, datetime):
            day = day.date()
        if not isinstance(day, date):
            raise ValidationError("A valid calendar date is required.")
        doctor = self._check_doctor(doctor_id)
        return doctor.available_slots(day, now=self.clock())

    def get_doctor_day_view(self, doctor_id, day):
        if isinstance(day, datetime):
            day = day.date()
        if not isinstance(day, date):
            raise ValidationError("A valid calendar date is required.")
        doctor = self._check_doctor(doctor_id)
        return {
            "doctor": doctor,
            "day": day,
            "working_hours": self.repo.get_working_hours(doctor_id, day.weekday()),
            "appointments": self.repo.list_doctor_day(doctor_id, day),
            "available_slots": doctor.available_slots(day, now=self.clock()),
        }

    @staticmethod
    def _clean_datetime(value):
        if not isinstance(value, datetime):
            raise ValidationError("A valid date and time is required.")
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        # بنشيل الثواني عشان MySQL DATETIME مبيخزنش أجزاء الثانية
        return value.replace(second=0, microsecond=0)

    def schedule(self, *, request_id, scheduled_at, admin_id):
        start = self._clean_datetime(scheduled_at)
        if start < self.clock():
            raise ValidationError("Cannot schedule an appointment in the past.")

        try:
            admin = self._check_admin(admin_id)
            appt = self.repo.get_by_id(request_id)
            if appt is None:
                raise NotFound("Appointment request not found.")

            # قفل صف الدكتور أولاً: يمنع اتنين أدمن يحجزوا نفس المعاد في نفس اللحظة
            # حتى لو لسه مفيش مواعيد متسجلة للدكتور ده.
            self.repo.lock_doctor(appt.doctor_id)
            appt = db.session.get(Appointment, request_id, with_for_update=True)

            if appt.status != AppointmentStatus.REQUESTED:
                raise IllegalTransition(
                    f"Only Requested appointments can be scheduled (current status: {appt.status})."
                )

            doctor = self._check_doctor(appt.doctor_id)
            duration = doctor.consultation_minutes or 30
            if not 1 <= duration <= MAX_SLOT_MINUTES:
                raise ValidationError("Invalid doctor consultation duration.")
            end = start + timedelta(minutes=duration)

            # 1) لازم يكون جوه الدوام
            shift = self.repo.get_working_hours(doctor.user_id, start.weekday())
            if shift is None or not shift.contains_slot(start, end):
                raise ValidationError(
                    f"The selected time is outside Dr. {doctor.user.name}'s working hours."
                )

            # 2) ميتعارضش مع كشف تاني
            others = self.repo.find_overlapping_candidates(
                doctor.user_id, start, end, exclude_id=appt.id
            )
            if any(other.overlaps_interval(start, end) for other in others):
                raise SlotConflict(
                    f"Time already booked for Dr. {doctor.user.name} at "
                    f"{start:%Y-%m-%d at %H:%M}. Please choose another slot."
                )

            appt.confirm(start, admin.id, duration)
            patient_name = appt.patient.name if appt.patient else self.users.get_by_id(appt.patient_id).name
            when = f"{start:%Y-%m-%d at %H:%M}"

            self.repo.add_notification(
                appt.patient_id,
                "Appointment confirmed",
                f"Your appointment with Dr. {doctor.user.name} on {when} is confirmed (#{appt.id}).",
            )
            self.repo.add_notification(
                doctor.user_id,
                "Appointment scheduled",
                f"{patient_name} is scheduled with you on {when} (appointment #{appt.id}).",
            )
            self.users.add_audit(
                user_id=admin.id, action="appointment_scheduled", entity="appointment", entity_id=appt.id
            )
            db.session.commit()
            return appt
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict("The schedule is busy. Please try again.") from exc
        except Exception:
            db.session.rollback()
            raise

    # ---------- FR7: عرض مواعيد المريض والدكتور ----------

    @staticmethod
    def partition_appointments(appointments, now=None):
        """بيقسم المواعيد لطلبات مستنية / قادمة / سابقة ويرتبها بالتاريخ."""
        now = now or datetime.utcnow()
        pending, upcoming, past = [], [], []
        for appt in appointments:
            if appt.status == AppointmentStatus.REQUESTED:
                pending.append(appt)
            elif appt.scheduled_at and appt.scheduled_at >= now and appt.status != AppointmentStatus.CANCELLED:
                upcoming.append(appt)
            else:
                past.append(appt)

        pending.sort(key=lambda a: (a.requested_at or now, a.id))
        upcoming.sort(key=lambda a: (a.scheduled_at, a.id))
        past.sort(key=lambda a: (a.scheduled_at or datetime.min, a.id), reverse=True)
        return {"all": pending + upcoming + past, "pending": pending, "upcoming": upcoming, "past": past}

    def get_patient_appointments(self, patient_id):
        self._check_patient(patient_id)
        return self.partition_appointments(self.repo.list_for_patient(patient_id), self.clock())

    def get_doctor_appointments(self, doctor_id):
        user = self.users.get_by_id(doctor_id)
        if user is None or user.role != ROLE_DOCTOR or db.session.get(Doctor, doctor_id) is None:
            raise NotFound("Doctor profile not found.")
        return self.partition_appointments(self.repo.list_for_doctor(doctor_id), self.clock())

    # ---------- الإشعارات ----------

    def list_notifications(self, user_id, unread_only=False):
        return self.repo.list_notifications(user_id, unread_only=unread_only)

    def unread_count(self, user_id):
        return self.repo.count_unread(user_id)

    def mark_notification_read(self, *, user_id, notification_id):
        note = self.repo.get_notification(notification_id, user_id)
        if note is None:
            raise NotFound("Notification not found.")
        note.mark_read()
        db.session.commit()
        return note

    def mark_all_notifications_read(self, *, user_id):
        unread = self.repo.list_notifications(user_id, unread_only=True)
        for note in unread:
            note.mark_read()
        db.session.commit()
        return len(unread)
