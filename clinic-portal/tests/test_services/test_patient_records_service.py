import pytest

from src.exceptions import NotFound
from src.models.entities.user import ROLE_PATIENT
from src.models.services.lab_service import LabService
from src.models.services.patient_records_service import PatientRecordsService
from tests.fixtures.scheduling import create_user
from tests.fixtures.support import create_support_clinic


def test_patient_records_only_include_their_published_lab_results(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = LabService()
        request = service.request_test(
            clinic["doctor"].user_id,
            clinic["appointment"].id,
            "CBC",
        )
        service.update_status(
            clinic["lab_technician"].id, request.id, "Sample Collected"
        )
        service.update_status(clinic["lab_technician"].id, request.id, "In Progress")
        service.publish_result(
            clinic["lab_technician"].id,
            request.id,
            {"hemoglobin": "13.5"},
        )

        other_patient = create_user(ROLE_PATIENT)
        records = PatientRecordsService().get_records(clinic["patient"].id)
        other_records = PatientRecordsService().get_records(other_patient.id)

        assert len(records["lab_results"]) == 1
        assert records["lab_results"][0]["request_id"] == request.id
        assert other_records["lab_results"] == []
        assert records["reports_available"] is True
        assert records["prescriptions_available"] is True
        assert records["reports"] == []
        assert records["prescriptions"] == []

        with pytest.raises(NotFound):
            PatientRecordsService().get_records(clinic["doctor"].user_id)
