from collections.abc import Callable

from flask import Flask
from flask.testing import FlaskClient

from app.auth.models import User
from app.clock import utc_now
from app.extensions import db

Signup = Callable[..., object]


def test_internal_admin_requires_verified_allowlisted_user(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    signup()
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user is not None
        user.email_verified_at = utc_now()
        db.session.commit()
    app.config["INTERNAL_ADMIN_EMAILS"] = ("owner@example.com",)

    response = client.get("/internal")

    assert response.status_code == 200
    assert b"Internal admin" in response.data


def test_internal_admin_hides_data_from_regular_users(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    signup()
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user is not None
        user.email_verified_at = utc_now()
        db.session.commit()

    assert client.get("/internal").status_code == 403
