# Local development and public repository safety

## Requirements

- Docker with Docker Compose for the complete application stack.
- Python 3.13 when running quality tools directly on the host.

Docker is the recommended way to run ReviewCourier. PostgreSQL and Redis intentionally remain
inside the private Compose network and are not exposed as host ports.

## Start the complete stack

From the repository root:

```bash
cp .env.example .env
docker compose up --build --detach
docker compose run --rm web alembic upgrade head
docker compose ps
```

Keep `PUBLIC_BASE_URL=http://localhost:8080` in the local `.env`. Production must replace it
with the deployment's public HTTPS origin.

The local endpoints are:

- `http://localhost:8080/auth/signup` — creates a user and its initial workspace.
- `http://localhost:8080/auth/login` — signs in an existing user.
- `http://localhost:8080/health/live` — confirms the web process is alive.
- `http://localhost:8080/health/ready` — confirms PostgreSQL and Redis are reachable.

Local and test profiles display the eight-digit verification code once on the verification
page. Production never exposes the code in the browser: set `RESEND_API_KEY`, `MAIL_FROM` and
`PUBLIC_BASE_URL` and the Celery worker sends it asynchronously. To enable the internal admin
skeleton locally, set `INTERNAL_ADMIN_EMAILS` to a comma-separated allowlist before starting
the stack, then visit `http://localhost:8080/internal` with a verified account.

## Connect a real Google Play account

1. In Google Cloud, enable the Google Play Android Developer API and configure an OAuth consent
   screen.
2. Create an OAuth 2.0 **Web application** client.
3. Register `http://localhost:8080/dashboard/google-play/callback` as an exact authorized
   redirect URI.
4. Put the client ID and secret in the ignored `.env` file as `GOOGLE_PLAY_CLIENT_ID` and
   `GOOGLE_PLAY_CLIENT_SECRET`.
5. Ensure the Google account used for consent can access the target package in Play Console.
6. Restart the stack, sign in with a verified ReviewCourier account, and open
   `http://localhost:8080/dashboard/apps`.

The checked-in credential encryption key is intentionally a local-development value. Before
using any non-local database, generate a unique 32-byte URL-safe base64 key and keep it outside
Git. `CREDENTIAL_ENCRYPTION_KEYS` accepts comma-separated `version:key` entries so an old key can
remain available during rotation; new writes use `CREDENTIAL_ENCRYPTION_ACTIVE_VERSION`.

Follow application logs with:

```bash
docker compose logs --follow web worker beat
```

Stop the stack while retaining database and Redis volumes:

```bash
docker compose down
```

To deliberately delete all local PostgreSQL, Redis and Caddy volume data, use
`docker compose down --volumes`. This cannot be undone.

## Run quality checks

Create a Python 3.13 virtual environment:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements-dev.lock
python -m pip install --no-deps --editable .
```

Run the same checks used by CI:

```bash
ruff format --check .
ruff check .
pyright
pytest
pip-audit
gitleaks detect --source . --config .gitleaks.toml
docker compose config --quiet
```

## Before making the repository public

Never commit environment files, credentials, private keys, local databases or generated runtime
data. The repository `.gitignore` covers the expected forms:

| Keep private / ignored | Reason |
|---|---|
| `.env` and `.env.*` except `.env.example` | May contain application, database and provider secrets |
| `secrets/`, `credentials*.json`, `service-account*.json` | Provider credentials and service-account keys |
| `*.key`, `*.pem`, `*.p12`, `*.pfx`, `certs/` | Private keys and local certificates |
| `instance/`, `*.db`, `*.sqlite`, `*.sqlite3` | Local application or database data |
| `.venv/`, caches, coverage output and build artifacts | Machine-specific generated files |
| `docker-compose.override.yml`, `compose.override.yaml` | Local overrides may contain ports or credentials |
| IDE settings and `*.log` | Local metadata and logs may expose paths or request data |

These files are safe and useful to publish and should remain tracked:

- `.env.example`, because it contains names and development placeholders rather than real secrets;
- `requirements.lock` and `requirements-dev.lock`, for reproducible builds;
- `.gitleaks.toml`, `.github/`, `Dockerfile`, `docker-compose.yml` and `docker/Caddyfile`;
- Alembic migrations, application code, tests and project documentation.

Before the first public push, review both tracked and ignored files:

```bash
git status --short
git status --short --ignored
gitleaks detect --source . --config .gitleaks.toml --redact
```

Ignoring a file does not remove it from existing Git history. If a real secret was ever committed,
rotate or revoke it immediately, remove it from history, and run secret scanning again before
publishing. Do not assume that deleting the latest copy makes the secret safe.
