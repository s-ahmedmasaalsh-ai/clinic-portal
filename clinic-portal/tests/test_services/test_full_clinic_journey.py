from datetime import datetime, time

import pytest

from src.exceptions import Conflict
from src.models.services.auth_service import AuthService
from src.models.services.clinical_service import ClinicalService
from src.models.services.dispensing_service import DispensingService, PrescriptionLine
from src.models.services.equipment_service import EquipmentService
from src.models.services.lab_service import LabService
from src.models.services.patient_records_service import PatientRecordsService
from src.models.services.scheduling_service import SchedulingService
from src.models.entities.support import EquipmentStatus, LabStatus
from tests.fixtures.scheduling import MONDAY, NOW, create_clinic, create_user


def test_registered_patient_clinic_journey(app):
    with app.app_context():
        clinic = create_clinic()
        patient = AuthService().register_patient(
            name="Journey Patient",
            email="journey-patient@example.com",
            password="StrongPassword123!",
        )
        pharmacist = create_user("pharmacist", name="Journey Pharmacist")
        technician = create_user("lab_technician", name="Journey Technician")
        manager = create_user("equipment_manager", name="Journey Manager")
        scheduler = SchedulingService(clock=lambda: NOW)

        first = scheduler.create_request(
            patient_id=patient.id, doctor_id=clinic["doctor"].user_id, reason="Assessment"
        )
        scheduled_at = datetime.combine(MONDAY, time(10))
        scheduled = scheduler.schedule(first.id, scheduled_at, clinic["admin"].id)

        conflicting = scheduler.create_request(
            patient_id=patient.id, doctor_id=clinic["doctor"].user_id, reason="Follow-up"
        )
        with pytest.raises(Conflict):
            scheduler.schedule(conflicting.id, scheduled_at, clinic["admin"].id)

        report = ClinicalService().save_report(
            clinic["doctor"].user,
            scheduled.id,
            severity="simple",
            diagnosis="Routine assessment",
            notes="Follow-up in two weeks.",
            follow_up_needed=True,
            interval_days=14,
        )
        pharmacy = DispensingService()
        medicine = pharmacy.add_medicine(pharmacist, name="Journey Medicine", stock_quantity=5)
        prescription = pharmacy.issue_prescription(
            clinic["doctor"].user,
            scheduled.id,
            [PrescriptionLine(medicine.id, "One daily", 7, 3)],
        )
        pharmacy.process_prescription(
            pharmacist,
            prescription.id,
            {prescription.items[0].id: 3},
        )
        assert medicine.stock_quantity == 2

        lab = LabService()
        lab_request = lab.request_test(
            clinic["doctor"].user_id, scheduled.id, "CBC", urgency="Routine"
        )
        lab.update_status(technician.id, lab_request.id, LabStatus.SAMPLE_COLLECTED, "JOURNEY-1")
        lab.update_status(technician.id, lab_request.id, LabStatus.IN_PROGRESS)
        lab.publish_result(technician.id, lab_request.id, {"hemoglobin": "Normal"})

        equipment = EquipmentService()
        equipment_request = equipment.create_request(
            clinic["doctor"].user_id,
            "Examination lamp",
            1,
            urgency="Normal",
            patient_id=patient.id,
        )
        equipment.update_status(
            manager.id, equipment_request.id, EquipmentStatus.PREPARED
        )

        records = PatientRecordsService().get_records(patient.id)
        assert report.diagnosis == records["reports"][0]["diagnosis"]
        assert records["prescriptions"][0]["status"] == "Dispensed"
        assert records["lab_results"][0]["test_name"] == "CBC"
        assert records["lab_results"][0]["values"] == {"hemoglobin": "Normal"}
