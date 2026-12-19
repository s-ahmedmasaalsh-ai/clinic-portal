from datetime import date, timedelta

from src.extensions import db
from src.models.entities.support import EquipmentStatus, LabStatus
from src.models.entities.user import ROLE_PATIENT, User
from src.models.services.equipment_service import EquipmentService
from src.models.services.lab_service import LabService
from tests.fixtures.scheduling import create_user, login
from tests.fixtures.support import create_support_clinic


def _email(user_id):
    return db.session.get(User, user_id).email


def test_doctor_lab_request_and_lab_technician_result_flow(app, client):
    with app.app_context():
        clinic = create_support_clinic()
        doctor_email = _email(clinic["doctor"].user_id)
        lab_technician_email = _email(clinic["lab_technician"].id)
        patient_id = clinic["patient"].id
        appointment_id = clinic["appointment"].id

    login(client, doctor_email)
    response = client.get("/doctor/labs/request")
    assert response.status_code == 200
    assert b"Request a lab test" in response.data

    response = client.post(
        "/doctor/labs/request",
        data={
            "appointment_id": str(appointment_id),
            "test_name": "CBC",
            "urgency": "Routine",
            "notes": "Fasting sample",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"CBC" in response.data

    with app.app_context():
        request = LabService().list_for_doctor(clinic["doctor"].user_id)[0]
        request_id = request.id

    client.post("/auth/logout")
    login(client, lab_technician_email)
    assert client.get("/lab/requests").status_code == 200
    response = client.post(
        f"/lab/requests/{request_id}/status",
        data={"status": LabStatus.SAMPLE_COLLECTED, "specimen_id": "ROUTE-SPEC-01"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    response = client.post(
        f"/lab/requests/{request_id}/status",
        data={"status": LabStatus.IN_PROGRESS},
        follow_redirects=True,
    )
    assert response.status_code == 200
    response = client.post(
        f"/lab/requests/{request_id}/result",
        data={"values_json": "not-json"},
    )
    assert response.status_code == 422
    response = client.post(
        f"/lab/requests/{request_id}/result",
        data={
            "values_json": '{"glucose": "92", "unit": "mg/dL"}',
            "is_critical": "y",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Published result" in response.data
    assert b"glucose" in response.data

    client.post("/auth/logout")
    login(client, doctor_email)
    doctor_labs = client.get("/doctor/labs")
    assert doctor_labs.status_code == 200
    assert b"CRITICAL" in doctor_labs.data
    assert b"Specimen custody timeline" in doctor_labs.data
    doctor_history = client.get(f"/clinical/patients/{patient_id}/history")
    assert doctor_history.status_code == 200
    assert b"CRITICAL" in doctor_history.data
    assert b"Specimen received" in doctor_history.data

    client.post("/auth/logout")
    with app.app_context():
        patient_email = _email(patient_id)
    login(client, patient_email)
    response = client.get("/patient/records")
    assert response.status_code == 200
    assert b"glucose" in response.data
    assert b"Critical result" in response.data
    assert b"ROUTE-SPEC-01" in response.data
    assert b"Specimen received" in response.data


def test_equipment_request_and_manager_update_flow(app, client):
    with app.app_context():
        clinic = create_support_clinic()
        doctor_email = _email(clinic["doctor"].user_id)
        manager_email = _email(clinic["equipment_manager"].id)
        patient_id = clinic["patient"].id

    login(client, doctor_email)
    response = client.post(
        "/doctor/equipment/request",
        data={
            "item_name": "ECG machine",
            "quantity": "1",
            "urgency": "Urgent",
            "patient_id": str(patient_id),
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"ECG machine" in response.data

    with app.app_context():
        request = EquipmentService().list_for_doctor(
            db.session.query(User).filter_by(email=doctor_email).one().id
        )[0]
        request_id = request.id

    client.post("/auth/logout")
    login(client, manager_email)
    assert client.get("/equipment/requests").status_code == 200
    response = client.post(
        f"/equipment/requests/{request_id}/status",
        data={
            "status": EquipmentStatus.PREPARED,
            "expected_date": (date.today() + timedelta(days=3)).isoformat(),
            "manager_note": "Ready for use",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Prepared" in response.data


def test_records_and_audit_routes_reject_other_roles_and_other_patients(app, client):
    with app.app_context():
        clinic = create_support_clinic()
        patient_email = _email(clinic["patient"].id)
        admin_email = _email(clinic["admin"].id)
        doctor_email = _email(clinic["doctor"].user_id)
        other_patient = create_user(ROLE_PATIENT)
        other_patient_id = other_patient.id

    login(client, patient_email)
    assert client.get(f"/patient/records/{other_patient_id}").status_code == 403
    assert client.get("/admin/audit-log").status_code == 403
    assert client.get("/lab/requests").status_code == 403
    assert client.get("/equipment/requests").status_code == 403

    client.post("/auth/logout")
    login(client, admin_email)
    response = client.get("/admin/audit-log?action=login")
    assert response.status_code == 200
    assert b"Audit log" in response.data
    assert client.get("/admin/audit-log?start_date=not-a-date").status_code == 400

    client.post("/auth/logout")
    login(client, doctor_email)
    assert client.get("/patient/records").status_code == 403


def test_navigation_shows_person3_routes_for_each_role(app, client):
    with app.app_context():
        clinic = create_support_clinic()
        accounts = [
            (_email(clinic["patient"].id), [b"/patient/records"]),
            (
                _email(clinic["doctor"].user_id),
                [b"/doctor/labs/request", b"/doctor/equipment/request"],
            ),
            (_email(clinic["lab_technician"].id), [b"/lab/requests"]),
            (_email(clinic["equipment_manager"].id), [b"/equipment/requests"]),
            (_email(clinic["admin"].id), [b"/admin/audit-log"]),
        ]

    for email, links in accounts:
        login(client, email)
        response = client.get("/dashboard")
        assert response.status_code == 200
        for link in links:
            assert link in response.data
        client.post("/auth/logout")


def test_support_post_requires_csrf_when_enabled(app, client):
    with app.app_context():
        clinic = create_support_clinic()
        doctor_email = _email(clinic["doctor"].user_id)

    login(client, doctor_email)
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post(
        "/doctor/equipment/request",
        data={
            "item_name": "ECG machine",
            "quantity": "1",
            "urgency": "Normal",
            "patient_id": "0",
        },
    )
    assert response.status_code == 400
