from src.models.entities.user import ROLE_ADMIN, User
from src.models.services.access_guard import require_role
from src.extensions import db


def test_role_guard_denies_patient(client, app):
    # نضيف route تجريبي قبل استقبال أي request.
    @app.route("/test-admin")
    @require_role(ROLE_ADMIN)
    def test_admin_page():
        return "Admin page"

    with app.app_context():
        patient = User(
            name="Patient",
            email="patient@example.com",
            role="patient",
            account_status="active",
            failed_login_attempts=0,
        )
        patient.set_password("StrongPassword123!")
        db.session.add(patient)
        db.session.commit()

    client.post(
        "/auth/login",
        data={
            "email": "patient@example.com",
            "password": "StrongPassword123!",
        },
    )

    response = client.get("/test-admin")

    assert response.status_code == 403


def test_role_guard_allows_admin(client, app):
    @app.route("/test-admin")
    @require_role(ROLE_ADMIN)
    def test_admin_page():
        return "Admin page"

    with app.app_context():
        admin = User(
            name="Admin",
            email="admin@example.com",
            role=ROLE_ADMIN,
            account_status="active",
            failed_login_attempts=0,
        )
        admin.set_password("StrongPassword123!")
        db.session.add(admin)
        db.session.commit()

    client.post(
        "/auth/login",
        data={
            "email": "admin@example.com",
            "password": "StrongPassword123!",
        },
    )

    response = client.get("/test-admin")

    assert response.status_code == 200
    assert b"Admin page" in response.data
