import re
from datetime import datetime, time, timedelta

import pytest

from src import create_app
from src.config import TestConfig
from src.extensions import db
from src.models.entities.appointment import Appointment, Notification
from src.models.entities.user import ROLE_DOCTOR, ROLE_PATIENT
from src.services.scheduling_service import SchedulingService
from tests.fixtures.scheduling import (
    MONDAY,
    create_clinic,
    create_doctor,
    create_request,
    create_specialty,
    create_user,
    fixed_clock,
    login,
)


PROTECTED_GETS = [
    "/appointments/book",
    "/patient/appointments",
    "/doctor/appointments",
    "/admin/schedule",
    "/appointments/api/slots?doctor_id=1",
    "/notifications",
]


def dt_str(hour, minute=0, day=MONDAY) -> str:
    return datetime.combine(day, time(hour, minute)).strftime("%Y-%m-%dT%H:%M")


@pytest.fixture()
def clinic(app):
    with app.app_context():
        return create_clinic()


# ==================== Authentication & role matrix (NFR1) ====================

@pytest.mark.parametrize("path", PROTECTED_GETS)
def test_anonymous_users_redirected_to_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_anonymous_post_redirected_to_login(client):
    response = client.post("/appointments/request", data={"doctor_id": 1})
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize(
    ("role_key", "path"),
    [
        ("patient", "/admin/schedule"),
        ("patient", "/doctor/appointments"),
        ("patient", "/appointments/api/slots?doctor_id=1"),
        ("doctor", "/appointments/book"),
        ("doctor", "/patient/appointments"),
        ("doctor", "/admin/schedule"),
        ("admin", "/appointments/book"),
        ("admin", "/patient/appointments"),
        ("admin", "/doctor/appointments"),
    ],
)
def test_role_matrix_denies_cross_role_pages(client, app, clinic, role_key, path):
    with app.app_context():
        if role_key == "doctor":
            from src.models.entities.user import User
            email = db.session.get(User, clinic["doctor"].user_id).email
        else:
            email = clinic[role_key].email
    login(client, email)
    response = client.get(path)
    assert response.status_code == 403
    assert b"Access denied" in response.data


def test_seeded_clinic_test_email_can_log_in(client, app):
    with app.app_context():
        patient = create_user(ROLE_PATIENT, email="demo.patient@clinic.test")
        db.session.commit()
        response = login(client, patient)
        assert response.status_code == 302
        page = client.get("/dashboard")
        assert patient.name.encode() in page.data


# ==================== FR4 & FR5 routes ====================

def test_book_page_lists_doctors_filters_specialty_and_empty_state(client, app, clinic):
    with app.app_context():
        empty_spec = create_specialty("EmptySpec")
        other_doc = create_doctor(specialty=create_specialty("Skin"))
        db.session.commit()
        login(client, clinic["patient"])
        doc_name = clinic["doctor"].user.name.encode()
        other_name = other_doc.user.name.encode()
        cardio_id = clinic["specialty"].id
        empty_id = empty_spec.id

    all_page = client.get("/appointments/book")
    assert all_page.status_code == 200
    assert doc_name in all_page.data and other_name in all_page.data

    filtered = client.get(f"/appointments/book?specialty_id={cardio_id}")
    assert doc_name in filtered.data and other_name not in filtered.data

    empty = client.get(f"/appointments/book?specialty_id={empty_id}")
    assert empty.status_code == 200
    assert b"No doctors available" in empty.data

    assert client.get("/appointments/book?specialty_id=99999").status_code == 404
    # Invalid specialty query string is ignored gracefully as "all".
    assert client.get("/appointments/book?specialty_id=abc").status_code == 200


def test_request_appointment_success_duplicate_validation_and_no_spoofing(client, app, clinic):
    with app.app_context():
        other_patient = create_user(ROLE_PATIENT, name="Victim Patient")
        db.session.commit()
        login(client, clinic["patient"])
        doctor_id = clinic["doctor"].user_id
        patient_id = clinic["patient"].id
        other_patient_id = other_patient.id

    ok = client.post(
        "/appointments/request",
        data={
            "doctor_id": doctor_id,
            "patient_id": other_patient_id,  # محاولة تزوير المريض يجب تجاهلها
            "reason": "Palpitations",
        },
    )
    assert ok.status_code == 302
    assert ok.headers["Location"].endswith("/patient/appointments")

    duplicate = client.post("/appointments/request", data={"doctor_id": doctor_id})
    assert duplicate.status_code == 409
    assert b"pending request (#1)" in duplicate.data
    assert b"Palpitations" not in duplicate.data  # لم يُحفظ الطلب المكرر

    missing_doctor = client.post("/appointments/request", data={"reason": "x"})
    assert missing_doctor.status_code == 422

    too_long = client.post(
        "/appointments/request", data={"doctor_id": doctor_id, "reason": "x" * 501}
    )
    assert too_long.status_code == 422

    not_found = client.post("/appointments/request", data={"doctor_id": 99999})
    assert not_found.status_code == 404

    with app.app_context():
        saved = db.session.execute(db.select(Appointment)).scalars().all()
        assert len(saved) == 1
        assert saved[0].patient_id == patient_id  # هوية الجلسة وليس الفورم


# ==================== FR6 & FR10 routes ====================

def test_admin_schedule_page_shows_queue_calendar_and_followup_empty_state(client, app, clinic):
    with app.app_context():
        create_request(clinic["patient"], clinic["doctor"], reason="Needs ECG")
        db.session.commit()
        login(client, clinic["admin"])
        doctor_id = clinic["doctor"].user_id

    response = client.get(
        f"/admin/schedule?request_id=1&doctor_id={doctor_id}&date={MONDAY.isoformat()}"
    )
    assert response.status_code == 200
    assert b"Needs ECG" in response.data
    assert b"No open follow-up requests." in response.data
    assert b"Working hours:" in response.data
    assert b"data-slot=" in response.data

    assert client.get("/admin/schedule?date=not-a-date").status_code == 400


def test_schedule_route_success_then_conflict_then_working_hours_then_illegal(client, app, clinic):
    with app.app_context():
        second_patient = create_user(ROLE_PATIENT)
        r1 = create_request(clinic["patient"], clinic["doctor"])
        r2 = create_request(second_patient, clinic["doctor"])
        db.session.commit()
        login(client, clinic["admin"])
        r1_id, r2_id = r1.id, r2.id

    ok = client.post(
        "/appointments/schedule",
        data={"request_id": r1_id, "scheduled_at": dt_str(10, 0)},
    )
    assert ok.status_code == 302

    conflict = client.post(
        "/appointments/schedule",
        data={"request_id": r2_id, "scheduled_at": dt_str(10, 15)},
    )
    assert conflict.status_code == 409
    assert b"Time already booked" in conflict.data

    outside = client.post(
        "/appointments/schedule",
        data={"request_id": r2_id, "scheduled_at": dt_str(8, 0)},
    )
    assert outside.status_code == 422
    assert b"working hours" in outside.data

    past = client.post(
        "/appointments/schedule",
        data={"request_id": r2_id, "scheduled_at": "2020-01-01T10:00"},
    )
    assert past.status_code == 422

    bad_format = client.post(
        "/appointments/schedule",
        data={"request_id": r2_id, "scheduled_at": "not-a-datetime"},
    )
    assert bad_format.status_code == 422

    already_done = client.post(
        "/appointments/schedule",
        data={"request_id": r1_id, "scheduled_at": dt_str(11, 0)},
    )
    assert already_done.status_code == 409
    assert b"Only Requested appointments" in already_done.data

    missing = client.post(
        "/appointments/schedule",
        data={"request_id": 99999, "scheduled_at": dt_str(11, 0)},
    )
    assert missing.status_code == 404


def test_slots_api_permissions_and_payload(client, app, clinic):
    with app.app_context():
        other_doc = create_doctor(specialty=clinic["specialty"])
        appt = create_request(clinic["patient"], clinic["doctor"])
        appt.confirm(
            scheduled_at=datetime.combine(MONDAY, time(10)),
            admin_id=clinic["admin"].id,
            duration_minutes=30,
        )
        db.session.commit()
        from src.models.entities.user import User
        doctor_email = db.session.get(User, clinic["doctor"].user_id).email
        doc_id = clinic["doctor"].user_id
        other_doc_id = other_doc.user_id

    login(client, clinic["admin"])
    res = client.get(f"/appointments/api/slots?doctor_id={doc_id}&date={MONDAY.isoformat()}")
    assert res.status_code == 200
    payload = res.get_json()
    assert payload["slots"] == ["09:00", "09:30", "10:30", "11:00", "11:30"] or [
        s[-5:] for s in payload["slots"]
    ] == ["09:00", "09:30", "10:30", "11:00", "11:30"]
    assert client.get("/appointments/api/slots").status_code == 400
    assert client.get(f"/appointments/api/slots?doctor_id={doc_id}&date=bad").status_code == 400
    assert client.get(f"/appointments/api/slots?doctor_id=99999&date={MONDAY.isoformat()}").status_code == 404

    client.post("/auth/logout")
    login(client, doctor_email)
    assert client.get(
        f"/appointments/api/slots?doctor_id={doc_id}&date={MONDAY.isoformat()}"
    ).status_code == 200
    assert client.get(
        f"/appointments/api/slots?doctor_id={other_doc_id}&date={MONDAY.isoformat()}"
    ).status_code == 403


# ==================== FR7 routes & clinical link gating ====================

def test_patient_and_doctor_views_empty_populated_and_isolated(client, app, clinic):
    with app.app_context():
        stranger = create_user(ROLE_PATIENT, name="Stranger SecretName")
        create_request(stranger, clinic["doctor"], reason="ConfidentialStrangerReason")
        db.session.commit()
        from src.models.entities.user import User
        doctor_email = db.session.get(User, clinic["doctor"].user_id).email

    login(client, clinic["patient"])
    empty = client.get("/patient/appointments")
    assert empty.status_code == 200 and b"No appointments yet" in empty.data

    with app.app_context():
        appt = create_request(clinic["patient"], clinic["doctor"], reason="MyOwnReason")
        appt.confirm(
            scheduled_at=datetime.combine(MONDAY, time(9)),
            admin_id=clinic["admin"].id,
            duration_minutes=30,
        )
        db.session.commit()

    mine = client.get("/patient/appointments")
    assert clinic["doctor"].user.name.encode() in mine.data
    assert b"Confirmed" in mine.data
    assert b"ConfidentialStrangerReason" not in mine.data
    client.post("/auth/logout")

    login(client, doctor_email)
    doc_page = client.get(f"/doctor/appointments?date={MONDAY.isoformat()}")
    assert doc_page.status_code == 200
    assert b"MyOwnReason" in doc_page.data
    assert b"ConfidentialStrangerReason" not in doc_page.data
    # موديول clinical غير مسجل بعد -> لا يظهر رابط مكسور.
    assert b"/clinical/consultation/" not in doc_page.data


def test_doctor_view_shows_consultation_link_only_when_clinical_registered(app, client, clinic):
    @app.route("/clinical/consultation/<int:appt_id>", endpoint="clinical.consultation")
    def _stub_consultation(appt_id):
        return f"consult {appt_id}"

    with app.app_context():
        appt = create_request(clinic["patient"], clinic["doctor"])
        appt.confirm(
            scheduled_at=datetime.combine(MONDAY, time(9)),
            admin_id=clinic["admin"].id,
            duration_minutes=30,
        )
        db.session.commit()
        from src.models.entities.user import User
        doctor_email = db.session.get(User, clinic["doctor"].user_id).email
    login(client, doctor_email)

    page = client.get("/doctor/appointments")
    assert b"/clinical/consultation/" in page.data


# ==================== Notifications & CSRF ====================

def test_notification_routes_mark_read_and_forbid_other_users(client, app, clinic):
    with app.app_context():
        SchedulingService().create_request(
            patient_id=clinic["patient"].id, doctor_id=clinic["doctor"].user_id
        )
        note = db.session.execute(
            db.select(Notification).where(Notification.user_id == clinic["admin"].id)
        ).scalar_one()
        note_id = note.id
        login(client, clinic["admin"])

    page = client.get("/notifications?filter=unread")
    assert page.status_code == 200 and b"New appointment request" in page.data

    done = client.post(f"/notifications/{note_id}/read")
    assert done.status_code == 302
    unread_page = client.get("/notifications?filter=unread")
    assert b"No notifications to show." in unread_page.data

    # Doctor's notification cannot be marked read by Admin.
    with app.app_context():
        doc_note = db.session.execute(
            db.select(Notification).where(Notification.user_id == clinic["doctor"].user_id)
        ).scalars().first()
        doc_note_id = doc_note.id
    assert client.post(f"/notifications/{doc_note_id}/read").status_code == 404

    with app.app_context():
        extra_patient = create_user(ROLE_PATIENT)
        SchedulingService().create_request(
            patient_id=extra_patient.id, doctor_id=clinic["doctor"].user_id
        )
    assert client.post("/notifications/read-all").status_code == 302
    assert b"No notifications to show." in client.get("/notifications?filter=unread").data


def test_csrf_enforced_on_scheduling_posts_when_enabled():
    class CSRFOpenConfig(TestConfig):
        WTF_CSRF_ENABLED = True

    csrf_app = create_app(CSRFOpenConfig)
    with csrf_app.app_context():
        db.create_all()
        clinic = create_clinic()
        patient_email = clinic["patient"].email
        admin_email = clinic["admin"].email
        doc_id = clinic["doctor"].user_id
        from tests.fixtures.scheduling import PASSWORD

    csrf_client = csrf_app.test_client()

    def get_token(path):
        html = csrf_client.get(path).data.decode()
        return re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html).group(1)

    # Tokenless POST is rejected even before login.
    assert csrf_client.post("/appointments/request", data={"doctor_id": doc_id}).status_code in (302, 400)

    token = get_token("/auth/login")
    csrf_client.post(
        "/auth/login",
        data={"email": patient_email, "password": PASSWORD, "csrf_token": token},
    )
    assert csrf_client.post("/appointments/request", data={"doctor_id": doc_id}).status_code == 400

    token = get_token("/appointments/book")
    ok = csrf_client.post(
        "/appointments/request", data={"doctor_id": doc_id, "csrf_token": token}
    )
    assert ok.status_code == 302

    with csrf_app.app_context():
        db.session.remove()
        db.drop_all()


def test_https_proxy_iframe_login_keeps_session_cookie():
    """يتأكد إن الكوكي SameSite=None; Secure يشتغل ورا بروكسي HTTPS بدون 400."""

    class ProxyConfig(TestConfig):
        WTF_CSRF_ENABLED = True
        BEHIND_PROXY = True
        SESSION_COOKIE_SECURE = True
        SESSION_COOKIE_SAMESITE = "None"

    proxy_app = create_app(ProxyConfig)
    with proxy_app.app_context():
        db.create_all()
        from tests.fixtures.scheduling import PASSWORD
        user = create_user(ROLE_PATIENT, email="proxy@clinic.test")
        db.session.commit()
        email, password = user.email, PASSWORD

    base = "https://5000-preview.e2b.app"
    proxy_client = proxy_app.test_client()
    login_page = proxy_client.get("/auth/login", base_url=base)
    cookie_header = login_page.headers["Set-Cookie"]
    assert "Secure" in cookie_header and "SameSite=None" in cookie_header

    token = re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"', login_page.data.decode()
    ).group(1)
    response = proxy_client.post(
        "/auth/login",
        base_url=base,
        headers={"Referer": f"{base}/auth/login"},
        data={"email": email, "password": password, "csrf_token": token},
    )
    assert response.status_code == 302
    dashboard = proxy_client.get("/dashboard", base_url=base)
    assert dashboard.status_code == 200

    with proxy_app.app_context():
        db.session.remove()
        db.drop_all()
