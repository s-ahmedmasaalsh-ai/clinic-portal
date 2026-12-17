from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from src.controllers.forms.clinical_forms import ReportForm
from src.controllers.forms.pharmacy_forms import PrescriptionForm
from src.exceptions import AccessDenied, Conflict, NotFound, ValidationError
from src.models.entities.user import ROLE_DOCTOR
from src.models.services.access_guard import require_role
from src.models.services.clinical_service import ClinicalService
from src.models.services.clinical_transactions import MAX_ITEMS
from src.models.services.dispensing_service import DispensingService, PrescriptionLine
from src.models.services.lab_service import LabService

clinical_bp = Blueprint("clinical", __name__, url_prefix="/clinical")


@clinical_bp.after_request
def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def abort_access(error):
    abort(403 if isinstance(error, AccessDenied) else 404)


@clinical_bp.route("/consultation/<int:appointment_id>", methods=["GET", "POST"])
@require_role(ROLE_DOCTOR)
def consultation(appointment_id):
    service = ClinicalService()
    try:
        appointment, report = service.consultation(current_user, appointment_id)
    except (AccessDenied, NotFound) as exc:
        abort_access(exc)
    form = ReportForm()
    error_message, status = None, 200
    if request.method == "POST":
        status = 422
        if form.validate_on_submit():
            try:
                service.save_report(
                    current_user,
                    appointment_id,
                    severity=form.severity.data,
                    diagnosis=form.diagnosis.data,
                    notes=form.notes.data,
                    follow_up_needed=form.follow_up_needed.data,
                    interval_days=form.interval_days.data,
                )
            except (AccessDenied, NotFound) as exc:
                abort_access(exc)
            except (Conflict, ValidationError) as exc:
                error_message, status = str(exc), (
                    409 if isinstance(exc, Conflict) else 422
                )
                appointment, report = service.consultation(current_user, appointment_id)
            else:
                flash("Visit report saved.", "success")
                return redirect(
                    url_for("clinical.consultation", appointment_id=appointment_id),
                    code=303,
                )
    return (
        render_template(
            "doctor/report_form.html",
            appointment=appointment,
            report=report,
            form=form,
            report_allowed=service.can_save_report(appointment),
            error_message=error_message,
        ),
        status,
    )


@clinical_bp.get("/patients/<int:patient_id>/history")
@require_role(ROLE_DOCTOR)
def patient_history(patient_id):
    service = ClinicalService(lab_results=LabService())
    try:
        history = service.doctor_history(current_user, patient_id)
    except AccessDenied as exc:
        abort_access(exc)
    return render_template(
        "doctor/patient_history.html", patient_id=patient_id, history=history
    )


@clinical_bp.route(
    "/consultation/<int:appointment_id>/prescription", methods=["GET", "POST"]
)
@require_role(ROLE_DOCTOR)
def prescription(appointment_id):
    service = DispensingService()
    try:
        appointment, _ = service.prescribing_visit(current_user, appointment_id)
    except (AccessDenied, NotFound) as exc:
        abort_access(exc)
    except Conflict as exc:
        flash(str(exc), "error")
        return (
            render_template(
                "doctor/prescription_form.html",
                form=None,
                appointment_id=appointment_id,
            ),
            409,
        )

    catalogue = service.catalogue(current_user)
    form = PrescriptionForm(catalogue)
    error_message, status = None, 200
    if request.method == "POST":
        status = 422
        if form.validate_on_submit():
            try:
                service.issue_prescription(
                    current_user,
                    appointment_id,
                    [PrescriptionLine(**row.data) for row in form.items],
                )
            except (AccessDenied, NotFound) as exc:
                abort_access(exc)
            except (Conflict, ValidationError) as exc:
                error_message, status = str(exc), (
                    409 if isinstance(exc, Conflict) else 422
                )
            else:
                flash("Prescription sent to pharmacy.", "success")
                return redirect(
                    url_for("clinical.consultation", appointment_id=appointment_id),
                    code=303,
                )
    return (
        render_template(
            "doctor/prescription_form.html",
            form=form,
            appointment=appointment,
            appointment_id=appointment_id,
            catalogue=catalogue,
            max_items=MAX_ITEMS,
            error_message=error_message,
        ),
        status,
    )
