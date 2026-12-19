import re
from datetime import datetime, time

import pytest

from src import create_app
from src.config import TestConfig
from src.extensions import db
from src.models.entities.appointment import Appointment
from src.models.entities.user import ROLE_PATIENT, User
from src.models.services.scheduling_service import SchedulingService
from tests.fixtures.scheduling import (
    MONDAY,
    PASSWORD,
    create_clinic,
    create_request,
    fixed_clock,
    login,
)


@pytest.fixture(autouse=True)
def use_fixed_scheduling_clock(monkeypatch):
    monkeypatch.setattr(
        "src.controllers.appointment_controller.SchedulingService",
        lambda: SchedulingService(clock=fixed_clock),
    )


@pytest.fixture()
def clinic(app):
    with app.app_context():
        return create_clinic()


def dt_str(hour, minute=0, day=MONDAY):
    return datetime.combine(day, time(hour, minute)).strftime("%Y-%m-%dT%H:%M")


def confirmed(app, clinic_data, hour=10):
    service = SchedulingService(clock=fixed_clock)
    appt = service.create_request(
        patient_id=clinic_data["patient"].id,
        doctor_id=clinic_data["doctor"].user_id,
    )
    return service.schedule(
        request_id=appt.id,
        scheduled_at=datetime.combine(MONDAY, time(hour)),
        admin_id=clinic_data["admin"].id,
    )


def test_fr8_posts_require_an_admin(app, clinic):
    with app.app_context():
        appt = confirmed(app, clinic)
        appt_id = appt.id
        patient_email = clinic["patient"].email
        doctor_email = db.session.get(User, clinic["doctor"].user_id).email
        admin_email = clinic["admin"].email

    anonymous_client = app.test_client()
    for path in (
        f"/appointments/{appt_id}/cancel",
        f"/appointments/{appt_id}/reschedule",
    ):
        anonymous = anonymous_client.post(path, data={"scheduled_at": dt_str(11)})
        assert anonymous.status_code == 302
        assert "/auth/login" in anonymous.headers["Location"]

    for email in (patient_email, doctor_email):
        role_client = app.test_client()
        login(role_client, email)
        for path in (
            f"/appointments/{appt_id}/cancel",
            f"/appointments/{appt_id}/reschedule",
        ):
            response = role_client.post(path, data={"scheduled_at": dt_str(11)})
            assert response.status_code == 403
            assert b"Access denied" in response.data

    admin_client = app.test_client()
    login(admin_client, admin_email)
    assert admin_client.get("/admin/schedule").status_code == 200


def test_admin_cancels_a_confirmed_appointment(client, app, clinic):
    with app.app_context():
        appt = confirmed(app, clinic)
        appt_id = appt.id
        login(client, clinic["admin"])

    response = client.post(f"/appointments/{appt_id}/cancel")

    assert response.status_code == 302
    assert "/admin/schedule" in response.headers["Location"]

    with app.app_context():
        assert db.session.get(Appointment, appt_id).status == "Cancelled"


def test_admin_reschedules_a_confirmed_appointment(client, app, clinic):
    with app.app_context():
        appt = confirmed(app, clinic)
        appt_id = appt.id
        login(client, clinic["admin"])

    response = client.post(
        f"/appointments/{appt_id}/reschedule", data={"scheduled_at": dt_str(11)}
    )

    assert response.status_code == 302
    assert "/admin/schedule" in response.headers["Location"]

    with app.app_context():
        moved = db.session.get(Appointment, appt_id)
        assert moved.scheduled_at == datetime.combine(MONDAY, time(11))
        assert moved.status == "Confirmed"


def test_fr8_rejects_completed_conflicting_and_invalid_requests(client, app, clinic):
    with app.app_context():
        done = confirmed(app, clinic)
        done.mark_completed()
        moving = confirmed(app, clinic, hour=9)
        db.session.commit()
        done_id = done.id
        moving_id = moving.id
        login(client, clinic["admin"])

    completed = client.post(f"/appointments/{done_id}/cancel")
    assert completed.status_code == 409
    assert b"Only a confirmed appointment" in completed.data

    conflict = client.post(
        f"/appointments/{moving_id}/reschedule", data={"scheduled_at": dt_str(10)}
    )
    assert conflict.status_code == 409
    assert b"Time already booked" in conflict.data

    outside = client.post(
        f"/appointments/{moving_id}/reschedule", data={"scheduled_at": dt_str(8)}
    )
    assert outside.status_code == 422
    assert b"working hours" in outside.data

    invalid = client.post(
        f"/appointments/{moving_id}/reschedule", data={"scheduled_at": "not-a-time"}
    )
    assert invalid.status_code == 422

    missing = client.post("/appointments/99999/cancel")
    assert missing.status_code == 404

    with app.app_context():
        assert db.session.get(Appointment, done_id).status == "Completed"
        assert db.session.get(Appointment, moving_id).status == "Confirmed"


def test_admin_calendar_shows_the_fr8_section(client, app, clinic):
    with app.app_context():
        appt = confirmed(app, clinic)
        appt_id = appt.id
        patient_name = clinic["patient"].name.encode()
        login(client, clinic["admin"])

    page = client.get("/admin/schedule")
    assert page.status_code == 200
    assert b"Confirmed appointments (FR8)" in page.data
    assert patient_name in page.data
    assert f"/appointments/{appt_id}/cancel".encode() in page.data
    assert f"/appointments/{appt_id}/reschedule".encode() in page.data


def test_admin_calendar_shows_an_empty_fr8_state(client, app, clinic):
    with app.app_context():
        create_request(clinic["patient"], clinic["doctor"], reason="Needs ECG")
        db.session.commit()
        login(client, clinic["admin"])

    page = client.get("/admin/schedule")
    assert page.status_code == 200
    assert b"No confirmed appointments to cancel or reschedule." in page.data


def test_fr8_posts_are_csrf_protected():
    class CSRFOpenConfig(TestConfig):
        WTF_CSRF_ENABLED = True

    csrf_app = create_app(CSRFOpenConfig)
    with csrf_app.app_context():
        db.create_all()
        clinic = create_clinic()
        appt = confirmed(csrf_app, clinic)
        appt_id = appt.id
        admin_email = clinic["admin"].email
        patient_email = clinic["patient"].email

    csrf_client = csrf_app.test_client()

    def get_token(path):
        html = csrf_client.get(path).data.decode()
        return re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html).group(1)

    token = get_token("/auth/login")
    csrf_client.post(
        "/auth/login",
        data={"email": admin_email, "password": PASSWORD, "csrf_token": token},
    )

    assert csrf_client.post(f"/appointments/{appt_id}/cancel").status_code == 400
    assert (
        csrf_client.post(
            f"/appointments/{appt_id}/reschedule", data={"scheduled_at": dt_str(11)}
        ).status_code
        == 400
    )

    token = get_token("/admin/schedule")
    ok = csrf_client.post(
        f"/appointments/{appt_id}/reschedule",
        data={"scheduled_at": dt_str(11), "csrf_token": token},
    )
    assert ok.status_code == 302

    with csrf_app.app_context():
        assert db.session.get(Appointment, appt_id).scheduled_at == datetime.combine(
            MONDAY, time(11)
        )
        assert patient_email is not None
        db.session.remove()
        db.drop_all()
