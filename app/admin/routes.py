# pyright: reportUntypedFunctionDecorator=false, reportUnknownVariableType=false

from typing import cast

from flask import Blueprint, abort, current_app, render_template
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_required

from app.admin.repository import load_admin_counts
from app.auth.forms import EmptyForm
from app.auth.models import User
from app.extensions import get_db_session

admin = Blueprint("admin", __name__, url_prefix="/internal")


@admin.get("")
@login_required
def overview() -> ResponseReturnValue:
    user = cast(User, current_user)
    allowed_emails = cast(object, current_app.config["INTERNAL_ADMIN_EMAILS"])
    if not isinstance(allowed_emails, tuple) or user.email.casefold() not in allowed_emails:
        abort(403)
    if not user.is_verified:
        abort(403)
    return render_template(
        "admin/overview.html",
        counts=load_admin_counts(get_db_session()),
        logout_form=EmptyForm(),
    )
