from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user

from src.controllers.forms.equipment_forms import (
    EquipmentAssetForm,
    EquipmentMaintenanceForm,
    EquipmentRequestForm,
    EquipmentUpdateForm,
)
from src.exceptions import AccessDenied, Conflict, NotFound, ValidationError
from src.models.entities.support import EquipmentStatus
from src.models.entities.user import ROLE_DOCTOR, ROLE_EQUIPMENT_MANAGER
from src.models.services.access_guard import require_role
from src.models.services.equipment_service import EquipmentService

equipment_bp = Blueprint("equipment", __name__)


@equipment_bp.after_request
def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def _render_doctor_requests(form=None, error=None, status=200):
    service = EquipmentService()
    form = form or EquipmentRequestForm()
    patients = service.get_doctor_patients(current_user.id)
    form.patient_id.choices = [(0, "Clinic-wide request")] + [
        (patient.id, patient.name) for patient in patients
    ]
    return (
        render_template(
            "doctor/equipment_request.html",
            form=form,
            requests=service.list_for_doctor(current_user.id),
            error_message=error,
        ),
        status,
    )


def _render_manager_queue(
    update_form=None, update_request_id=None, error=None, status=200
):
    service = EquipmentService()
    requests = service.get_manager_queue(current_user.id)
    forms = {}
    for item in requests:
        if item.status == EquipmentStatus.PENDING:
            if item.id == update_request_id and update_form is not None:
                forms[item.id] = update_form
            else:
                forms[item.id] = EquipmentUpdateForm()
        else:
            forms[item.id] = None
    return (
        render_template(
            "equipment/equipment_list.html",
            requests=requests,
            forms=forms,
            error_message=error,
        ),
        status,
    )


def _render_asset_page(
    asset_form=None,
    maintenance_form=None,
    maintenance_asset_id=None,
    error=None,
    status=200,
):
    service = EquipmentService()
    assets = service.get_asset_queue(current_user.id)
    forms = {
        row["asset"].id: (
            maintenance_form
            if row["asset"].id == maintenance_asset_id and maintenance_form is not None
            else EquipmentMaintenanceForm()
        )
        for row in assets
    }
    return (
        render_template(
            "equipment/assets.html",
            asset_form=asset_form or EquipmentAssetForm(),
            assets=assets,
            maintenance_forms=forms,
            error_message=error,
        ),
        status,
    )


@equipment_bp.route("/doctor/equipment/request", methods=["GET", "POST"])
@require_role(ROLE_DOCTOR)
def request_item():
    form = EquipmentRequestForm()
    service = EquipmentService()
    patients = service.get_doctor_patients(current_user.id)
    form.patient_id.choices = [(0, "Clinic-wide request")] + [
        (patient.id, patient.name) for patient in patients
    ]
    if form.validate_on_submit():
        try:
            service.create_request(
                doctor_id=current_user.id,
                item_name=form.item_name.data,
                quantity=form.quantity.data,
                urgency=form.urgency.data,
                patient_id=form.patient_id.data or None,
            )
        except Conflict as exc:
            return _render_doctor_requests(form, str(exc), 409)
        except ValidationError as exc:
            return _render_doctor_requests(form, str(exc), 422)
        except NotFound:
            abort(404)
        except AccessDenied:
            abort(403)
        flash("Equipment request sent to the equipment manager.", "success")
        return redirect(url_for("equipment.request_item"))

    status = 422 if form.is_submitted() else 200
    return _render_doctor_requests(form, status=status)


@equipment_bp.get("/equipment/requests")
@require_role(ROLE_EQUIPMENT_MANAGER)
def queue():
    return _render_manager_queue()


@equipment_bp.get("/doctor/equipment/assets")
@require_role(ROLE_DOCTOR)
def asset_availability():
    assets = EquipmentService().get_asset_availability(current_user.id)
    return render_template("equipment/availability.html", assets=assets)


@equipment_bp.post("/equipment/requests/<int:request_id>/status")
@require_role(ROLE_EQUIPMENT_MANAGER)
def update_status(request_id):
    form = EquipmentUpdateForm()
    if not form.validate_on_submit():
        return _render_manager_queue(
            form, request_id, "Check the status and date.", 422
        )
    try:
        EquipmentService().update_status(
            manager_id=current_user.id,
            request_id=request_id,
            new_status=form.status.data,
            expected_date=form.expected_date.data,
            manager_note=form.manager_note.data,
        )
    except NotFound:
        abort(404)
    except Conflict as exc:
        return _render_manager_queue(form, request_id, str(exc), 409)
    except ValidationError as exc:
        return _render_manager_queue(form, request_id, str(exc), 422)
    flash("Equipment request updated.", "success")
    return redirect(url_for("equipment.queue"))


@equipment_bp.route("/equipment/assets", methods=["GET", "POST"])
@require_role(ROLE_EQUIPMENT_MANAGER)
def assets():
    form = EquipmentAssetForm()
    if form.validate_on_submit():
        try:
            EquipmentService().register_asset(
                manager_id=current_user.id,
                asset_tag=form.asset_tag.data,
                name=form.name.data,
                next_maintenance_date=form.next_maintenance_date.data,
                calibration_due_date=form.calibration_due_date.data,
            )
        except Conflict as exc:
            return _render_asset_page(form, error=str(exc), status=409)
        except ValidationError as exc:
            return _render_asset_page(form, error=str(exc), status=422)
        flash("Equipment asset registered.", "success")
        return redirect(url_for("equipment.assets"))
    status = 422 if form.is_submitted() else 200
    return _render_asset_page(form if form.is_submitted() else None, status=status)


@equipment_bp.post("/equipment/assets/<int:asset_id>/maintenance")
@require_role(ROLE_EQUIPMENT_MANAGER)
def record_maintenance(asset_id):
    form = EquipmentMaintenanceForm()
    if not form.validate_on_submit():
        return _render_asset_page(
            maintenance_form=form,
            maintenance_asset_id=asset_id,
            error="Check the maintenance action and dates.",
            status=422,
        )
    try:
        EquipmentService().record_maintenance(
            manager_id=current_user.id,
            asset_id=asset_id,
            maintenance_type=form.maintenance_type.data,
            performed_on=form.performed_on.data,
            next_due_date=form.next_due_date.data,
            note=form.note.data,
        )
    except NotFound:
        abort(404)
    except Conflict as exc:
        return _render_asset_page(
            maintenance_form=form,
            maintenance_asset_id=asset_id,
            error=str(exc),
            status=409,
        )
    except ValidationError as exc:
        return _render_asset_page(
            maintenance_form=form,
            maintenance_asset_id=asset_id,
            error=str(exc),
            status=422,
        )
    flash("Equipment maintenance action recorded.", "success")
    return redirect(url_for("equipment.assets"))
