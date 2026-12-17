from flask_wtf import FlaskForm
from wtforms import FieldList, Form, FormField, IntegerField, SelectField, StringField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange
from wtforms.widgets import HiddenInput

from src.controllers.forms.clinical_forms import select_choices, strip
from src.models.services.clinical_transactions import MAX_DURATION_DAYS, MAX_ITEMS, MAX_QUANTITY


class PrescriptionItemForm(Form):
    medicine_id = SelectField("Medicine", coerce=int, validators=[DataRequired()])
    dose = StringField("Dose", filters=[strip], validators=[DataRequired(), Length(max=120)])
    duration_days = IntegerField("Duration (days)", validators=[InputRequired(), NumberRange(1, MAX_DURATION_DAYS)])
    quantity = IntegerField("Quantity", validators=[InputRequired(), NumberRange(1, MAX_QUANTITY)])


class PrescriptionForm(FlaskForm):
    items = FieldList(FormField(PrescriptionItemForm), min_entries=1, max_entries=MAX_ITEMS + 1)

    def __init__(self, catalogue):
        super().__init__()
        choices = select_choices([(0, "Select medicine"), *((m.id, m.name) for m in catalogue)])
        for row in self.items:
            row.medicine_id.choices = choices


def dispensing_form(items):
    # Bind fields to server-known line IDs; do not accept a submitted list of line IDs.
    fields = {
        f"quantity_{item.id}": IntegerField(
            f"Quantity dispensed: {item.medicine.name}",
            validators=[InputRequired(), NumberRange(0, item.quantity)],
        ) for item in items
    }
    return type("DispensingForm", (FlaskForm,), fields)()


class AddMedicineForm(FlaskForm):
    name = StringField("Medicine name", filters=[strip], validators=[DataRequired(), Length(max=120)])
    stock_quantity = IntegerField("Stock quantity", validators=[InputRequired(), NumberRange(0, MAX_QUANTITY)])


class InventoryVersionForm(FlaskForm):
    version = IntegerField(widget=HiddenInput(), validators=[InputRequired(), NumberRange(1, 2_147_483_647)])


class UpdateStockForm(InventoryVersionForm):
    stock_quantity = IntegerField("Stock quantity", validators=[InputRequired(), NumberRange(0, MAX_QUANTITY)])
