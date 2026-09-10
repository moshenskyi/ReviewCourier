# pyright: reportUnknownMemberType=false, reportUntypedFunctionDecorator=false

from uuid import UUID

from flask import redirect, url_for
from flask.typing import ResponseReturnValue

from app.auth.models import User
from app.extensions import db, login_manager


def init_login_manager() -> None:
    login_manager.login_view = "auth.login"  # pyright: ignore[reportAttributeAccessIssue]
    login_manager.login_message = "Sign in to continue."
    login_manager.login_message_category = "warning"

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        try:
            parsed_id = UUID(user_id)
        except ValueError:
            return None
        return db.session.get(User, parsed_id)

    @login_manager.unauthorized_handler
    def unauthorized() -> ResponseReturnValue:
        return redirect(url_for("auth.login"))
