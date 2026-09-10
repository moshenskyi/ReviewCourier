from typing import Protocol, cast

from flask import Flask, current_app
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from redis import Redis
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


class RedisClient(Protocol):
    def ping(self) -> bool: ...


class RedisStore:
    """Own the process-safe Redis client registered with each Flask app."""

    extension_key = "reviewcourier.redis"

    def init_app(self, app: Flask) -> None:
        redis_url = cast(object, app.config["REDIS_URL"])
        if not isinstance(redis_url, str):
            raise TypeError("REDIS_URL must be a string")
        client: Redis = Redis.from_url(  # pyright: ignore[reportUnknownMemberType]
            redis_url,
            decode_responses=False,
            socket_connect_timeout=1,
            socket_timeout=1,
            health_check_interval=30,
        )
        app.extensions[self.extension_key] = client

    def get_client(self) -> RedisClient:
        return cast(RedisClient, current_app.extensions[self.extension_key])


db = SQLAlchemy(model_class=Base)
redis_store = RedisStore()
csrf = CSRFProtect()
login_manager = LoginManager()
limiter = Limiter(key_func=get_remote_address)


def get_db_session() -> Session:
    """Return the concrete SQLAlchemy session behind Flask-SQLAlchemy's proxy."""
    return cast(Session, db.session())  # pyright: ignore[reportUnknownMemberType]
