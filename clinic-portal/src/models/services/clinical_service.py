from dataclasses import dataclass
from datetime import datetime

from src.exceptions import AccessDenied, IllegalTransition, NotFound, ValidationError
from src.models.entities.appointment import AppointmentStatus
from src.models.entities.clinical import SEVERITIES, FollowUpRequest, VisitReport
from src.models.entities.pharmacy import Prescription
from src.models.entities.user import ROLE_DOCTOR, ROLE_PATIENT
from src.models.repositories.clinical_repository import ClinicalRepository
from src.models.repositories.user_repository import UserRepository
from src.models.services.access_guard import AccessGuard
from src.models.services.clinical_transactions import (
    MAX_DURATION_DAYS,
    atomic_command,
    require_actor,
    validated_int,
    validated_text,
)
from src.models.services.lab_results import (
    LabResultsProvider,
    PublishedLabResult,
    PublishedLabResults,
    PublishedLabResultsAdapter,
)


@dataclass(frozen=True)
class ClinicalRecords:
    reports: tuple[VisitReport, ...]
    prescriptions: tuple[Prescription, ...]


@dataclass(frozen=True)
class PatientHistory:
    records: ClinicalRecords
    lab_results: tuple[PublishedLabResult, ...] | None


class ClinicalService:
    def __init__(
        self,
        lab_results: LabResultsProvider | PublishedLabResults | None = None,
        clock=None,
    ):
        self.repo = ClinicalRepository()
        self.users = UserRepository()
        if isinstance(lab_results, PublishedLabResultsAdapter):
            self.lab_results = lab_results
        elif lab_results is None:
            self.lab_results = None
        else:
            self.lab_results = PublishedLabResultsAdapter(lab_results)
        # Appointment timestamps are naive clinic-local wall-clock values.
        self.clock = clock or datetime.now

    def owned_appointment(self, doctor, appointment_id, *, lock=False):
        require_actor(doctor, ROLE_DOCTOR)
        appointment = self.repo.get_appointment(
            appointment_id,
            lock_for_doctor_id=doctor.id if lock else None,
        )
        if appointment is None:
            raise NotFound("Appointment not found.")
        if appointment.doctor_id != doctor.id:
            raise AccessDenied("This appointment belongs to another doctor.")
        return appointment

    def consultation(self, doctor, appointment_id):
        appointment = self.owned_appointment(doctor, appointment_id)
        return appointment, self.repo.get_report(appointment.id)

    def can_save_report(self, appointment):
        """Return whether the appointment has reached its report window."""
        return (
            appointment.status == AppointmentStatus.CONFIRMED
            and appointment.scheduled_at is not None
            and appointment.scheduled_at <= self.clock()
        )

    @atomic_command
    def save_report(
        self,
        doctor,
        appointment_id,
        *,
        severity,
        diagnosis,
        notes,
        follow_up_needed=False,
        interval_days=None
    ):
        require_actor(doctor, ROLE_DOCTOR)
        if severity not in SEVERITIES:
            raise ValidationError("Select a valid severity.")
        diagnosis = validated_text(diagnosis, "Diagnosis", 500)
        notes = validated_text(notes, "Notes", 5000)
        if type(follow_up_needed) is not bool:
            raise ValidationError("Follow-up must be true or false.")
        if follow_up_needed:
            validated_int(interval_days, "Follow-up interval", 1, MAX_DURATION_DAYS)

        appointment = self.owned_appointment(doctor, appointment_id, lock=True)
        if appointment.status != AppointmentStatus.CONFIRMED:
            raise IllegalTransition(
                "Only a confirmed appointment can receive a visit report."
            )
        if appointment.scheduled_at is None:
            raise ValidationError(
                "A scheduled appointment is required for a visit report."
            )
        if not self.can_save_report(appointment):
            raise IllegalTransition(
                "A visit report cannot be saved before the appointment starts."
            )
        report = VisitReport(
            appointment_id=appointment.id,
            author_id=doctor.id,
            severity=severity,
            diagnosis=diagnosis,
            notes=notes,
            follow_up_needed=follow_up_needed,
        )
        self.repo.add_report(report)
        appointment.mark_completed()
        if follow_up_needed:
            self.repo.add_follow_up(
                FollowUpRequest(
                    appointment_id=appointment.id, interval_days=interval_days
                )
            )
        self.repo.flush()
        self.users.add_audit(
            user_id=doctor.id,
            action="visit_report_saved",
            entity="visit_report",
            entity_id=report.id,
        )
        return report

    def doctor_history(self, doctor, patient_id: int) -> PatientHistory:
        require_actor(doctor, ROLE_DOCTOR)
        # The existing guard commits its audit entry; this method is a standalone read.
        AccessGuard.require_doctor_patient_access(doctor, patient_id)
        records = self._records(patient_id)
        results = None
        if self.lab_results is not None:
            results = tuple(
                sorted(
                    self.lab_results.list_published_results(
                        doctor=doctor, patient_id=patient_id
                    ),
                    key=lambda result: result.published_at,
                    reverse=True,
                )
            )
        return PatientHistory(records, results)

    def patient_records(self, patient) -> ClinicalRecords:
        """FR20: resolve the subject exclusively from the authenticated patient."""
        require_actor(patient, ROLE_PATIENT)
        return self._records(patient.id)

    def _records(self, patient_id):
        reports = tuple(self.repo.list_reports(patient_id))
        prescriptions = tuple(
            sorted(
                (
                    report.prescription
                    for report in reports
                    if report.prescription is not None
                ),
                key=lambda rx: (rx.issued_at, rx.id),
                reverse=True,
            )
        )
        return ClinicalRecords(reports, prescriptions)
