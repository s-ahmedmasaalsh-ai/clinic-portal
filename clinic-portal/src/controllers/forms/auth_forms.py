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
    """WTForms adapter that delegates address rules to the app's policy strategy."""

    def __call__(self, form, field):
        strategy = current_app.extensions.get("email_validation_strategy")
        if strategy is None:
            from src.models.services.email_validation import email_validation_strategy

            strategy = email_validation_strategy(
                current_app.config.get("ALLOW_RESERVED_TLD_EMAILS", False)
            )
        try:
            strategy.validate(field.data)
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
