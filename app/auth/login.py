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
        identifier, _, version = user_id.partition(":")
        try:
            parsed_id = UUID(identifier)
            session_version = int(version) if version else 0
        except ValueError:
            return None
        user = db.session.get(User, parsed_id)
        if user is None or user.session_version != session_version:
            return None
        return user

    @login_manager.unauthorized_handler
    def unauthorized() -> ResponseReturnValue:
        return redirect(url_for("auth.login"))
