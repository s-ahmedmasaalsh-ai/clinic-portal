import re
from datetime import datetime, time

import pytest

from src import create_app
from src.config import TestConfig
from src.extensions import db
from src.models.entities.user import (
    ROLE_DOCTOR,
    ROLE_PATIENT,
    ROLE_PHARMACIST,
    User,
)
from src.models.services.scheduling_service import SchedulingService
from tests.fixtures.scheduling import (
    MONDAY,
    PASSWORD,
    create_clinic,
    fixed_clock,
    login,
)


@pytest.fixture()
def clinic(app):
    with app.app_context():
        return create_clinic()


def new_account_data(**overrides):
    data = {
        "name": "Staff One",
        "email": "staff.one@clinic.test",
        "role": ROLE_PHARMACIST,
        "phone": "0100 000 0000",
        "password": PASSWORD,
        "specialty_id": 0,
        "clinic_room": "",
        "consultation_minutes": "",
    }
    data.update(overrides)
    return data


def test_account_pages_require_an_admin(app, clinic):
    anonymous = app.test_client()
    assert anonymous.get("/admin/users").status_code == 302
    assert "/auth/login" in anonymous.get("/admin/users").headers["Location"]

    with app.app_context():
        patient_email = clinic["patient"].email
        doctor_email = clinic["doctor"].user.email

    for email in (patient_email, doctor_email):
        client = app.test_client()
        login(client, email)
        assert client.get("/admin/users").status_code == 403
        assert client.post("/admin/users/new", data=new_account_data()).status_code == 403


def test_admin_sees_the_account_list(client, app, clinic):
    with app.app_context():
        admin_email = clinic["admin"].email
        patient_email = clinic["patient"].email
        login(client, admin_email)

    page = client.get("/admin/users")

    assert page.status_code == 200
    assert b"Accounts" in page.data
    assert patient_email.encode() in page.data
    assert b"Cardiology" in page.data


def test_admin_filters_accounts_by_role(client, app, clinic):
    with app.app_context():
        login(client, clinic["admin"].email)
        patient_email = clinic["patient"].email
        doctor_email = clinic["doctor"].user.email

    page = client.get(f"/admin/users?role={ROLE_DOCTOR}")

    assert page.status_code == 200
    assert doctor_email.encode() in page.data
    assert patient_email.encode() not in page.data


def test_admin_creates_a_staff_account(client, app, clinic):
    with app.app_context():
        login(client, clinic["admin"].email)

    response = client.post("/admin/users/new", data=new_account_data())

    assert response.status_code == 302
    assert "/admin/users" in response.headers["Location"]

    with app.app_context():
        created = db.session.execute(
            db.select(User).where(User.email == "staff.one@clinic.test")
        ).scalar_one()
        assert created.role == ROLE_PHARMACIST
        assert created.check_password(PASSWORD)


def test_admin_creates_a_doctor_account(client, app, clinic):
    with app.app_context():
        login(client, clinic["admin"].email)
        specialty_id = clinic["specialty"].id

    response = client.post(
        "/admin/users/new",
        data=new_account_data(
            name="Dr. New",
            email="dr.new@clinic.test",
            role=ROLE_DOCTOR,
            specialty_id=specialty_id,
            clinic_room="C3",
            consultation_minutes=45,
        ),
    )

    assert response.status_code == 302

    with app.app_context():
        created = db.session.execute(
            db.select(User).where(User.email == "dr.new@clinic.test")
        ).scalar_one()
        assert created.doctor_profile.specialty_id == specialty_id
        assert created.doctor_profile.consultation_minutes == 45


def test_creating_a_duplicate_email_shows_an_error(client, app, clinic):
    with app.app_context():
        login(client, clinic["admin"].email)
        existing = clinic["patient"].email

    response = client.post(
        "/admin/users/new",
        data=new_account_data(email=existing),
    )

    assert response.status_code == 422
    assert b"Email is already registered" in response.data


def test_admin_edits_and_suspends_an_account(client, app, clinic):
    with app.app_context():
        login(client, clinic["admin"].email)
        patient_id = clinic["patient"].id

    response = client.post(
        f"/admin/users/{patient_id}/edit",
        data={
            "name": "Renamed Patient",
            "email": "renamed.patient@clinic.test",
            "phone": "0111 111 1111",
            "account_status": "suspended",
            "specialty_id": 0,
            "clinic_room": "",
            "consultation_minutes": "",
        },
    )

    assert response.status_code == 302

    with app.app_context():
        refreshed = db.session.get(User, patient_id)
        assert refreshed.name == "Renamed Patient"
        assert refreshed.account_status == "suspended"


def test_admin_deletes_a_fresh_account(client, app, clinic):
    with app.app_context():
        login(client, clinic["admin"].email)

    client.post("/admin/users/new", data=new_account_data())

    with app.app_context():
        account_id = db.session.execute(
            db.select(User.id).where(User.email == "staff.one@clinic.test")
        ).scalar_one()

    response = client.post(f"/admin/users/{account_id}/delete")

    assert response.status_code == 302

    with app.app_context():
        assert db.session.get(User, account_id) is None


def test_deleting_a_doctor_with_appointments_is_blocked(client, app, clinic):
    with app.app_context():
        login(client, clinic["admin"].email)
        doctor_id = clinic["doctor"].user_id
        SchedulingService(clock=fixed_clock).create_request(
            patient_id=clinic["patient"].id,
            doctor_id=doctor_id,
        )

    response = client.post(f"/admin/users/{doctor_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"open or upcoming" in response.data

    with app.app_context():
        assert db.session.get(User, doctor_id) is not None


def test_admin_cannot_delete_their_own_account(client, app, clinic):
    with app.app_context():
        login(client, clinic["admin"].email)
        admin_id = clinic["admin"].id

    response = client.post(f"/admin/users/{admin_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"your own account" in response.data

    with app.app_context():
        assert db.session.get(User, admin_id) is not None


def test_account_posts_are_csrf_protected():
    class CSRFConfig(TestConfig):
        WTF_CSRF_ENABLED = True

    csrf_app = create_app(CSRFConfig)
    with csrf_app.app_context():
        db.create_all()
        clinic = create_clinic()
        admin_email = clinic["admin"].email
        patient_id = clinic["patient"].id
        db.session.remove()

    client = csrf_app.test_client()

    def token_from(path):
        html = client.get(path).data.decode()
        return re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html).group(1)

    login_token = token_from("/auth/login")
    client.post(
        "/auth/login",
        data={"email": admin_email, "password": PASSWORD, "csrf_token": login_token},
    )

    assert client.post("/admin/users/new", data=new_account_data()).status_code == 400
    assert client.post(f"/admin/users/{patient_id}/delete").status_code == 400

    form_token = token_from("/admin/users/new")
    created = client.post(
        "/admin/users/new",
        data=new_account_data(csrf_token=form_token),
    )
    assert created.status_code == 302

    with csrf_app.app_context():
        assert db.session.execute(
            db.select(User.id).where(User.email == "staff.one@clinic.test")
        ).scalar_one()
        db.session.remove()
        db.drop_all()
