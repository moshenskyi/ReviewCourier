# ReviewCourier

ReviewCourier is a modular Flask application that will deliver mobile app reviews to the
tools where product teams already work. Milestone 0 provides the production-oriented runtime
foundation; product features intentionally begin in later milestones.

## Requirements

- Python 3.13
- Docker with Docker Compose (recommended for local infrastructure)

## Local development

See [Local development and public repository safety](docs/LOCAL_DEVELOPMENT.md) for the complete
startup, shutdown, quality-check and publishing checklist.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements-dev.lock
python -m pip install --no-deps --editable .
cp .env.example .env
docker compose up --build
```

The default local proxy is available at `http://localhost:8080`. PostgreSQL and Redis are
only reachable by containers on the private Compose network.

Run migrations as a distinct deployment step:

```bash
docker compose run --rm web alembic upgrade head
```

Milestone 0 initializes Alembic but intentionally contains no product-table revision.

## Quality checks

```bash
ruff format --check .
ruff check .
pyright
pytest
pip-audit
gitleaks detect --source . --config .gitleaks.toml
docker compose config --quiet
```

## Health endpoints

- `GET /health/live` confirms that the web process can serve requests.
- `GET /health/ready` confirms PostgreSQL and Redis connectivity.

Start each agent session with `AGENTS.md`, then `PROGRESS.md`, followed only by the relevant
documents under `docs/`.
