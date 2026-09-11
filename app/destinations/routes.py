# pyright: reportUntypedFunctionDecorator=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false

import hmac
from typing import Any, cast

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_required
from pydantic import ValidationError

from app.auth.forms import EmptyForm
from app.auth.models import User
from app.destinations.domain import DestinationStatus
from app.destinations.errors import DestinationError
from app.destinations.repository import DeliveryRepository, DestinationRepository
from app.destinations.schemas import TelegramUpdate
from app.destinations.service import (
    connect_telegram_from_update,
    disconnect_telegram,
    issue_telegram_connect_code,
    queue_test_delivery,
)
from app.extensions import csrf, get_db_session, limiter
from app.providers.service import credential_cipher_from_config
from app.workspaces.models import Workspace
from app.workspaces.service import get_user_workspace

destinations = Blueprint("destinations", __name__)


def _context() -> tuple[User, Workspace] | None:
    user = cast(User, current_user)
    if not user.is_verified:
        return None
    workspace = get_user_workspace(get_db_session(), user.id)
    if workspace is None:
        abort(500, description="Account workspace is unavailable.")
    return user, workspace


@destinations.get("/dashboard/destinations")
@login_required
def index() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    return _render_index(workspace)


@destinations.post("/dashboard/destinations/telegram/connect-code")
@login_required
@limiter.limit("5 per hour")
def create_telegram_connect_code() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    if not _telegram_configured():
        flash("Telegram is not configured for this environment.", "error")
        return redirect(url_for("destinations.index"))
    issue = issue_telegram_connect_code(
        get_db_session(),
        workspace.id,
        cast(str, current_app.config["SECRET_KEY"]),
    )
    return _render_index(workspace, connect_issue=issue)


@destinations.post("/dashboard/destinations/telegram/test")
@login_required
@limiter.limit("5 per minute")
def test_telegram() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    try:
        queue_test_delivery(get_db_session(), workspace.id)
    except DestinationError as error:
        flash(str(error), "error")
    else:
        _kick_delivery_scheduler()
        flash("Test notification queued for Telegram.", "success")
    return redirect(url_for("destinations.index"))


@destinations.post("/dashboard/destinations/telegram/disconnect")
@login_required
@limiter.limit("5 per hour")
def disconnect() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    disconnect_telegram(get_db_session(), workspace.id)
    flash("Telegram was disconnected and its stored chat configuration was deleted.", "success")
    return redirect(url_for("destinations.index"))


@destinations.post("/webhooks/telegram")
@csrf.exempt
@limiter.limit("120 per minute")
def telegram_webhook() -> ResponseReturnValue:
    expected = cast(str, current_app.config["TELEGRAM_WEBHOOK_SECRET"])
    received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not expected or not hmac.compare_digest(received, expected):
        abort(403)
    if not request.is_json:
        abort(415)
    try:
        payload = request.get_json(silent=False)
        update = TelegramUpdate.model_validate(payload)
    except (ValidationError, ValueError, TypeError):
        abort(400)
    result = connect_telegram_from_update(
        get_db_session(),
        update,
        cast(str, current_app.config["SECRET_KEY"]),
        credential_cipher_from_config(current_app.config),
    )
    if result == "connected":
        _kick_delivery_scheduler()
    if result == "invalid_code" and update.incoming_message is not None:
        return {
            "method": "sendMessage",
            "chat_id": update.incoming_message.chat.id,
            "text": (
                "Generate a new one-time code in ReviewCourier under "
                "Dashboard → Destinations, then send /connect CODE. "
                "Codes expire after 15 minutes and work once."
            ),
            "link_preview_options": {"is_disabled": True},
        }
    return "", 204


def _render_index(workspace: Workspace, *, connect_issue: object | None = None) -> str:
    repository = DestinationRepository(get_db_session())
    telegram = repository.get_telegram_for_workspace(workspace.id)
    if telegram is not None and telegram.status == DestinationStatus.DISCONNECTED.value:
        telegram = None
    username = cast(str, current_app.config["TELEGRAM_BOT_USERNAME"]).lstrip("@")
    return render_template(
        "destinations/index.html",
        workspace=workspace,
        telegram=telegram,
        connect_issue=connect_issue,
        telegram_username=username,
        telegram_configured=_telegram_configured(),
        form=EmptyForm(),
        logout_form=EmptyForm(),
    )


def _telegram_configured() -> bool:
    values: tuple[object, ...] = (
        cast(object, current_app.config.get("TELEGRAM_BOT_TOKEN")),
        cast(object, current_app.config.get("TELEGRAM_BOT_USERNAME")),
        cast(object, current_app.config.get("TELEGRAM_WEBHOOK_SECRET")),
    )
    return all(isinstance(value, str) and bool(value) for value in values)


def _kick_delivery_scheduler() -> None:
    try:
        from app.tasks.delivery import schedule_due_deliveries

        cast(Any, schedule_due_deliveries).apply_async()
    except Exception:
        # The durable queued row remains recoverable by the next poller run or manual action.
        return


@destinations.get("/dashboard/deliveries")
@login_required
def delivery_history() -> ResponseReturnValue:
    context = _context()
    if context is None:
        return redirect(url_for("auth.verify_email"))
    _, workspace = context
    return render_template(
        "destinations/deliveries.html",
        workspace=workspace,
        deliveries=DeliveryRepository(get_db_session()).list_for_workspace(workspace.id),
        logout_form=EmptyForm(),
    )
