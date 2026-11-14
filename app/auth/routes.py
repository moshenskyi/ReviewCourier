# pyright: reportUntypedFunctionDecorator=false
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false

import hashlib
import hmac
from typing import cast

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_required, login_user, logout_user
from kombu.exceptions import OperationalError

from app.auth.forms import (
    EmptyForm,
    ForgotPasswordForm,
    LoginForm,
    ResetPasswordForm,
    SignupForm,
    VerificationForm,
)
from app.auth.models import User
from app.auth.service import (
    EmailAlreadyRegisteredError,
    InvalidPasswordResetError,
    InvalidRegistrationError,
    InvalidVerificationCodeError,
    RegistrationData,
    authenticate,
    issue_verification_challenge,
    normalize_email,
    register_account,
    request_password_reset,
    reset_password,
    verify_email_code,
)
from app.extensions import get_db_session, limiter

auth = Blueprint("auth", __name__, url_prefix="/auth")


def _reset_account_limit_key() -> str:
    value = request.form.get("email", "")
    try:
        email = normalize_email(value)
    except InvalidRegistrationError:
        email = value.strip().casefold()
    return hmac.new(_signing_secret().encode(), email.encode(), hashlib.sha256).hexdigest()


@auth.after_request
def protect_reset_responses(response: Response) -> Response:
    if request.endpoint in {"auth.forgot_password", "auth.reset_password_view"}:
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _user() -> User:
    return cast(User, current_user)


def _signing_secret() -> str:
    secret = current_app.config["SECRET_KEY"]
    if not isinstance(secret, str):
        raise RuntimeError("SECRET_KEY must be configured")
    return secret


def _request_verification(user: User) -> None:
    if current_app.config["EXPOSE_VERIFICATION_CODE"]:
        issue = issue_verification_challenge(get_db_session(), user, _signing_secret())
        session["development_verification_code"] = issue.code
        return

    from app.tasks.email import send_verification_email

    send_verification_email.delay(str(user.id))  # pyright: ignore[reportFunctionMemberAccess]


@auth.route("/signup", methods=["GET", "POST"])
@limiter.limit("5 per hour")
def signup() -> ResponseReturnValue:
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.overview"))
    form = SignupForm()
    if form.validate_on_submit():
        try:
            user = register_account(
                get_db_session(),
                RegistrationData(
                    email=form.email.data or "",
                    password=form.password.data or "",
                    workspace_name=form.workspace_name.data or "",
                ),
            )
        except (EmailAlreadyRegisteredError, InvalidRegistrationError) as error:
            flash(str(error), "error")
        else:
            session.clear()
            login_user(user, fresh=True)
            _request_verification(user)
            flash("Account created. Verify your email to continue.", "success")
            return redirect(url_for("auth.verify_email"))
    return render_template("auth/signup.html", form=form)


@auth.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def login() -> ResponseReturnValue:
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.overview"))
    form = LoginForm()
    if form.validate_on_submit():
        user = authenticate(get_db_session(), form.email.data or "", form.password.data or "")
        if user is None:
            flash("Invalid email or password.", "error")
        else:
            session.clear()
            login_user(user, fresh=True)
            destination = "dashboard.overview" if user.is_verified else "auth.verify_email"
            return redirect(url_for(destination))
    return render_template("auth/login.html", form=form)


@auth.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
@limiter.limit("3 per hour", key_func=_reset_account_limit_key, methods=["POST"])
def forgot_password() -> ResponseReturnValue:
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        from app.tasks.email import send_password_reset_email

        try:
            challenge_id = request_password_reset(
                get_db_session(), form.email.data or "", _signing_secret()
            )
        except InvalidRegistrationError as error:
            flash(str(error), "error")
            return render_template("auth/forgot_password.html", form=form)
        try:
            send_password_reset_email.delay(str(challenge_id))  # pyright: ignore[reportFunctionMemberAccess]
        except OperationalError:
            current_app.logger.warning("Password reset email queue unavailable")
            flash("Password reset is temporarily unavailable. Please try again shortly.", "error")
            return render_template("auth/forgot_password.html", form=form), 503
        flash("If an account exists for that email, a password reset link will be sent.", "success")
        return redirect(url_for("auth.forgot_password"))
    return render_template("auth/forgot_password.html", form=form)


@auth.route("/reset-password", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def reset_password_view() -> ResponseReturnValue:
    form = ResetPasswordForm()
    if form.validate_on_submit():
        try:
            reset_password(get_db_session(), form.token.data or "", form.password.data or "")
        except (InvalidPasswordResetError, InvalidRegistrationError) as error:
            flash(str(error), "error")
        else:
            logout_user()
            session.clear()
            flash("Password reset. Sign in with your new password.", "success")
            return redirect(url_for("auth.login"))
    return render_template("auth/reset_password.html", form=form)


@auth.post("/logout")
@login_required
def logout() -> ResponseReturnValue:
    form = EmptyForm()
    if not form.validate_on_submit():
        return render_template("errors/csrf.html"), 400
    logout_user()
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))


@auth.route("/verify-email", methods=["GET", "POST"])
@login_required
@limiter.limit("10 per hour", methods=["POST"])
def verify_email() -> ResponseReturnValue:
    user = _user()
    if user.is_verified:
        return redirect(url_for("dashboard.overview"))
    form = VerificationForm()
    if form.validate_on_submit():
        try:
            verify_email_code(get_db_session(), user, form.code.data or "", _signing_secret())
        except InvalidVerificationCodeError as error:
            flash(str(error), "error")
        else:
            session.clear()
            login_user(user, fresh=True)
            flash("Email verified. Welcome to ReviewCourier.", "success")
            return redirect(url_for("dashboard.overview"))
    development_code = session.pop("development_verification_code", None)
    return render_template(
        "auth/verify_email.html",
        form=form,
        development_code=development_code,
        email=user.email,
    )


@auth.post("/resend-verification")
@login_required
@limiter.limit("5 per hour")
def resend_verification() -> ResponseReturnValue:
    user = _user()
    form = EmptyForm()
    if not form.validate_on_submit():
        return render_template("errors/csrf.html"), 400
    if not user.is_verified:
        _request_verification(user)
    flash("If verification is still required, a new code has been issued.", "success")
    return redirect(url_for("auth.verify_email"))
