from flask_wtf import FlaskForm
from wtforms import EmailField, HiddenField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length


class SignupForm(FlaskForm):
    email = EmailField("Email address", validators=[DataRequired(), Email(), Length(max=320)])
    workspace_name = StringField(
        "Workspace name", validators=[DataRequired(), Length(min=1, max=120)]
    )
    password = PasswordField("Password", validators=[DataRequired(), Length(min=12, max=128)])
    password_confirmation = PasswordField(
        "Confirm password", validators=[DataRequired(), EqualTo("password")]
    )
    submit = SubmitField("Create account")


class LoginForm(FlaskForm):
    email = EmailField("Email address", validators=[DataRequired(), Email(), Length(max=320)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Sign in")


class VerificationForm(FlaskForm):
    code = StringField("Verification code", validators=[DataRequired(), Length(min=8, max=8)])
    submit = SubmitField("Verify email")


class ForgotPasswordForm(FlaskForm):
    email = EmailField("Email address", validators=[DataRequired(), Email(), Length(max=320)])
    submit = SubmitField("Send reset link")


class ResetPasswordForm(FlaskForm):
    token = HiddenField(validators=[DataRequired(), Length(min=64, max=64)])
    password = PasswordField("New password", validators=[DataRequired(), Length(min=12, max=128)])
    password_confirmation = PasswordField(
        "Confirm new password", validators=[DataRequired(), EqualTo("password")]
    )
    submit = SubmitField("Reset password")


class EmptyForm(FlaskForm):
    submit = SubmitField()
