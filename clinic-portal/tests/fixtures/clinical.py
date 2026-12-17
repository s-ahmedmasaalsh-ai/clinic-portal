from datetime import datetime
from types import SimpleNamespace

import pytest

from src.extensions import db
from src.models.entities.user import ROLE_PHARMACIST
from src.models.services.clinical_service import ClinicalService
from src.models.services.dispensing_service import DispensingService, PrescriptionLine
from tests.fixtures.scheduling import create_doctor, create_request, create_user

REPORT = {"severity": "simple", "diagnosis": "Demo diagnosis", "notes": "Demo confidential notes"}


def make_visit(*, admin, patient, doctor):
    visit = create_request(patient, doctor)
    visit.confirm(datetime(2025, 1, 15, 10), admin.id, 30)
    db.session.commit()
    return visit


@pytest.fixture()
def clinical_data(app):
    from src.models.entities.user import ROLE_ADMIN

    admin = create_user(ROLE_ADMIN)
    doctor = create_doctor()
    patient = create_user()
    pharmacist = create_user(ROLE_PHARMACIST)
    other_doctor = create_doctor()
    other_patient = create_user()
    visit = make_visit(admin=admin, patient=patient, doctor=doctor)
    return SimpleNamespace(admin=admin, doctor=doctor.user, profile=doctor, patient=patient,
                           pharmacist=pharmacist, other_doctor=other_doctor.user,
                           other_profile=other_doctor, other_patient=other_patient, visit=visit)


def issue(data, stocks=(10,), quantity=5):
    clinical = ClinicalService()
    pharmacy = DispensingService()
    clinical.save_report(data.doctor, data.visit.id, **REPORT)
    medicines = [pharmacy.add_medicine(data.pharmacist, name=f"Demo Item {i}", stock_quantity=stock)
                 for i, stock in enumerate(stocks)]
    rx = pharmacy.issue_prescription(data.doctor, data.visit.id, [
        PrescriptionLine(medicine.id, "Demo dose", 7, quantity) for medicine in medicines
    ])
    return rx, medicines
