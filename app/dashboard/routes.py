# pyright: reportUntypedFunctionDecorator=false, reportUnknownVariableType=false

from typing import cast
from uuid import UUID

from flask import Blueprint, abort, redirect, render_template, url_for
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_required

from app.apps.repository import AppRepository
from app.auth.forms import EmptyForm
from app.auth.models import User
from app.extensions import get_db_session
from app.workspaces.models import Workspace
from app.workspaces.service import get_user_workspace, get_workspace_for_member

dashboard = Blueprint("dashboard", __name__, url_prefix="/dashboard")


def _verified_user() -> User | None:
    user = cast(User, current_user)
    return user if user.is_verified else None


def _current_workspace(user: User) -> Workspace:
    workspace = get_user_workspace(get_db_session(), user.id)
    if workspace is None:
        abort(500, description="Account workspace is unavailable.")
    return workspace


@dashboard.get("")
@login_required
def overview() -> ResponseReturnValue:
    user = _verified_user()
    if user is None:
        return redirect(url_for("auth.verify_email"))
    workspace = _current_workspace(user)
    connected_apps = AppRepository(get_db_session()).list_for_workspace(workspace.id)
    return render_template(
        "dashboard/overview.html",
        workspace=workspace,
        connected_apps=connected_apps,
        metrics={
            "apps": len(connected_apps),
            "destinations": 0,
            "reviews": 0,
            "failed_deliveries": 0,
        },
        logout_form=EmptyForm(),
    )


def _placeholder(title: str, description: str) -> ResponseReturnValue:
    user = _verified_user()
    if user is None:
        return redirect(url_for("auth.verify_email"))
    workspace = _current_workspace(user)
    return render_template(
        "dashboard/placeholder.html",
        title=title,
        description=description,
        workspace=workspace,
        logout_form=EmptyForm(),
    )


@dashboard.get("/destinations")
@login_required
def destinations() -> ResponseReturnValue:
    return _placeholder("Destinations", "Delivery destinations are not connected yet.")


@dashboard.get("/deliveries")
@login_required
def deliveries() -> ResponseReturnValue:
    return _placeholder("Deliveries", "Delivery history will appear after a destination is added.")


@dashboard.get("/billing")
@login_required
def billing() -> ResponseReturnValue:
    return _placeholder("Billing", "Plan management arrives after the delivery path is complete.")


@dashboard.get("/settings")
@login_required
def settings() -> ResponseReturnValue:
    user = _verified_user()
    if user is None:
        return redirect(url_for("auth.verify_email"))
    workspace = _current_workspace(user)
    return redirect(url_for("dashboard.workspace_settings", workspace_id=workspace.id))


@dashboard.get("/workspaces/<uuid:workspace_id>/settings")
@login_required
def workspace_settings(workspace_id: UUID) -> ResponseReturnValue:
    user = _verified_user()
    if user is None:
        return redirect(url_for("auth.verify_email"))
    workspace = get_workspace_for_member(get_db_session(), workspace_id, user.id)
    if workspace is None:
        abort(404)
    return render_template(
        "dashboard/settings.html",
        workspace=workspace,
        logout_form=EmptyForm(),
    )
