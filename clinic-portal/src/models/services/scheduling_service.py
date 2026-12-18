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
    def __init__(self, repo=None, clock=None):
        self.repo = repo or AppointmentRepository()
        self.users = UserRepository()
# Timestamps are stored as naive local wall-clock, so the service clock must be local too.
        self.clock = clock or datetime.now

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

    def get_specialties(self):
        return self.repo.list_active_specialties()

    def get_doctors(self, specialty_id=None):
        if (
            specialty_id is not None
            and self.repo.get_active_specialty(specialty_id) is None
        ):
            raise NotFound("Specialty not found or inactive.")
        return self.repo.list_doctors(specialty_id)

    def get_directory(self, specialty_id=None):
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

    def create_request(self, patient_id, doctor_id, reason=None):
        reason = (reason or "").strip() or None
        if reason and len(reason) > 500:
            raise ValidationError("Reason must be at most 500 characters.")

        try:
            patient = self._check_patient(patient_id)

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
            db.session.flush()

            for admin_id in self.repo.list_active_admin_ids():
                self.repo.add_notification(
                    admin_id,
                    "New appointment request",
                    (
                        f"Request #{appt.id}: {patient.name} requested an appointment "
                        f"with Dr. {doctor.user.name}."
                    )[:255],
                )
            self.repo.add_notification(
                doctor.user_id,
                "New appointment request",
                (
                    f"Request #{appt.id}: {patient.name} requested an appointment with you."
                )[:255],
            )
            self.users.add_audit(
                user_id=patient.id,
                action="appointment_requested",
                entity="appointment",
                entity_id=appt.id,
            )
            db.session.commit()
            return appt
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict("The request could not be saved. Please try again.") from exc
        except Exception:
            db.session.rollback()
            raise

    def get_pending_requests(self):
        return self.repo.list_pending_requests()

    def get_scheduled_appointments(self):
        return self.repo.list_scheduled_appointments()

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
            value = value.astimezone().replace(tzinfo=None)

        return value.replace(second=0, microsecond=0)

    def schedule(self, request_id, scheduled_at, admin_id):
        start = self._clean_datetime(scheduled_at)
        if start < self.clock():
            raise ValidationError("Cannot schedule an appointment in the past.")

        try:
            admin = self._check_admin(admin_id)
            appt = self.repo.get_by_id(request_id)
            if appt is None:
                raise NotFound("Appointment request not found.")

            self.repo.lock_doctor(appt.doctor_id)
            # Refresh after taking the locks. A stale identity-mapped row could
            # otherwise allow a request already confirmed by another admin.
            appt = db.session.execute(
                db.select(Appointment)
                .where(Appointment.id == request_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
            if appt is None:
                raise NotFound("Appointment request not found.")

            if appt.status != AppointmentStatus.REQUESTED:
                raise IllegalTransition(
                    f"Only Requested appointments can be scheduled (current status: {appt.status})."
                )

            doctor = self._check_doctor(appt.doctor_id)
            duration = doctor.consultation_minutes
            if duration is None:
                duration = 30
            self._check_duration(duration)
            self._check_slot(doctor, start, duration, exclude_id=appt.id)

            appt.confirm(start, admin.id, duration)
            patient_name = self._patient_name(appt)
            when = f"{start:%Y-%m-%d at %H:%M}"

            self.repo.add_notification(
                appt.patient_id,
                "Appointment confirmed",
                (
                    f"Your appointment with Dr. {doctor.user.name} on {when} "
                    f"is confirmed (#{appt.id})."
                )[:255],
            )
            self.repo.add_notification(
                doctor.user_id,
                "Appointment scheduled",
                (
                    f"{patient_name} is scheduled with you on {when} "
                    f"(appointment #{appt.id})."
                )[:255],
            )
            self.users.add_audit(
                user_id=admin.id,
                action="appointment_scheduled",
                entity="appointment",
                entity_id=appt.id,
            )
            db.session.commit()
            return appt
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict("The schedule is busy. Please try again.") from exc
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def _check_duration(minutes):
        if type(minutes) is not int or not 1 <= minutes <= MAX_SLOT_MINUTES:
            raise ValidationError("Invalid doctor consultation duration.")

    def _check_slot(self, doctor, start, duration, exclude_id=None):
        end = start + timedelta(minutes=duration)
        shift = self.repo.get_working_hours(doctor.user_id, start.weekday())
        if shift is None or not shift.contains_slot(start, end):
            raise ValidationError(
                f"The selected time is outside Dr. {doctor.user.name}'s working hours."
            )

        others = self.repo.find_overlapping_candidates(
            doctor.user_id, start, end, exclude_id=exclude_id
        )
        if any(other.overlaps_interval(start, end) for other in others):
            raise SlotConflict(
                f"Time already booked for Dr. {doctor.user.name} at "
                f"{start:%Y-%m-%d at %H:%M}. Please choose another slot."
            )

    def _locked_appointment(self, appointment_id):
        appt = self.repo.get_by_id(appointment_id)
        if appt is None:
            raise NotFound("Appointment not found.")

        self.repo.lock_doctor(appt.doctor_id)
        appt = db.session.execute(
            db.select(Appointment)
            .where(Appointment.id == appointment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if appt is None:
            raise NotFound("Appointment not found.")
        return appt

    def _patient_name(self, appt):
        if appt.patient is not None:
            return appt.patient.name
        patient = self.users.get_by_id(appt.patient_id)
        return patient.name if patient else "The patient"

    @staticmethod
    def _when(moment):
        return f"{moment:%Y-%m-%d at %H:%M}" if moment else "no set time"

    def _notify_cancelled(self, appt, doctor, when):
        self.repo.add_notification(
            appt.patient_id,
            "Appointment cancelled",
            (
                f"Your appointment with Dr. {doctor.user.name} on {when} "
                f"was cancelled (#{appt.id})."
            )[:255],
        )
        self.repo.add_notification(
            doctor.user_id,
            "Appointment cancelled",
            (
                f"{self._patient_name(appt)}'s appointment on {when} was cancelled "
                f"by the admin (appointment #{appt.id})."
            )[:255],
        )

    def _notify_rescheduled(self, appt, doctor, was, when):
        self.repo.add_notification(
            appt.patient_id,
            "Appointment rescheduled",
            (
                f"Your appointment with Dr. {doctor.user.name} moved from "
                f"{was} to {when} (#{appt.id})."
            )[:255],
        )
        self.repo.add_notification(
            doctor.user_id,
            "Appointment rescheduled",
            (
                f"{self._patient_name(appt)}'s appointment moved from {was} to "
                f"{when} (appointment #{appt.id})."
            )[:255],
        )

    def cancel_appointment(self, appointment_id, admin_id):
        try:
            admin = self._check_admin(admin_id)
            appt = self._locked_appointment(appointment_id)
            if appt.status not in (
                AppointmentStatus.CONFIRMED,
                AppointmentStatus.RESCHEDULED,
            ):
                raise IllegalTransition(
                    "Only a confirmed appointment can be cancelled "
                    f"(current status: {appt.status})."
                )

            doctor = self._check_doctor(appt.doctor_id)
            when = self._when(appt.scheduled_at)
            appt.cancel()
            self._notify_cancelled(appt, doctor, when)
            self.users.add_audit(
                user_id=admin.id,
                action="appointment_cancelled",
                entity="appointment",
                entity_id=appt.id,
            )
            db.session.commit()
            return appt
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict(
                "The appointment could not be cancelled. Please try again."
            ) from exc
        except Exception:
            db.session.rollback()
            raise

    def reschedule_appointment(self, appointment_id, scheduled_at, admin_id):
        start = self._clean_datetime(scheduled_at)
        if start < self.clock():
            raise ValidationError("Cannot reschedule an appointment to a past time.")

        try:
            admin = self._check_admin(admin_id)
            appt = self._locked_appointment(appointment_id)
            if appt.status not in (
                AppointmentStatus.CONFIRMED,
                AppointmentStatus.RESCHEDULED,
            ):
                raise IllegalTransition(
                    "Only a confirmed appointment can be rescheduled "
                    f"(current status: {appt.status})."
                )
            if appt.scheduled_at == start:
                raise ValidationError("The new time is the same as the current time.")

            doctor = self._check_doctor(appt.doctor_id)
            duration = appt.effective_duration_minutes
            self._check_duration(duration)
            self._check_slot(doctor, start, duration, exclude_id=appt.id)

            was = self._when(appt.scheduled_at)
            appt.reschedule(start, admin.id, duration)
            self._notify_rescheduled(appt, doctor, was, self._when(start))
            self.users.add_audit(
                user_id=admin.id,
                action="appointment_rescheduled",
                entity="appointment",
                entity_id=appt.id,
            )
            db.session.commit()
            return appt
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict("The schedule is busy. Please try again.") from exc
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def partition_appointments(appointments, now=None):
        now = now or datetime.now()
        pending, upcoming, past = [], [], []
        for appt in appointments:
            if appt.status == AppointmentStatus.REQUESTED:
                pending.append(appt)
            elif (
                appt.scheduled_at
                and appt.scheduled_at >= now
                and appt.status != AppointmentStatus.CANCELLED
            ):
                upcoming.append(appt)
            else:
                past.append(appt)

        pending.sort(key=lambda a: (a.requested_at or now, a.id))
        upcoming.sort(key=lambda a: (a.scheduled_at, a.id))
        past.sort(key=lambda a: (a.scheduled_at or datetime.min, a.id), reverse=True)
        return {
            "all": pending + upcoming + past,
            "pending": pending,
            "upcoming": upcoming,
            "past": past,
        }

    def get_patient_appointments(self, patient_id):
        self._check_patient(patient_id)
        return self.partition_appointments(
            self.repo.list_for_patient(patient_id), self.clock()
        )

    def get_doctor_appointments(self, doctor_id):
        user = self.users.get_by_id(doctor_id)
        if (
            user is None
            or user.role != ROLE_DOCTOR
            or db.session.get(Doctor, doctor_id) is None
        ):
            raise NotFound("Doctor profile not found.")
        return self.partition_appointments(
            self.repo.list_for_doctor(doctor_id), self.clock()
        )

    def list_notifications(self, user_id, unread_only=False):
        return self.repo.list_notifications(user_id, unread_only=unread_only)

    def unread_count(self, user_id):
        return self.repo.count_unread(user_id)

    def mark_notification_read(self, user_id, notification_id):
        note = self.repo.get_notification(notification_id, user_id)
        if note is None:
            raise NotFound("Notification not found.")
        note.mark_read()
        db.session.commit()
        return note

    def mark_all_notifications_read(self, user_id):
        unread = self.repo.list_notifications(user_id, unread_only=True)
        for note in unread:
            note.mark_read()
        db.session.commit()
        return len(unread)
