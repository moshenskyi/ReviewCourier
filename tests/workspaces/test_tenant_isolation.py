from collections.abc import Callable

from flask import Flask
from flask.testing import FlaskClient

from app.auth.models import User
from app.auth.service import RegistrationData, register_account
from app.clock import utc_now
from app.extensions import db, get_db_session
from app.workspaces.models import Workspace

Signup = Callable[..., object]


def test_workspace_settings_require_membership(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    signup()
    with app.app_context():
        first_user = db.session.scalar(db.select(User).where(User.email == "owner@example.com"))
        assert first_user is not None
        first_user.email_verified_at = utc_now()
        second_user = register_account(
            get_db_session(),
            RegistrationData(
                email="other@example.com",
                password="another correct horse battery staple",
                workspace_name="Other workspace",
            ),
        )
        second_workspace = db.session.scalar(
            db.select(Workspace).where(Workspace.owner_user_id == second_user.id)
        )
        assert second_workspace is not None
        second_workspace_id = second_workspace.id
        first_workspace = db.session.scalar(
            db.select(Workspace).where(Workspace.owner_user_id == first_user.id)
        )
        assert first_workspace is not None
        first_workspace_id = first_workspace.id
        db.session.commit()

    own = client.get(f"/dashboard/workspaces/{first_workspace_id}/settings")
    another = client.get(f"/dashboard/workspaces/{second_workspace_id}/settings")

    assert own.status_code == 200
    assert another.status_code == 404
