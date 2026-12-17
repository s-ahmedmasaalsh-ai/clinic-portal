import csv
import json
from io import StringIO

from flask import Blueprint, Response, abort, render_template
from flask_login import current_user

from src.csv_tools import safe_csv_cell
from src.exceptions import NotFound
from src.models.entities.user import ROLE_PATIENT
from src.models.services.access_guard import require_role
from src.models.services.patient_records_service import PatientRecordsService

patient_records_bp = Blueprint("patient_records", __name__)


@patient_records_bp.after_request
def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def _render_records(patient_id):
    try:
        records = PatientRecordsService().get_records(patient_id)
    except NotFound:
        abort(404)
    return render_template("patient/my_records.html", records=records)


def _patient_records_csv(records):
    rows = [["Record type", "Record ID", "Date", "Clinician", "Status", "Details"]]

    for report in records["reports"]:
        details = " | ".join(
            part
            for part in (
                (
                    f"Diagnosis: {report.get('diagnosis')}"
                    if report.get("diagnosis")
                    else ""
                ),
                f"Severity: {report.get('severity')}" if report.get("severity") else "",
                f"Notes: {report.get('notes')}" if report.get("notes") else "",
            )
            if part
        )
        rows.append(
            [
                "Visit report",
                report.get("id", ""),
                report.get("published_at") or report.get("created_at") or "",
                report.get("doctor_name", ""),
                "Published",
                details,
            ]
        )

    for prescription in records["prescriptions"]:
        items = []
        for item in prescription.get("items", []):
            label = item.get("medicine_name", item.get("name", "Medicine"))
            dose = item.get("dose", "")
            quantity = item.get("quantity")
            item_text = f"{label} — {dose}".strip(" —")
            if quantity is not None:
                item_text += f" (quantity: {quantity})"
            items.append(item_text)
        rows.append(
            [
                "Prescription",
                prescription.get("id", ""),
                prescription.get("issued_at", ""),
                "",
                prescription.get("status", ""),
                "; ".join(items),
            ]
        )

    for result in records["lab_results"]:
        values = json.dumps(
            result.get("values", {}), ensure_ascii=False, sort_keys=True, default=str
        )
        details = f"{result.get('test_name', 'Lab test')}: {values}"
        if result.get("is_critical"):
            details = f"CRITICAL — contact your doctor. {details}"
        if result.get("comments"):
            details += f" | Comments: {result['comments']}"
        rows.append(
            [
                "Lab result",
                result.get("request_id", ""),
                result.get("published_at", ""),
                result.get("doctor_name", ""),
                "Critical — published" if result.get("is_critical") else "Published",
                details,
            ]
        )

    safe_rows = [[safe_csv_cell(value) for value in row] for row in rows]
    output = StringIO(newline="")
    csv.writer(output).writerows(safe_rows)
    return output.getvalue()


def _csv_response(contents):
    response = Response(
        "\ufeff" + contents,
        content_type="text/csv; charset=utf-8",
    )
    response.headers["Content-Disposition"] = (
        'attachment; filename="my-medical-records.csv"'
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@patient_records_bp.get("/patient/records")
@require_role(ROLE_PATIENT)
def my_records():
    return _render_records(current_user.id)


@patient_records_bp.get("/patient/records/export")
@require_role(ROLE_PATIENT)
def export_my_records():
    try:
        records = PatientRecordsService().get_records(current_user.id)
    except NotFound:
        abort(404)
    return _csv_response(_patient_records_csv(records))


@patient_records_bp.get("/patient/records/<int:patient_id>")
@require_role(ROLE_PATIENT)
def patient_records(patient_id):
    if patient_id != current_user.id:
        abort(403)
    return _render_records(current_user.id)
