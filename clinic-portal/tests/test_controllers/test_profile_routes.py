import pytest

from src.extensions import db
from src.models.entities.user import Doctor, User
from tests.fixtures.scheduling import create_clinic, create_specialty, login


@pytest.fixture()
def clinic(app):
    with app.app_context():
        return create_clinic()


def test_profile_requires_a_doctor(app, clinic):
    anonymous = app.test_client()
    assert anonymous.get("/doctor/profile").status_code == 302
    assert "/auth/login" in anonymous.get("/doctor/profile").headers["Location"]

    with app.app_context():
        patient_email = clinic["patient"].email
        admin_email = clinic["admin"].email

    for email in (patient_email, admin_email):
        client = app.test_client()
        login(client, email)
        assert client.get("/doctor/profile").status_code == 403
        assert client.post("/doctor/profile", data={"name": "Nope"}).status_code == 403


def test_doctor_sees_their_profile_prefilled(client, app, clinic):
    with app.app_context():
        login(client, clinic["doctor"].user.email)
        doctor_name = clinic["doctor"].user.name

    page = client.get("/doctor/profile")

    assert page.status_code == 200
    assert doctor_name.encode() in page.data
    assert b"Experienced test physician." in page.data
    assert b"Cardiology" in page.data


def test_doctor_updates_profile_and_patients_see_it(client, app, clinic):
    with app.app_context():
        dermatology = create_specialty("Dermatology")
        db.session.commit()
        doctor_id = clinic["doctor"].user_id
        dermatology_id = dermatology.id
        login(client, clinic["doctor"].user.email)

    response = client.post(
        "/doctor/profile",
        data={
            "name": "Ahmed Samir",
            "phone": "0100 555 5555",
            "specialty_id": dermatology_id,
            "bio": "Skin and laser clinic, ten years of practice.",
        },
    )

    assert response.status_code == 302

    with app.app_context():
        doctor = db.session.get(Doctor, doctor_id)
        assert doctor.bio == "Skin and laser clinic, ten years of practice."
        assert doctor.specialty_id == dermatology_id
        assert db.session.get(User, doctor_id).name == "Ahmed Samir"

    patient_client = app.test_client()
    with app.app_context():
        login(patient_client, clinic["patient"].email)

    book_page = patient_client.get("/appointments/book")

    assert book_page.status_code == 200
    assert b"Ahmed Samir" in book_page.data
    assert b"Skin and laser clinic" in book_page.data
    assert b"Dermatology" in book_page.data


def test_profile_rejects_an_empty_name(client, app, clinic):
    with app.app_context():
        login(client, clinic["doctor"].user.email)
        specialty_id = clinic["specialty"].id

    response = client.post(
        "/doctor/profile",
        data={"name": "   ", "phone": "", "specialty_id": specialty_id, "bio": ""},
    )

    assert response.status_code == 200
    assert b"field-errors" in response.data


def test_profile_rejects_an_unknown_specialty(client, app, clinic):
    with app.app_context():
        login(client, clinic["doctor"].user.email)

    response = client.post(
        "/doctor/profile",
        data={"name": "Dr. Test", "phone": "", "specialty_id": 0, "bio": ""},
    )

    assert response.status_code == 422
    assert b"active specialty" in response.data
