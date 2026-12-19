from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user

from src.controllers.forms.admin_forms import (
    ROLE_CHOICES,
    CreateAccountForm,
    DeleteAccountForm,
    EditAccountForm,
)
from src.exceptions import Conflict, NotFound, ValidationError
from src.models.entities.user import ROLE_ADMIN, ROLE_DOCTOR
from src.models.services.access_guard import require_role
from src.models.services.user_service import UserService


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _fill_doctor_fields(form, doctor):
    form.specialty_id.data = doctor.specialty_id
    form.clinic_room.data = doctor.clinic_room
    form.consultation_minutes.data = doctor.consultation_minutes


@admin_bp.get("/users")
@require_role(ROLE_ADMIN)
def users():
    service = UserService()
    role = request.args.get("role") or None
    if role not in dict(ROLE_CHOICES):
        role = None

    return render_template(
        "admin/users.html",
        accounts=service.list_accounts(role),
        role=role,
        role_choices=ROLE_CHOICES,
        delete_form=DeleteAccountForm(),
    )


@admin_bp.route("/users/new", methods=["GET", "POST"])
@require_role(ROLE_ADMIN)
def create_user():
    service = UserService()
    form = CreateAccountForm()
    form.specialty_id.choices = service.specialty_choices()

    if form.validate_on_submit():
        try:
            account = service.create_account(
                admin_id=current_user.id,
                name=form.name.data,
                email=form.email.data,
                password=form.password.data,
                role=form.role.data,
                phone=form.phone.data,
                specialty_id=form.specialty_id.data or None,
                clinic_room=form.clinic_room.data,
                consultation_minutes=form.consultation_minutes.data,
            )
        except (Conflict, ValidationError) as error:
            return render_template(
                "admin/user_form.html",
                form=form,
                mode="create",
                roles=ROLE_CHOICES,
                error_message=str(error),
            ), 422

        flash(f"Account {account.email} created.", "success")
        return redirect(url_for("admin.users"))

    return render_template(
        "admin/user_form.html",
        form=form,
        mode="create",
        roles=ROLE_CHOICES,
    )


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@require_role(ROLE_ADMIN)
def edit_user(user_id):
    service = UserService()
    try:
        account = service.get_account(user_id)
    except NotFound:
        abort(404)

    form = EditAccountForm(obj=account)
    form.specialty_id.choices = service.specialty_choices()

    if request.method == "GET":
        if account.doctor_profile is not None:
            _fill_doctor_fields(form, account.doctor_profile)
        return render_template(
            "admin/user_form.html",
            form=form,
            mode="edit",
            account=account,
            roles=ROLE_CHOICES,
        )

    if form.validate_on_submit():
        try:
            service.update_account(
                user_id=account.id,
                admin_id=current_user.id,
                name=form.name.data,
                email=form.email.data,
                phone=form.phone.data,
                account_status=form.account_status.data,
                specialty_id=form.specialty_id.data or None,
                clinic_room=form.clinic_room.data,
                consultation_minutes=form.consultation_minutes.data,
            )
        except (Conflict, ValidationError) as error:
            return render_template(
                "admin/user_form.html",
                form=form,
                mode="edit",
                account=account,
                roles=ROLE_CHOICES,
                error_message=str(error),
            ), 422

        flash(f"Account {account.email} updated.", "success")
        return redirect(url_for("admin.users"))

    return render_template(
        "admin/user_form.html",
        form=form,
        mode="edit",
        account=account,
        roles=ROLE_CHOICES,
    )


@admin_bp.post("/users/<int:user_id>/delete")
@require_role(ROLE_ADMIN)
def delete_user(user_id):
    if not DeleteAccountForm().validate_on_submit():
        abort(400)

    try:
        UserService().delete_account(user_id=user_id, admin_id=current_user.id)
    except NotFound:
        abort(404)
    except ValidationError as error:
        flash(str(error), "error")
        return redirect(url_for("admin.users"))

    flash("Account deleted.", "success")
    return redirect(url_for("admin.users"))
