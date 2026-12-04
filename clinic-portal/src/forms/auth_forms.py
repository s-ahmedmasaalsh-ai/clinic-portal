import email_validator
from flask import current_app
from flask_wtf import FlaskForm
from wtforms import DateField, PasswordField, StringField, SubmitField
from wtforms.validators import (
    DataRequired,
    Email,
    Length,
    Optional,
    ValidationError as WTFValidationError,
)


class PortalEmail(Email):
    """
    يسمح بالنطاقات المحجوزة مثل clinic.test في التطوير المحلي.

    email-validator 2.x يرفض .test افتراضياً، مما كان يمنع حسابات seed من الدخول.
    """

    def __call__(self, form, field):
        if not current_app.config.get("ALLOW_RESERVED_TLD_EMAILS", False):
            return super().__call__(form, field)
        try:
            email_validator.validate_email(
                field.data,
                check_deliverability=False,
                test_environment=True,
            )
        except email_validator.EmailNotValidError as exc:
            raise WTFValidationError(str(exc)) from exc
        return None


class LoginForm(FlaskForm):
    email = StringField(
        "Email",
        validators=[
            DataRequired(),
            PortalEmail(),
            Length(max=160),
        ],
    )

    password = PasswordField(
        "Password",
        validators=[DataRequired()],
    )

    submit = SubmitField("Login")


class RegisterForm(FlaskForm):
    name = StringField(
        "Name",
        validators=[
            DataRequired(),
            Length(max=120),
        ],
    )

    email = StringField(
        "Email",
        validators=[
            DataRequired(),
            PortalEmail(),
            Length(max=160),
        ],
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8),
        ],
    )

    phone = StringField(
        "Phone",
        validators=[
            Optional(),
            Length(max=30),
        ],
    )

    date_of_birth = DateField(
        "Date of birth",
        validators=[Optional()],
        format="%Y-%m-%d",
    )

    submit = SubmitField("Create patient account")


class LogoutForm(FlaskForm):
    """نستخدم فورم بسيط عشان POST الخاص بالخروج يحمل CSRF token."""

    submit = SubmitField("Logout")
