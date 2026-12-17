import json
import re

from sqlalchemy.exc import IntegrityError, OperationalError

from src.exceptions import AccessDenied, Conflict, NotFound, ValidationError
from src.extensions import db
from src.models.entities.support import (
    LAB_URGENCIES,
    LabRequest,
    LabResult,
    LabSpecimenEvent,
    LabStatus,
)
from src.models.entities.user import ROLE_DOCTOR, ROLE_LAB_TECHNICIAN, ROLE_PATIENT
from src.models.repositories.support_repository import SupportRepository
from src.models.repositories.user_repository import UserRepository


class LabService:
    def __init__(self, repo=None):
        self.repo = repo or SupportRepository()
        self.users = UserRepository()

    def _check_doctor(self, doctor_id):
        user = self.repo.get_user(doctor_id)
        if user is None or user.role != ROLE_DOCTOR or user.account_status != "active":
            raise AccessDenied("An active doctor account is required.")
        if self.repo.get_doctor(doctor_id) is None:
            raise NotFound("Doctor profile not found.")
        return user

    def _check_technician(self, technician_id):
        user = self.repo.get_user(technician_id)
        if (
            user is None
            or user.role != ROLE_LAB_TECHNICIAN
            or user.account_status != "active"
        ):
            raise AccessDenied("An active lab technician account is required.")
        return user

    def get_doctor_appointments(self, doctor_id):
        self._check_doctor(doctor_id)
        return self.repo.list_doctor_appointments(doctor_id)

    def list_for_doctor(self, doctor_id):
        self._check_doctor(doctor_id)
        return self.repo.list_lab_requests_for_doctor(doctor_id)

    def get_queue(self, technician_id):
        self._check_technician(technician_id)
        # Keep completed requests visible so technicians can review published
        # results and their specimen custody history.
        return self.repo.list_lab_requests(include_completed=True)

    def request_test(
        self,
        doctor_id,
        appointment_id,
        test_name,
        urgency="Routine",
        notes=None,
    ):
        doctor = self._check_doctor(doctor_id)
        name = " ".join((test_name or "").split())
        note = (notes or "").strip() or None
        if not name or len(name) > 120:
            raise ValidationError("Enter a test name of 1 to 120 characters.")
        if urgency not in LAB_URGENCIES:
            raise ValidationError("Choose a valid urgency.")
        if note and len(note) > 500:
            raise ValidationError("Notes must be at most 500 characters.")

        try:
            appointment = self.repo.get_doctor_appointment(appointment_id, doctor.id)
            if appointment is None:
                raise NotFound("A current appointment with this patient is required.")
            patient = self.repo.get_user(appointment.patient_id)
            if (
                patient is None
                or patient.role != ROLE_PATIENT
                or patient.account_status != "active"
            ):
                raise NotFound("Patient not found or unavailable.")

            self.repo.lock_patient(patient.id)
            existing = self.repo.find_open_lab_request(patient.id, name)
            if existing is not None:
                raise Conflict(
                    f"This test is already pending for this patient (request #{existing.id})."
                )

            lab_request = LabRequest(
                patient_id=patient.id,
                doctor_id=doctor.id,
                appointment_id=appointment.id,
                test_name=name,
                urgency=urgency,
                notes=note,
                status=LabStatus.REQUESTED,
            )
            self.repo.add_lab_request(lab_request)
            db.session.flush()

            body = (
                f"Dr. {doctor.name} requested {name} for {patient.name} "
                f"(request #{lab_request.id})."
            )[:255]
            for technician_id in self.repo.list_active_users_with_role(
                ROLE_LAB_TECHNICIAN
            ):
                self.repo.add_notification(
                    technician_id,
                    "New lab request",
                    body,
                )
            self.users.add_audit(
                user_id=doctor.id,
                action="lab_test_requested",
                entity="lab_request",
                entity_id=lab_request.id,
            )
            db.session.commit()
            return lab_request
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict(
                "The lab request could not be saved. Please try again."
            ) from exc
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def _clean_specimen_id(value, request_id):
        specimen_id = " ".join((value or "").split()).upper()
        if not specimen_id:
            return f"LAB-{request_id:06d}"
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", specimen_id):
            raise ValidationError(
                "Specimen ID must use 1 to 64 letters, numbers, dots, dashes, or underscores."
            )
        return specimen_id

    def _record_specimen_event(
        self, lab_request, technician_id, event_type, notes=None
    ):
        event = LabSpecimenEvent(
            lab_request_id=lab_request.id,
            event_type=event_type,
            actor_id=technician_id,
            notes=(notes or "").strip() or None,
        )
        self.repo.add_specimen_event(event)
        return event

    def update_status(self, technician_id, request_id, new_status, specimen_id=None):
        technician = self._check_technician(technician_id)
        if new_status not in (LabStatus.SAMPLE_COLLECTED, LabStatus.IN_PROGRESS):
            raise ValidationError("Choose a valid lab status.")

        try:
            self.repo.lock_lab_request(request_id)
            lab_request = self.repo.get_lab_request(request_id)
            if lab_request is None:
                raise NotFound("Lab request not found.")
            db.session.refresh(lab_request)

            if new_status == LabStatus.SAMPLE_COLLECTED:
                normalized_id = self._clean_specimen_id(specimen_id, lab_request.id)
                existing = self.repo.get_lab_request_by_specimen_id(normalized_id)
                if existing is not None and existing.id != lab_request.id:
                    raise Conflict(
                        "That specimen ID is already assigned to another request."
                    )
                if lab_request.specimen_id and lab_request.specimen_id != normalized_id:
                    raise Conflict(
                        "The specimen ID cannot be changed after collection."
                    )
                lab_request.specimen_id = normalized_id

            lab_request.transition_to(new_status)
            if new_status == LabStatus.SAMPLE_COLLECTED:
                self._record_specimen_event(
                    lab_request, technician.id, "Sample collected"
                )
            else:
                if not lab_request.specimen_id:
                    lab_request.specimen_id = self._clean_specimen_id(
                        None, lab_request.id
                    )
                event_types = {
                    event.event_type for event in lab_request.specimen_events
                }
                if "Specimen received" not in event_types:
                    self._record_specimen_event(
                        lab_request, technician.id, "Specimen received"
                    )
                self._record_specimen_event(
                    lab_request, technician.id, "Testing started"
                )

            self.repo.add_notification(
                lab_request.doctor_id,
                "Lab request updated",
                f"{lab_request.test_name} for patient #{lab_request.patient_id} is now {new_status}.",
            )
            self.users.add_audit(
                user_id=technician.id,
                action="lab_request_status_updated",
                entity="lab_request",
                entity_id=lab_request.id,
            )
            db.session.commit()
            return lab_request
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict(
                "The lab request could not be updated. Please try again."
            ) from exc
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def _clean_result_values(values):
        if isinstance(values, str):
            try:
                values = json.loads(values)
            except (TypeError, ValueError) as exc:
                raise ValidationError("Enter result values as a JSON object.") from exc
        if not isinstance(values, dict) or not values:
            raise ValidationError("At least one result value is required.")

        cleaned = {}
        for key, value in values.items():
            name = str(key).strip()
            if not name or value is None or str(value).strip() == "":
                continue
            cleaned[name[:80]] = value
        if not cleaned:
            raise ValidationError("At least one result value is required.")
        try:
            serialized = json.dumps(cleaned, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Result values must be valid JSON data.") from exc
        if len(serialized) > 10000:
            raise ValidationError("Result values are too long.")
        return cleaned

    def publish_result(
        self, technician_id, request_id, values, comments=None, is_critical=False
    ):
        technician = self._check_technician(technician_id)
        cleaned_values = self._clean_result_values(values)
        note = (comments or "").strip() or None
        if not isinstance(is_critical, bool):
            raise ValidationError("Critical status must be selected explicitly.")
        if note and len(note) > 1000:
            raise ValidationError("Comments must be at most 1000 characters.")

        try:
            self.repo.lock_lab_request(request_id)
            lab_request = self.repo.get_lab_request(request_id)
            if lab_request is None:
                raise NotFound("Lab request not found.")
            db.session.refresh(lab_request)
            if lab_request.result is not None:
                raise Conflict("A result has already been published for this request.")
            lab_request.transition_to(LabStatus.COMPLETED)
            if not lab_request.specimen_id:
                lab_request.specimen_id = self._clean_specimen_id(None, lab_request.id)
            result = LabResult(
                lab_request_id=lab_request.id,
                values_json=cleaned_values,
                is_critical=is_critical,
                comments=note,
                entered_by=technician.id,
            )
            self.repo.add_lab_result(result)
            self._record_specimen_event(
                lab_request,
                technician.id,
                "Result published",
                "Critical result" if is_critical else None,
            )
            doctor_title = "CRITICAL lab result" if is_critical else "Lab result ready"
            patient_title = (
                "Critical lab result — contact your doctor"
                if is_critical
                else "Lab result available"
            )
            self.repo.add_notification(
                lab_request.doctor_id,
                doctor_title,
                f"The result for {lab_request.test_name} (request #{lab_request.id}) is ready."
                + (" Review it urgently." if is_critical else ""),
            )
            self.repo.add_notification(
                lab_request.patient_id,
                patient_title,
                f"Your result for {lab_request.test_name} is available in My records (request #{lab_request.id})."
                + (" Please contact your doctor promptly." if is_critical else ""),
            )
            self.users.add_audit(
                user_id=technician.id,
                action=(
                    "critical_lab_result_published"
                    if is_critical
                    else "lab_result_published"
                ),
                entity="lab_request",
                entity_id=lab_request.id,
            )
            db.session.commit()
            return result
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict(
                "The lab result could not be saved. Please try again."
            ) from exc
        except Exception:
            db.session.rollback()
            raise

    def list_results_for_patient(self, patient_id):
        patient = self.repo.get_user(patient_id)
        if patient is None or patient.role != ROLE_PATIENT:
            raise NotFound("Patient not found.")
        return self.repo.list_lab_results_for_patient(patient_id)

    def list_published_results(self, *, doctor, patient_id):
        """Return safe published summaries for an authorized doctor's history view."""
        self._check_doctor(getattr(doctor, "id", None))
        if not self.repo.doctor_can_access_patient(doctor.id, patient_id):
            raise AccessDenied(
                "A non-cancelled appointment with this patient is required."
            )

        from src.models.services.clinical_service import PublishedLabResult

        results = []
        for lab_request, result in self.repo.list_lab_results_for_patient(patient_id):
            summary = json.dumps(
                result.values_json, ensure_ascii=False, sort_keys=True, default=str
            )
            if result.comments:
                summary = f"{summary} — {result.comments}"
            results.append(
                PublishedLabResult(
                    test_name=lab_request.test_name,
                    summary=summary,
                    published_at=result.published_at,
                    is_critical=result.is_critical,
                    specimen_id=lab_request.specimen_id,
                    specimen_timeline=tuple(
                        {
                            "event_type": event.event_type,
                            "created_at": event.created_at,
                        }
                        for event in lab_request.specimen_events
                    ),
                )
            )
        return results
