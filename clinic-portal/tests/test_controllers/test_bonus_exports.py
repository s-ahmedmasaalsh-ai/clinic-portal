import csv
from datetime import datetime
from io import StringIO

from src.extensions import db
from src.models.entities.user import ROLE_PATIENT, AuditLog
from src.models.services.lab_service import LabService
from tests.fixtures.scheduling import create_user, login
from tests.fixtures.support import create_support_clinic


def test_patient_records_csv_is_private_and_uses_a_safe_attachment(app, client):
    with app.app_context():
        clinic = create_support_clinic()
        other_patient = create_user(ROLE_PATIENT, name="Other Patient")
        patient_email = clinic["patient"].email
        other_email = other_patient.email
        request = LabService().request_test(
            doctor_id=clinic["doctor"].user_id,
            appointment_id=clinic["appointment"].id,
            test_name="CBC panel",
            urgency="Routine",
        )
        service = LabService()
        service.update_status(
            clinic["lab_technician"].id, request.id, "Sample Collected"
        )
        service.update_status(clinic["lab_technician"].id, request.id, "In Progress")
        service.publish_result(
            clinic["lab_technician"].id,
            request.id,
            {"hemoglobin": "13.8 g/dL"},
            comments='Review "within range"',
            is_critical=True,
        )

    login(client, other_email)
    other_response = client.get("/patient/records/export")
    assert other_response.status_code == 200
    assert b"CBC panel" not in other_response.data
    assert (
        'attachment; filename="my-medical-records.csv"'
        in other_response.headers["Content-Disposition"]
    )
    assert other_response.headers["Cache-Control"] == "no-store"

    client.post("/auth/logout")
    login(client, patient_email)
    response = client.get("/patient/records/export")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert b"CBC panel" in response.data
    assert "Critical — published".encode() in response.data
    assert b"hemoglobin" in response.data
    rows = list(csv.reader(StringIO(response.data.decode("utf-8-sig"))))
    assert any('Review "within range"' in row[-1] for row in rows[1:])


def test_audit_export_preserves_filters_and_neutralizes_spreadsheet_formulas(
    app, client
):
    with app.app_context():
        clinic = create_support_clinic()
        admin_email = clinic["admin"].email
        patient_email = clinic["patient"].email
        db.session.add_all(
            [
                AuditLog(
                    user_id=clinic["admin"].id,
                    action="+SUM(1,1)",
                    entity="audit_test",
                    entity_id=1,
                    created_at=datetime(2026, 12, 2, 10),
                ),
                AuditLog(
                    user_id=clinic["admin"].id,
                    action="ordinary_action",
                    entity="audit_test",
                    entity_id=2,
                    created_at=datetime(2026, 12, 1, 10),
                ),
            ]
        )
        db.session.commit()

    login(client, patient_email)
    assert client.get("/admin/audit-log/export").status_code == 403
    client.post("/auth/logout")

    login(client, admin_email)
    response = client.get("/admin/audit-log/export?action=%2BSUM")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert b"'+SUM(1,1)" in response.data
    assert b"ordinary_action" not in response.data
    assert (
        'attachment; filename="audit-log-export.csv"'
        in response.headers["Content-Disposition"]
    )
