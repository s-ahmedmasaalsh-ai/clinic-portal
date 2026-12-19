from flask_wtf import FlaskForm
from wtforms import (
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from src.controllers.forms.auth_forms import PortalEmail
from src.models.entities.user import (
    ROLE_ADMIN,
    ROLE_DOCTOR,
    ROLE_EQUIPMENT_MANAGER,
    ROLE_LAB_TECHNICIAN,
    ROLE_PATIENT,
    ROLE_PHARMACIST,
)

ROLE_CHOICES = [
    (ROLE_PATIENT, "Patient"),
    (ROLE_DOCTOR, "Doctor"),
    (ROLE_ADMIN, "Admin"),
    (ROLE_PHARMACIST, "Pharmacist"),
    (ROLE_LAB_TECHNICIAN, "Lab technician"),
    (ROLE_EQUIPMENT_MANAGER, "Equipment manager"),
]

STATUS_CHOICES = [
    ("active", "Active"),
    ("suspended", "Suspended"),
]


class CreateAccountForm(FlaskForm):
    """إنشاء حساب لأي دور. المريض يقدر كمان يسجل بنفسه من صفحة التسجيل."""

    name = StringField(
        "Name",
        validators=[DataRequired(), Length(max=120)],
    )

    email = StringField(
        "Email",
        validators=[DataRequired(), PortalEmail(), Length(max=160)],
    )

    role = SelectField(
        "Role",
        choices=ROLE_CHOICES,
        validators=[DataRequired()],
    )

    phone = StringField(
        "Phone",
        validators=[Optional(), Length(max=30)],
    )

    password = PasswordField(
        "Temporary password",
        validators=[DataRequired(), Length(min=8)],
    )

    specialty_id = SelectField(
        "Specialty (doctors only)",
        coerce=int,
        validators=[Optional()],
        choices=[],
    )

    clinic_room = StringField(
        "Clinic room (doctors only)",
        validators=[Optional(), Length(max=20)],
    )

    consultation_minutes = IntegerField(
        "Consultation length in minutes (doctors only)",
        validators=[Optional(), NumberRange(min=1, max=480)],
    )

    submit = SubmitField("Create account")


class EditAccountForm(FlaskForm):
    name = StringField(
        "Name",
        validators=[DataRequired(), Length(max=120)],
    )

    email = StringField(
        "Email",
        validators=[DataRequired(), PortalEmail(), Length(max=160)],
    )

    phone = StringField(
        "Phone",
        validators=[Optional(), Length(max=30)],
    )

    account_status = SelectField(
        "Account status",
        choices=STATUS_CHOICES,
        validators=[DataRequired()],
    )

    specialty_id = SelectField(
        "Specialty (doctors only)",
        coerce=int,
        validators=[Optional()],
        choices=[],
    )

    clinic_room = StringField(
        "Clinic room (doctors only)",
        validators=[Optional(), Length(max=20)],
    )

    consultation_minutes = IntegerField(
        "Consultation length in minutes (doctors only)",
        validators=[Optional(), NumberRange(min=1, max=480)],
    )

    submit = SubmitField("Save changes")


class DeleteAccountForm(FlaskForm):
    submit = SubmitField("Delete account")
