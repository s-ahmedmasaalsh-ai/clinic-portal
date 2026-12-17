from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user

from src.controllers.forms.lab_forms import LabRequestForm, LabResultForm, LabStatusForm
from src.exceptions import Conflict, NotFound, ValidationError
from src.models.entities.support import LabStatus
from src.models.entities.user import ROLE_DOCTOR, ROLE_LAB_TECHNICIAN
from src.models.services.access_guard import require_role
from src.models.services.lab_service import LabService

lab_bp = Blueprint("lab", __name__)


@lab_bp.after_request
def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def _render_doctor_labs(form=None, error=None, status=200):
    service = LabService()
    form = form or LabRequestForm()
    appointments = service.get_doctor_appointments(current_user.id)
    form.appointment_id.choices = [(0, "Choose an appointment")] + [
        (
            appointment.id,
            (
                f"Visit #{appointment.id} · {appointment.patient.name} · "
                f"{appointment.scheduled_at:%Y-%m-%d %H:%M}"
            ),
        )
        for appointment in appointments
    ]
    return (
        render_template(
            "doctor/lab_request.html",
            form=form,
            requests=service.list_for_doctor(current_user.id),
            error_message=error,
        ),
        status,
    )


def _render_lab_queue(result_form=None, result_request_id=None, error=None, status=200):
    service = LabService()
    requests = service.get_queue(current_user.id)
    status_forms = {}
    result_forms = {}
    for item in requests:
        if item.status == LabStatus.REQUESTED:
            status_forms[item.id] = LabStatusForm(
                data={
                    "status": LabStatus.SAMPLE_COLLECTED,
                    "specimen_id": item.specimen_id or "",
                }
            )
            status_forms[item.id].submit.label.text = "Mark sample collected"
        elif item.status == LabStatus.SAMPLE_COLLECTED:
            status_forms[item.id] = LabStatusForm(
                data={"status": LabStatus.IN_PROGRESS}
            )
            status_forms[item.id].submit.label.text = "Start testing"
        else:
            status_forms[item.id] = None
        if item.status == LabStatus.IN_PROGRESS:
            if item.id == result_request_id and result_form is not None:
                result_forms[item.id] = result_form
            else:
                result_forms[item.id] = LabResultForm()
    return (
        render_template(
            "lab/lab_queue.html",
            requests=requests,
            status_forms=status_forms,
            result_forms=result_forms,
            error_message=error,
        ),
        status,
    )


@lab_bp.route("/doctor/labs/request", methods=["GET", "POST"])
@require_role(ROLE_DOCTOR)
def request_lab():
    form = LabRequestForm()
    service = LabService()
    appointments = service.get_doctor_appointments(current_user.id)
    form.appointment_id.choices = [(0, "Choose an appointment")] + [
        (
            appointment.id,
            (
                f"Visit #{appointment.id} · {appointment.patient.name} · "
                f"{appointment.scheduled_at:%Y-%m-%d %H:%M}"
            ),
        )
        for appointment in appointments
    ]
    if form.validate_on_submit():
        try:
            service.request_test(
                doctor_id=current_user.id,
                appointment_id=form.appointment_id.data,
                test_name=form.test_name.data,
                urgency=form.urgency.data,
                notes=form.notes.data,
            )
        except Conflict as exc:
            return _render_doctor_labs(form, str(exc), 409)
        except ValidationError as exc:
            return _render_doctor_labs(form, str(exc), 422)
        except NotFound:
            abort(404)
        flash("Lab request sent to the lab team.", "success")
        return redirect(url_for("lab.request_lab"))

    status = 422 if form.is_submitted() else 200
    return _render_doctor_labs(form, status=status)


@lab_bp.get("/doctor/labs")
@require_role(ROLE_DOCTOR)
def doctor_labs():
    return _render_doctor_labs()


@lab_bp.get("/lab/requests")
@require_role(ROLE_LAB_TECHNICIAN)
def queue():
    return _render_lab_queue()


@lab_bp.post("/lab/requests/<int:request_id>/status")
@require_role(ROLE_LAB_TECHNICIAN)
def update_status(request_id):
    form = LabStatusForm()
    if not form.validate_on_submit():
        abort(400)
    try:
        LabService().update_status(
            technician_id=current_user.id,
            request_id=request_id,
            new_status=form.status.data,
            specimen_id=form.specimen_id.data,
        )
    except NotFound:
        abort(404)
    except (Conflict, ValidationError) as exc:
        flash(str(exc), "error")
        return redirect(url_for("lab.queue"))
    flash("Lab request status updated.", "success")
    return redirect(url_for("lab.queue"))


@lab_bp.post("/lab/requests/<int:request_id>/result")
@require_role(ROLE_LAB_TECHNICIAN)
def publish_result(request_id):
    form = LabResultForm()
    if not form.validate_on_submit():
        return _render_lab_queue(form, request_id, "Enter the result values.", 422)
    try:
        LabService().publish_result(
            technician_id=current_user.id,
            request_id=request_id,
            values=form.values_json.data,
            comments=form.comments.data,
            is_critical=form.is_critical.data,
        )
    except NotFound:
        abort(404)
    except Conflict as exc:
        return _render_lab_queue(form, request_id, str(exc), 409)
    except ValidationError as exc:
        return _render_lab_queue(form, request_id, str(exc), 422)
    flash("Lab result published.", "success")
    return redirect(url_for("lab.queue"))
