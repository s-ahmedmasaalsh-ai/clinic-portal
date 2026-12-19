from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user

from src.controllers.forms.profile_forms import DoctorProfileForm
from src.exceptions import NotFound, ValidationError
from src.models.entities.user import ROLE_DOCTOR
from src.models.services.access_guard import require_role
from src.models.services.user_service import UserService


profile_bp = Blueprint("profile", __name__, url_prefix="/doctor")


@profile_bp.route("/profile", methods=["GET", "POST"])
@require_role(ROLE_DOCTOR)
def doctor_profile():
    service = UserService()
    try:
        doctor = service.get_doctor_profile(current_user.id)
    except NotFound:
        abort(404)

    form = DoctorProfileForm()
    form.specialty_id.choices = service.specialty_choices()

    if form.validate_on_submit():
        try:
            service.update_doctor_profile(
                doctor_id=doctor.id,
                name=form.name.data,
                phone=form.phone.data,
                bio=form.bio.data,
                specialty_id=form.specialty_id.data or None,
            )
        except ValidationError as error:
            return render_template(
                "doctor/profile.html",
                form=form,
                profile=doctor.doctor_profile,
                error_message=str(error),
            ), 422

        flash("Profile updated. Patients see the new details immediately.", "success")
        return redirect(url_for("profile.doctor_profile"))

    if not form.is_submitted():
        form.name.data = doctor.name
        form.phone.data = doctor.phone
        form.specialty_id.data = doctor.doctor_profile.specialty_id
        form.bio.data = doctor.doctor_profile.bio

    return render_template(
        "doctor/profile.html",
        form=form,
        profile=doctor.doctor_profile,
    )
