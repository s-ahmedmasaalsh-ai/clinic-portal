from src.exceptions import NotFound
from src.models.entities.user import ROLE_PATIENT
from src.models.repositories.support_repository import SupportRepository
from src.models.services.clinical_service import ClinicalService


class PatientRecordsService:
    """Build the authenticated patient's visit, prescription, and lab record."""

    def __init__(self, repo=None, clinical_service=None):
        self.repo = repo or SupportRepository()
        self.clinical_service = clinical_service or ClinicalService()

    def get_records(self, patient_id):
        patient = self.repo.get_user(patient_id)
        if patient is None or patient.role != ROLE_PATIENT:
            raise NotFound("Patient record not found.")

        clinical_records = self.clinical_service.patient_records(patient)
        reports = []
        for report in clinical_records.reports:
            appointment = report.appointment
            doctor = appointment.doctor if appointment is not None else None
            reports.append(
                {
                    "id": report.id,
                    "appointment_id": report.appointment_id,
                    "diagnosis": report.diagnosis,
                    "severity": report.severity,
                    "notes": report.notes,
                    "follow_up_needed": report.follow_up_needed,
                    "published_at": report.published_at,
                    "doctor_name": doctor.user.name if doctor and doctor.user else "",
                }
            )

        prescriptions = []
        for prescription in clinical_records.prescriptions:
            report = prescription.report
            appointment = report.appointment if report is not None else None
            doctor = appointment.doctor if appointment is not None else None
            prescriptions.append(
                {
                    "id": prescription.id,
                    "issued_at": prescription.issued_at,
                    "status": prescription.status,
                    "doctor_name": doctor.user.name if doctor and doctor.user else "",
                    "items": [
                        {
                            "medicine_name": item.medicine.name,
                            "dose": item.dose,
                            "duration_days": item.duration_days,
                            "quantity": item.quantity,
                            "dispensed_quantity": item.dispensed_quantity,
                        }
                        for item in prescription.items
                    ],
                }
            )

        lab_results = []
        for lab_request, result in self.repo.list_lab_results_for_patient(patient.id):
            lab_results.append(
                {
                    "request_id": lab_request.id,
                    "test_name": lab_request.test_name,
                    "doctor_name": lab_request.doctor.user.name,
                    "published_at": result.published_at,
                    "values": result.values_json,
                    "comments": result.comments,
                    "is_critical": result.is_critical,
                    "specimen_id": lab_request.specimen_id,
                    # Patients see only the safe event label and timestamp, not staff notes or IDs.
                    "specimen_timeline": [
                        {
                            "event_type": event.event_type,
                            "created_at": event.created_at,
                        }
                        for event in lab_request.specimen_events
                    ],
                }
            )

        return {
            "reports": reports,
            "prescriptions": prescriptions,
            "lab_results": lab_results,
            "reports_available": True,
            "prescriptions_available": True,
        }
