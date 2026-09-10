from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired, Length, Regexp

PACKAGE_PATTERN = r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$"


class AddGooglePlayAppForm(FlaskForm):
    package_name = StringField(
        "Package name",
        validators=[
            DataRequired(),
            Length(max=255),
            Regexp(PACKAGE_PATTERN, message="Enter a valid Android package name."),
        ],
    )
    submit = SubmitField("Verify app")


class DisconnectGooglePlayForm(FlaskForm):
    submit = SubmitField("Disconnect")
