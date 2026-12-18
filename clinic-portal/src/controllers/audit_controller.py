import csv
from io import StringIO

from flask import Blueprint, Response, render_template, request

from src.csv_tools import safe_csv_cell
from src.exceptions import ValidationError
from src.models.entities.user import ROLE_ADMIN
from src.models.services.access_guard import require_role
from src.models.services.audit_service import AuditService

audit_bp = Blueprint("audit", __name__)


@audit_bp.after_request
def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def _audit_filters():
    return {
        "action": request.args.get("action", ""),
        "entity": request.args.get("entity", ""),
        "actor": request.args.get("actor", ""),
        "start_date": request.args.get("start_date", ""),
        "end_date": request.args.get("end_date", ""),
    }


def _audit_csv(entries):
    output = StringIO(newline="")
    rows = [
        [
            "Audit ID",
            "User ID",
            "Actor",
            "Email",
            "Action",
            "Entity",
            "Entity ID",
            "IP address",
            "Created at",
        ]
    ]
    for entry in entries:
        rows.append(
            [
                entry["id"],
                entry["user_id"],
                entry["actor_name"],
                entry["actor_email"],
                entry["action"],
                entry["entity"],
                entry["entity_id"],
                entry["ip_address"],
                entry["created_at"],
            ]
        )
    csv.writer(output).writerows(
        [[safe_csv_cell(value) for value in row] for row in rows]
    )
    return output.getvalue()


def _csv_response(contents, filename):
    response = Response(
        "\ufeff" + contents,
        content_type="text/csv; charset=utf-8",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@audit_bp.get("/admin/audit-log")
@require_role(ROLE_ADMIN)
def audit_log():
    filters = _audit_filters()
    try:
        result = AuditService().list_entries(
            **filters,
            page=request.args.get("page", 1),
        )
    except ValidationError as exc:
        return (
            render_template(
                "admin/audit_log.html",
                entries=[],
                total=0,
                page=1,
                pages=1,
                filters=filters,
                error_message=str(exc),
            ),
            400,
        )
    return render_template("admin/audit_log.html", **result)


@audit_bp.get("/admin/audit-log/export")
@require_role(ROLE_ADMIN)
def export_audit_log():
    try:
        entries = AuditService(per_page=500).export_entries(
            **_audit_filters(), max_rows=10_000
        )
    except ValidationError as exc:
        return Response(
            str(exc),
            status=400,
            content_type="text/plain; charset=utf-8",
        )
    return _csv_response(_audit_csv(entries), "audit-log-export.csv")
