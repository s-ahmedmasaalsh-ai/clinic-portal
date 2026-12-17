from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from src.controllers.forms.pharmacy_forms import (
    AddMedicineForm, InventoryVersionForm, UpdateStockForm, dispensing_form,
)
from src.exceptions import AccessDenied, Conflict, NotFound, ValidationError
from src.models.entities.pharmacy import PrescriptionStatus
from src.models.entities.user import ROLE_PHARMACIST
from src.models.services.access_guard import require_role
from src.models.services.dispensing_service import DispensingService

pharmacy_bp = Blueprint("pharmacy", __name__, url_prefix="/pharmacy")


@pharmacy_bp.after_request
def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@pharmacy_bp.get("/prescriptions")
@require_role(ROLE_PHARMACIST)
def queue():
    return render_template("pharmacy/pharmacy_queue.html", prescriptions=DispensingService().queue(current_user))


@pharmacy_bp.route("/prescriptions/<int:prescription_id>", methods=["GET", "POST"])
@require_role(ROLE_PHARMACIST)
def process(prescription_id):
    service = DispensingService()
    try:
        prescription = service.get_prescription(current_user, prescription_id)
    except AccessDenied:
        abort(403)
    except NotFound:
        abort(404)
    form = dispensing_form(prescription.items)
    error_message, status = None, 200
    if request.method == "POST":
        status = 422
        if form.validate_on_submit():
            try:
                service.process_prescription(current_user, prescription_id, {
                    item.id: form[f"quantity_{item.id}"].data for item in prescription.items
                })
            except (Conflict, ValidationError) as exc:
                error_message, status = str(exc), 409 if isinstance(exc, Conflict) else 422
                prescription = service.get_prescription(current_user, prescription_id)
            else:
                flash("Prescription processed.", "success")
                return redirect(url_for("pharmacy.process", prescription_id=prescription_id), code=303)
    return render_template("pharmacy/pharmacy_queue.html", prescription=prescription, form=form,
                           can_process=prescription.status == PrescriptionStatus.NEW,
                           error_message=error_message), status


def _inventory_page(service, *, add_form=None, failed_id=None, failed_form=None, error_message=None, status=200):
    medicines = service.inventory(current_user)
    stock_forms = {
        m.id: UpdateStockForm(formdata=None, obj=m, prefix=f"stock-{m.id}") for m in medicines if m.is_active
    }
    remove_forms = {
        m.id: InventoryVersionForm(formdata=None, obj=m, prefix=f"remove-{m.id}") for m in medicines if m.is_active
    }
    if failed_form is not None:
        forms = stock_forms if isinstance(failed_form, UpdateStockForm) else remove_forms
        forms[failed_id] = failed_form
    return render_template("pharmacy/inventory.html", medicines=medicines,
                           add_form=add_form if add_form is not None else AddMedicineForm(formdata=None),
                           stock_forms=stock_forms, remove_forms=remove_forms, error_message=error_message), status


@pharmacy_bp.route("/inventory", methods=["GET", "POST"])
@require_role(ROLE_PHARMACIST)
def inventory():
    service = DispensingService()
    form = AddMedicineForm()
    if request.method == "GET":
        return _inventory_page(service, add_form=form)
    if not form.validate_on_submit():
        return _inventory_page(service, add_form=form, status=422)
    try:
        service.add_medicine(current_user, name=form.name.data, stock_quantity=form.stock_quantity.data)
    except (Conflict, ValidationError) as exc:
        return _inventory_page(service, add_form=form, error_message=str(exc),
                               status=409 if isinstance(exc, Conflict) else 422)
    flash("Medicine added.", "success")
    return redirect(url_for("pharmacy.inventory"), code=303)


def _change_inventory(medicine_id, *, deactivate):
    service = DispensingService()
    form = (InventoryVersionForm(prefix=f"remove-{medicine_id}") if deactivate
            else UpdateStockForm(prefix=f"stock-{medicine_id}"))
    if not form.validate_on_submit():
        return _inventory_page(service, failed_id=medicine_id, failed_form=form, status=422)
    try:
        if deactivate:
            service.deactivate_medicine(current_user, medicine_id, version=form.version.data)
        else:
            service.change_stock(current_user, medicine_id, version=form.version.data,
                                 stock_quantity=form.stock_quantity.data)
    except NotFound:
        abort(404)
    except (Conflict, ValidationError) as exc:
        # Render current version and quantity, not a stale adjustment the user could resend.
        return _inventory_page(service, error_message=str(exc), status=409 if isinstance(exc, Conflict) else 422)
    flash("Medicine deactivated." if deactivate else "Stock updated.", "success")
    return redirect(url_for("pharmacy.inventory"), code=303)


@pharmacy_bp.post("/inventory/<int:medicine_id>/stock")
@require_role(ROLE_PHARMACIST)
def change_stock(medicine_id):
    return _change_inventory(medicine_id, deactivate=False)


@pharmacy_bp.post("/inventory/<int:medicine_id>/deactivate")
@require_role(ROLE_PHARMACIST)
def deactivate_medicine(medicine_id):
    return _change_inventory(medicine_id, deactivate=True)
