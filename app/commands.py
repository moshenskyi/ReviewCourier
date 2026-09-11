import click
from flask import Flask

from app.reviews.cron import run_cron_poll


def init_commands(app: Flask) -> None:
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
