from src.models.services.auth_service import AuthService


def test_login_success(client, app):
    with app.app_context():
        AuthService().register_patient(
            name="Test Patient",
            email="patient@example.com",
            password="StrongPassword123!",
        )

    response = client.post(
        "/auth/login",
        data={
            "email": "patient@example.com",
            "password": "StrongPassword123!",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Welcome, Test Patient" in response.data


def test_logout_requires_post(client, app):
    with app.app_context():
        AuthService().register_patient(
            name="Test Patient",
            email="patient@example.com",
            password="StrongPassword123!",
        )

    client.post(
        "/auth/login",
        data={
            "email": "patient@example.com",
            "password": "StrongPassword123!",
        },
    )

    assert client.get("/auth/logout").status_code == 405

    response = client.post("/auth/logout", follow_redirects=True)
    assert response.status_code == 200
    assert b"Login" in response.data
