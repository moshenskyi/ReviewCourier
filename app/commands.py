import sys
from typing import cast
from urllib.parse import urlsplit
from uuid import UUID

import click
from flask import Flask

from app.destinations.errors import DestinationError
from app.destinations.telegram import get_telegram_client
from app.reviews.cron import run_cron_poll


def init_commands(app: Flask) -> None:
    @app.cli.command("google-play-mcp")
    @click.option(
        "--workspace", required=True, type=click.UUID, help="Operator-authorized workspace."
    )
    def google_play_mcp(workspace: UUID) -> None:
        """Run local Google Play MCP over stdio. Requires trusted operator credentials."""
        from app.mcp import StdioServer
        from app.providers.google_play.tools import GooglePlayTools

        StdioServer(GooglePlayTools(app, workspace)).run(sys.stdin, sys.stdout)

    @app.cli.group("telegram")
    def telegram() -> None:
        """Configure the platform-owned Telegram bot."""

    @telegram.command("configure")
    def configure_telegram() -> None:
        """Register the production webhook and supported command menu."""
        public_base_url = cast(str, app.config["PUBLIC_BASE_URL"]).rstrip("/")
        parsed_url = urlsplit(public_base_url)
        if (
            parsed_url.scheme != "https"
            or not parsed_url.hostname
            or parsed_url.username
            or parsed_url.password
            or parsed_url.path not in {"", "/"}
            or parsed_url.query
            or parsed_url.fragment
        ):
            raise click.ClickException("PUBLIC_BASE_URL must be a public HTTPS origin.")
        webhook_secret = cast(str, app.config["TELEGRAM_WEBHOOK_SECRET"])
        bot_token = cast(str, app.config["TELEGRAM_BOT_TOKEN"])
        if not bot_token or not webhook_secret:
            raise click.ClickException("Telegram bot configuration is incomplete.")
        try:
            get_telegram_client(app).configure_bot(
                f"{public_base_url}/webhooks/telegram", webhook_secret
            )
        except DestinationError as error:
            raise click.ClickException(str(error)) from error
        click.echo("Telegram webhook and command menu configured.")

    @app.cli.command("poll-reviews")
    def poll_reviews() -> None:
        """Poll all due applications once, dispatch deliveries, and exit."""
        try:
            result = run_cron_poll(app)
        except Exception as error:
            raise click.ClickException("Review polling failed unexpectedly.") from error
        click.echo(
            f"status={result.status} apps_processed={result.apps_processed} "
            f"reviews_discovered={result.reviews_discovered} failures={result.failures}"
        )
