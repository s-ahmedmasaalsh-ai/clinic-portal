from datetime import date

from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from src.models.entities.support import (
    EQUIPMENT_URGENCIES,
    MAX_EQUIPMENT_QUANTITY,
    EquipmentStatus,
)


class EquipmentRequestForm(FlaskForm):
    item_name = StringField(
        "Equipment item",
        validators=[DataRequired(), Length(min=1, max=120)],
    )
    quantity = IntegerField(
        "Quantity",
        validators=[
            DataRequired(),
            NumberRange(min=1, max=MAX_EQUIPMENT_QUANTITY),
        ],
    )
    urgency = SelectField(
        "Urgency",
        choices=[(value, value) for value in EQUIPMENT_URGENCIES],
        default="Normal",
        validators=[DataRequired()],
    )
    patient_id = SelectField(
        "Patient",
        coerce=int,
        choices=[(0, "Clinic-wide request")],
    )
    submit = SubmitField("Request equipment")


class EquipmentUpdateForm(FlaskForm):
    status = SelectField(
        "Status",
        choices=[
            (EquipmentStatus.PREPARED, EquipmentStatus.PREPARED),
            (EquipmentStatus.UNAVAILABLE, EquipmentStatus.UNAVAILABLE),
        ],
        validators=[DataRequired()],
    )
    expected_date = DateField("Expected availability", validators=[Optional()])
    manager_note = TextAreaField(
        "Note",
        validators=[Optional(), Length(max=500)],
        render_kw={"rows": 2},
    )
    submit = SubmitField("Save update")


class EquipmentAssetForm(FlaskForm):
    asset_tag = StringField(
        "Asset tag",
        validators=[DataRequired(), Length(min=1, max=64)],
    )
    name = StringField(
        "Equipment name",
        validators=[DataRequired(), Length(min=1, max=120)],
    )
    next_maintenance_date = DateField("Next maintenance date", validators=[Optional()])
    calibration_due_date = DateField("Calibration due date", validators=[Optional()])
    submit = SubmitField("Register equipment")


class EquipmentMaintenanceForm(FlaskForm):
    maintenance_type = SelectField(
        "Action",
        choices=[("Maintenance", "Maintenance"), ("Calibration", "Calibration")],
        validators=[DataRequired()],
    )
    performed_on = DateField(
        "Completed on", validators=[DataRequired()], default=date.today
    )
    next_due_date = DateField("Next due date", validators=[Optional()])
    note = TextAreaField("Note", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Record action")
