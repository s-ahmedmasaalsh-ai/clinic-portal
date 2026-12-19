from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional


class DoctorProfileForm(FlaskForm):
    """بيانات الدكتور اللي هو نفسه بيعدلها (FR3)."""

    name = StringField(
        "Name",
        validators=[DataRequired(), Length(max=120)],
    )

    phone = StringField(
        "Phone",
        validators=[Optional(), Length(max=30)],
    )

    specialty_id = SelectField(
        "Specialty",
        coerce=int,
        validators=[Optional()],
        choices=[],
    )

    bio = TextAreaField(
        "About you",
        validators=[Optional(), Length(max=2000)],
    )

    submit = SubmitField("Save profile")
