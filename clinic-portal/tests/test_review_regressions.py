from datetime import datetime

import pytest

from deployment import seed
from src.exceptions import IllegalTransition, ValidationError
from src.extensions import db
from src.models.entities.appointment import AppointmentStatus, Notification
from src.models.entities.clinical import VisitReport
from src.models.entities.support import MAX_EQUIPMENT_QUANTITY
from src.models.entities.user import AuditLog, Doctor, User
from src.models.services.clinical_service import ClinicalService
from src.models.services.dispensing_service import DispensingService
from src.models.services.equipment_service import EquipmentService
from src.models.services.lab_service import LabService
from src.models.services.scheduling_service import SchedulingService
from tests.fixtures.clinical import REPORT, clinical_data, issue
from tests.fixtures.scheduling import (
    MONDAY,
    NOW,
    create_clinic,
    create_user,
    fixed_clock,
    login,
)
from tests.fixtures.support import create_support_clinic


def test_suspension_invalidates_an_existing_session(client, app):
    with app.app_context():
        user = create_user()
        user_id = user.id
        email = user.email
        db.session.commit()

    assert login(client, email).status_code == 302
    assert client.get("/dashboard").status_code == 200

    with app.app_context():
        user = db.session.get(User, user_id)
        user.account_status = "suspended"
        db.session.commit()

    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
    assert client.get("/notifications").status_code == 302


def test_future_visit_cannot_receive_a_report(clinical_data):
    data = clinical_data
    data.visit.scheduled_at = datetime(2999, 1, 1, 10)
    db.session.commit()
    service = ClinicalService(clock=lambda: datetime(2026, 1, 1, 9))

    with pytest.raises(IllegalTransition, match="before the appointment starts"):
        service.save_report(data.doctor, data.visit.id, **REPORT)

    assert data.visit.status == AppointmentStatus.CONFIRMED
    assert db.session.scalars(db.select(VisitReport)).all() == []


@pytest.mark.parametrize("duration", [0, -5, "30", True])
def test_invalid_consultation_duration_returns_no_slots(duration):
    doctor = Doctor(consultation_minutes=duration)
    assert doctor.available_slots(MONDAY, now=NOW) == []


def test_notification_bodies_respect_database_limit(app):
    with app.app_context():
        data = create_clinic()
        patient = db.session.get(User, data["patient"].id)
        doctor = db.session.get(User, data["doctor"].user_id)
        patient.name = "P" * 120
        doctor.name = "D" * 120
        db.session.commit()

        SchedulingService(clock=fixed_clock).create_request(
            patient_id=patient.id,
            doctor_id=doctor.id,
        )
        notes = db.session.scalars(db.select(Notification)).all()
        assert notes
        assert all(len(note.title) <= 120 for note in notes)
        assert all(len(note.body) <= 255 for note in notes)
        assert any("Request #" in note.body for note in notes)

        bounded = Notification.build(patient.id, "T" * 200, "B" * 300)
        assert len(bounded.title) == 120
        assert len(bounded.body) == 255


def test_completed_lab_result_remains_in_technician_queue(app):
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

        queue = service.get_queue(clinic["lab_technician"].id)
        assert request.id in {item.id for item in queue}
        queued = next(item for item in queue if item.id == request.id)
        assert queued.result is not None


def test_equipment_quantity_has_an_upper_bound(app):
    with app.app_context():
        clinic = create_support_clinic()
        with pytest.raises(ValidationError, match="between 1 and"):
            EquipmentService().create_request(
                clinic["doctor"].user_id,
                "ECG machine",
                MAX_EQUIPMENT_QUANTITY + 1,
            )


def test_clinical_and_pharmacy_writes_are_audited(clinical_data):
    data = clinical_data
    rx, _ = issue(data)
    DispensingService().process_prescription(
        data.pharmacist,
        rx.id,
        {rx.items[0].id: rx.items[0].quantity},
    )
    actions = set(db.session.scalars(db.select(AuditLog.action)).all())
    assert {
        "visit_report_saved",
        "medicine_added",
        "prescription_issued",
        "prescription_processed",
    } <= actions


def test_seed_requires_explicit_opt_in(app, monkeypatch):
    app.config["ALLOW_DEMO_SEED"] = False
    monkeypatch.setattr(seed, "create_app", lambda: app)
    with pytest.raises(RuntimeError, match="Refusing to create demo accounts"):
        seed.main()


def test_future_visit_form_is_hidden(client, clinical_data):
    data = clinical_data
    data.visit.scheduled_at = datetime(2999, 1, 1, 10)
    db.session.commit()
    login(client, data.doctor)

    response = client.get(f"/clinical/consultation/{data.visit.id}")
    assert response.status_code == 200
    assert b"Save report and complete visit" not in response.data
    assert b"unavailable until the appointment starts" in response.data


def test_appointment_pages_are_not_cacheable(client, app):
    with app.app_context():
        patient = create_user()
        email = patient.email
        db.session.commit()
    login(client, email)
    for path in ("/patient/appointments", "/notifications"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
