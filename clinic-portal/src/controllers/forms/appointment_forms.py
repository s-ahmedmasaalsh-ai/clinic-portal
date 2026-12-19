from flask_wtf import FlaskForm
from wtforms import (
    DateTimeLocalField,
    IntegerField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional
from wtforms.widgets import HiddenInput


class AppointmentRequestForm(FlaskForm):
    doctor_id = IntegerField(
        "Doctor",
        validators=[DataRequired(), NumberRange(min=1)],
        widget=HiddenInput(),
    )

    reason = TextAreaField(
        "Reason for visit (optional)",
        validators=[Optional(), Length(max=500)],
        render_kw={"rows": 3, "maxlength": 500},
    )

    submit = SubmitField("Request appointment")


class ScheduleAppointmentForm(FlaskForm):
    request_id = IntegerField(
        "Request",
        validators=[DataRequired(), NumberRange(min=1)],
        widget=HiddenInput(),
    )

    scheduled_at = DateTimeLocalField(
        "Appointment date & time",
        format="%Y-%m-%dT%H:%M",
        validators=[DataRequired()],
        render_kw={"step": 60},
    )

    submit = SubmitField("Confirm appointment")


class NotificationReadForm(FlaskForm):
    submit = SubmitField("Mark as read")


class CancelAppointmentForm(FlaskForm):
    submit = SubmitField("Cancel appointment")


class RescheduleAppointmentForm(FlaskForm):
    scheduled_at = DateTimeLocalField(
        "New date & time",
        format="%Y-%m-%dT%H:%M",
        validators=[DataRequired()],
        render_kw={"step": 60},
    )

    submit = SubmitField("Move appointment")
