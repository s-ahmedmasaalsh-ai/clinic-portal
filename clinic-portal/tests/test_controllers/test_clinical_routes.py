from src.extensions import db
from src.models.entities.clinical import VisitReport
from src.models.services.dispensing_service import DispensingService
from tests.fixtures.clinical import REPORT, clinical_data  # noqa: F401
from tests.fixtures.scheduling import login


def test_consultation_validation_admin_follow_up_and_duplicate(
    client, clinical_data  # noqa: F811
):
    d = clinical_data
    url = f"/clinical/consultation/{d.visit.id}"
    assert client.get(url).status_code == 302
    for actor in (d.other_doctor, d.patient, d.pharmacist):
        assert login(client, actor).status_code == 302
        assert client.get(url).status_code == 403
        assert client.post(url, data=REPORT).status_code == 403
        client.post("/auth/logout")
    login(client, d.doctor)
    assert client.get("/clinical/consultation/999999").status_code == 404
    assert client.post(url, data=REPORT | {"diagnosis": ""}).status_code == 422
    assert client.post(url, data=REPORT | {"follow_up_needed": "y"}).status_code == 422
    data = REPORT | {"follow_up_needed": "y", "interval_days": "14"}
    assert client.post(url, data=data).status_code == 303
    assert client.post(url, data=data).status_code == 409
    page = client.get(url)
    assert b"Issue prescription" in page.data and b"Completed" in page.data
    assert page.headers["Cache-Control"] == "no-store"
    assert b"Open consultation" in client.get("/doctor/appointments").data
    client.post("/auth/logout")
    login(client, d.admin)
    page = client.get("/admin/schedule")
    assert (
        page.status_code == 200
        and b"14 days" in page.data
        and d.patient.name.encode() in page.data
    )
    assert REPORT["notes"].encode() not in page.data


def line(medicine_id, index=0):
    return {
        f"items-{index}-{key}": str(value)
        for key, value in {
            "medicine_id": medicine_id,
            "dose": "Demo dose",
            "duration_days": 5,
            "quantity": 4,
        }.items()
    }


def test_prescription_routes_and_history_privacy(client, clinical_data):  # noqa: F811
    d = clinical_data
    svc = DispensingService()
    med = svc.add_medicine(d.pharmacist, name="Demo Active", stock_quantity=4)
    second = svc.add_medicine(d.pharmacist, name="Demo Second", stock_quantity=0)
    inactive = svc.add_medicine(d.pharmacist, name="Demo Inactive", stock_quantity=0)
    svc.deactivate_medicine(d.pharmacist, inactive.id, version=inactive.version)
    visit_url = f"/clinical/consultation/{d.visit.id}"
    url = f"{visit_url}/prescription"
    history_url = f"/clinical/patients/{d.patient.id}/history"
    login(client, d.other_doctor)
    assert client.get(history_url).status_code == 403
    assert client.get(url).status_code == 403
    client.post("/auth/logout")
    login(client, d.doctor)
    assert client.get(url).status_code == 409
    assert client.post(visit_url, data=REPORT).status_code == 303
    page = client.get(url)
    assert b"Demo Active" in page.data and b"Demo Inactive" not in page.data
    for payload in (
        {},
        line(999999),
        line(inactive.id),
        line(med.id) | line(med.id, 1),
    ):
        assert client.post(url, data=payload).status_code == 422
    assert client.post(url, data=line(med.id) | line(second.id, 2)).status_code == 303
    assert client.post(url, data=line(med.id)).status_code == 409
    page = client.get(history_url)
    assert page.status_code == 200
    for text in (
        REPORT["notes"],
        "Demo Active",
        "Demo Second",
        "No published lab results.",
        "New",
    ):
        assert text.encode() in page.data
    assert (
        client.get(f"/clinical/patients/{d.other_patient.id}/history").status_code
        == 403
    )


def test_report_csrf_enforced_with_real_token(app, client, clinical_data):  # noqa: F811
    from tests.test_controllers.test_pharmacy_routes import csrf_token, login_with_csrf

    app.config["WTF_CSRF_ENABLED"] = True
    d = clinical_data
    login_with_csrf(client, d.doctor)
    url = f"/clinical/consultation/{d.visit.id}"
    assert client.post(url, data=REPORT).status_code == 400
    assert db.session.scalar(db.select(VisitReport)) is None
    assert (
        client.post(
            url, data=REPORT | {"csrf_token": csrf_token(client.get(url))}
        ).status_code
        == 303
    )
    svc = DispensingService()
    med = svc.add_medicine(d.pharmacist, name="CSRF Demo", stock_quantity=8)
    rx_url = f"{url}/prescription"
    assert client.post(rx_url, data=line(med.id)).status_code == 400
    assert (
        client.post(
            rx_url, data=line(med.id) | {"csrf_token": csrf_token(client.get(rx_url))}
        ).status_code
        == 303
    )
