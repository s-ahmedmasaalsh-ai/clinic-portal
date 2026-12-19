from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    HiddenField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from src.models.entities.support import LAB_URGENCIES


class LabRequestForm(FlaskForm):
    appointment_id = SelectField(
        "Appointment",
        coerce=int,
        choices=[(0, "Choose an appointment")],
        validators=[DataRequired(), NumberRange(min=1)],
    )
    test_name = StringField(
        "Test name",
        validators=[DataRequired(), Length(min=1, max=120)],
    )
    urgency = SelectField(
        "Urgency",
        choices=[(value, value) for value in LAB_URGENCIES],
        validators=[DataRequired()],
    )
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Send lab request")


class LabStatusForm(FlaskForm):
    status = HiddenField(validators=[DataRequired()])
    specimen_id = StringField(
        "Specimen ID (leave blank for an automatic ID)",
        validators=[Optional(), Length(max=64)],
    )
    submit = SubmitField("Update status")


class LabResultForm(FlaskForm):
    values_json = TextAreaField(
        "Result values (JSON)",
        validators=[DataRequired(), Length(max=10000)],
        render_kw={"rows": 5},
    )
    comments = TextAreaField(
        "Comments",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 3},
    )
    is_critical = BooleanField("Mark this result as critical")
    submit = SubmitField("Publish result")
