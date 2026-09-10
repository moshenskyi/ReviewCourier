# pyright: reportUnknownMemberType=false, reportUntypedFunctionDecorator=false
# pyright: reportUnknownVariableType=false

from typing import cast

from authlib.integrations.base_client.errors import OAuthError
from flask import Blueprint, abort, current_app, flash, redirect, render_template, url_for
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_required

from app.apps.forms import AddGooglePlayAppForm, DisconnectGooglePlayForm
from app.apps.repository import AppRepository
from app.apps.service import verify_and_add_google_play_app
from app.auth.forms import EmptyForm
from app.auth.models import User
from app.extensions import get_db_session, limiter
from app.providers.errors import ProviderError
from app.providers.google_play.client import get_reviews_client, get_token_client
from app.providers.google_play.oauth import get_google_oauth
from app.providers.repository import ProviderConnectionRepository
from app.providers.service import (
    connect_google_play,
    credential_cipher_from_config,
    disconnect_google_play,
)
from app.security.credentials import CredentialEncryptionError
from app.workspaces.models import Workspace
from app.workspaces.service import get_user_workspace

apps = Blueprint("apps", __name__, url_prefix="/dashboard")


def _context() -> tuple[User, Workspace] | None:
    user = cast(User, current_user)
    if not user.is_verified:
        return None
    workspace = get_user_workspace(get_db_session(), user.id)
    if workspace is None:
        abort(500, description="Account workspace is unavailable.")
    return user, workspace


@apps.get("/apps")
@login_required
def index() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    session = get_db_session()
    return render_template(
        "apps/index.html",
        workspace=workspace,
        connection=ProviderConnectionRepository(session).get_google_play_for_workspace(
            workspace.id
        ),
        connected_apps=AppRepository(session).list_for_workspace(workspace.id),
        add_form=AddGooglePlayAppForm(),
        disconnect_form=DisconnectGooglePlayForm(),
        logout_form=EmptyForm(),
        oauth_configured=get_google_oauth(current_app).is_configured,
    )


@apps.post("/google-play/connect")
@login_required
@limiter.limit("5 per hour")
def connect() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    gateway = get_google_oauth(current_app)
    if not gateway.is_configured:
        flash("Google OAuth is not configured for this environment.", "error")
        return redirect(url_for("apps.index"))
    public_base_url = cast(str, current_app.config["PUBLIC_BASE_URL"])
    callback_url = public_base_url.rstrip("/") + url_for("apps.oauth_callback")
    try:
        return gateway.authorize_redirect(callback_url)
    except ProviderError:
        flash("Google authorization is temporarily unavailable. Please try again.", "error")
        return redirect(url_for("apps.index"))


@apps.get("/google-play/callback")
@login_required
@limiter.limit("10 per hour")
def oauth_callback() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    try:
        token = get_google_oauth(current_app).fetch_token()
        connect_google_play(
            get_db_session(),
            workspace.id,
            token,
            credential_cipher_from_config(current_app.config),
        )
    except (OAuthError, ProviderError, CredentialEncryptionError):
        flash("Google Play could not be connected. Please try again.", "error")
    else:
        flash("Google account connected. Add a package to verify review access.", "success")
    return redirect(url_for("apps.index"))


@apps.post("/google-play/apps")
@login_required
@limiter.limit("10 per hour")
def add_google_play_app() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    form = AddGooglePlayAppForm()
    if not form.validate_on_submit():
        flash("Enter a valid Android package name.", "error")
        return redirect(url_for("apps.index"))
    try:
        mobile_app = verify_and_add_google_play_app(
            get_db_session(),
            workspace.id,
            form.package_name.data or "",
            credential_cipher_from_config(current_app.config),
            get_reviews_client(current_app),
            get_token_client(current_app),
        )
    except (ProviderError, CredentialEncryptionError) as error:
        flash(str(error), "error")
    else:
        flash(f"{mobile_app.package_name} is connected.", "success")
    return redirect(url_for("apps.index"))


@apps.post("/google-play/disconnect")
@login_required
@limiter.limit("5 per hour")
def disconnect() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    form = DisconnectGooglePlayForm()
    if not form.validate_on_submit():
        return render_template("errors/csrf.html"), 400
    token = disconnect_google_play(
        get_db_session(), workspace.id, credential_cipher_from_config(current_app.config)
    )
    if token:
        get_token_client(current_app).revoke(token)
    flash("Google Play was disconnected and its stored credentials were deleted.", "success")
    return redirect(url_for("apps.index"))
