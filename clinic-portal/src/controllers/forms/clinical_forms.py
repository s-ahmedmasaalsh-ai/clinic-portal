from flask_wtf import FlaskForm
from wtforms import BooleanField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, StopValidation

try:
    from wtforms.fields.choices import SelectChoice
except ImportError:  # WTForms 3.1/3.2
    SelectChoice = None

from src.models.entities.clinical import SEVERITIES
from src.models.services.clinical_transactions import MAX_DURATION_DAYS


def select_choices(pairs):
    return pairs if SelectChoice is None else [SelectChoice(*pair) for pair in pairs]


def strip(value):
    return value.strip() if value else value


class ReportForm(FlaskForm):
    severity = SelectField(
        "Severity", choices=select_choices([("", "Select severity"), *((s, s.title()) for s in SEVERITIES)]),
        validators=[DataRequired()],
    )
    diagnosis = StringField("Diagnosis", filters=[strip], validators=[DataRequired(), Length(max=500)])
    notes = TextAreaField("Notes", filters=[strip], validators=[DataRequired(), Length(max=5000)])
    follow_up_needed = BooleanField("Follow-up needed")
    interval_days = IntegerField("Suggested interval (days)")

    def validate_interval_days(self, field):
        if not self.follow_up_needed.data:
            field.errors.clear()
            raise StopValidation()
        NumberRange(min=1, max=MAX_DURATION_DAYS)(self, field)
