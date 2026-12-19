import pytest

from src.exceptions import (
    AccessDenied,
    Conflict,
    IllegalTransition,
    NotFound,
    ValidationError,
)
from src.extensions import db
from src.models.entities.appointment import Notification
from src.models.entities.support import LabStatus
from src.models.entities.user import AuditLog
from src.models.services.lab_service import LabService
from src.models.services.patient_records_service import PatientRecordsService
from tests.fixtures.scheduling import create_doctor
from tests.fixtures.support import create_support_clinic


def test_request_notifies_lab_and_blocks_duplicate(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = LabService()
        request = service.request_test(
            clinic["doctor"].user_id,
            clinic["appointment"].id,
            "CBC",
            urgency="Urgent",
            notes="Morning sample",
        )

        assert request.status == LabStatus.REQUESTED
        assert request.patient_id == clinic["patient"].id
        assert request.notes == "Morning sample"
        assert (
            db.session.execute(
                db.select(Notification).where(
                    Notification.user_id == clinic["lab_technician"].id,
                    Notification.title == "New lab request",
                )
            ).scalar_one_or_none()
            is not None
        )

        with pytest.raises(Conflict):
            service.request_test(
                clinic["doctor"].user_id,
                clinic["appointment"].id,
                " cbc ",
            )
        assert len(service.list_for_doctor(clinic["doctor"].user_id)) == 1


def test_lab_status_must_move_forward_before_result(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = LabService()
        request = service.request_test(
            clinic["doctor"].user_id,
            clinic["appointment"].id,
            "Blood count",
        )

        with pytest.raises(IllegalTransition):
            service.update_status(
                clinic["lab_technician"].id,
                request.id,
                LabStatus.IN_PROGRESS,
            )

        service.update_status(
            clinic["lab_technician"].id,
            request.id,
            LabStatus.SAMPLE_COLLECTED,
        )
        service.update_status(
            clinic["lab_technician"].id,
            request.id,
            LabStatus.IN_PROGRESS,
        )

        with pytest.raises(ValidationError):
            service.publish_result(
                clinic["lab_technician"].id,
                request.id,
                {},
            )

        result = service.publish_result(
            clinic["lab_technician"].id,
            request.id,
            '{"hemoglobin": "13.5", "unit": "g/dL"}',
            comments="Within reference range",
        )
        assert result.values_json["hemoglobin"] == "13.5"
        assert service.repo.get_lab_request(request.id).status == LabStatus.COMPLETED

        records = PatientRecordsService().get_records(clinic["patient"].id)
        assert len(records["lab_results"]) == 1
        assert records["lab_results"][0]["test_name"] == "Blood count"
        assert records["lab_results"][0]["values"]["unit"] == "g/dL"

        with pytest.raises(IllegalTransition):
            service.update_status(
                clinic["lab_technician"].id,
                request.id,
                LabStatus.SAMPLE_COLLECTED,
            )


def test_only_requesting_doctor_can_order_for_the_appointment(app):
    with app.app_context():
        clinic = create_support_clinic()
        other_doctor = create_doctor(specialty=clinic["specialty"])
        service = LabService()

        with pytest.raises(NotFound):
            service.request_test(
                other_doctor.user_id,
                clinic["appointment"].id,
                "CBC",
            )


def test_lab_request_rejects_invalid_test_and_technician_role(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = LabService()

        with pytest.raises(ValidationError):
            service.request_test(
                clinic["doctor"].user_id,
                clinic["appointment"].id,
                " " * 130,
            )

        with pytest.raises(AccessDenied):
            service.get_queue(clinic["patient"].id)


def test_critical_result_alerts_and_specimen_custody_are_audited(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = LabService()
        request = service.request_test(
            clinic["doctor"].user_id,
            clinic["appointment"].id,
            "Troponin",
        )
        service.update_status(
            clinic["lab_technician"].id,
            request.id,
            LabStatus.SAMPLE_COLLECTED,
            specimen_id="SPEC-00042",
        )
        service.update_status(
            clinic["lab_technician"].id,
            request.id,
            LabStatus.IN_PROGRESS,
        )
        result = service.publish_result(
            clinic["lab_technician"].id,
            request.id,
            {"troponin": "high"},
            is_critical=True,
        )

        stored_request = service.repo.get_lab_request(request.id)
        events = stored_request.specimen_events
        assert stored_request.specimen_id == "SPEC-00042"
        assert [event.event_type for event in events] == [
            "Sample collected",
            "Specimen received",
            "Testing started",
            "Result published",
        ]
        assert all(event.actor_id == clinic["lab_technician"].id for event in events)
        assert result.is_critical is True
        with pytest.raises(Conflict, match="already been published"):
            service.publish_result(
                clinic["lab_technician"].id,
                request.id,
                {"troponin": "high"},
                is_critical=False,
            )
        assert service.repo.get_lab_request(request.id).result.is_critical is True
        assert (
            db.session.execute(
                db.select(Notification).where(
                    Notification.user_id == clinic["doctor"].user_id,
                    Notification.title == "CRITICAL lab result",
                )
            ).scalar_one_or_none()
            is not None
        )
        assert (
            db.session.execute(
                db.select(Notification).where(
                    Notification.user_id == clinic["patient"].id,
                    Notification.title == "Critical lab result — contact your doctor",
                )
            ).scalar_one_or_none()
            is not None
        )
        assert (
            db.session.execute(
                db.select(AuditLog).where(
                    AuditLog.action == "critical_lab_result_published",
                    AuditLog.entity_id == request.id,
                )
            ).scalar_one_or_none()
            is not None
        )

        patient_record = PatientRecordsService().get_records(clinic["patient"].id)[
            "lab_results"
        ][0]
        assert patient_record["is_critical"] is True
        assert patient_record["specimen_id"] == "SPEC-00042"
        assert (
            patient_record["specimen_timeline"][-1]["event_type"] == "Result published"
        )
        assert "actor_id" not in patient_record["specimen_timeline"][0]


def test_duplicate_specimen_id_is_rejected(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = LabService()
        first = service.request_test(
            clinic["doctor"].user_id, clinic["appointment"].id, "CBC"
        )
        second = service.request_test(
            clinic["doctor"].user_id, clinic["appointment"].id, "BMP"
        )
        service.update_status(
            clinic["lab_technician"].id,
            first.id,
            LabStatus.SAMPLE_COLLECTED,
            specimen_id="SPEC-DUPLICATE",
        )
        with pytest.raises(Conflict, match="already assigned"):
            service.update_status(
                clinic["lab_technician"].id,
                second.id,
                LabStatus.SAMPLE_COLLECTED,
                specimen_id="SPEC-DUPLICATE",
            )
        assert service.repo.get_lab_request(second.id).status == LabStatus.REQUESTED
