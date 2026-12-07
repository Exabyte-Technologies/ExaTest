# Install and deploy ExaTest

This section is for installation operators. Teachers and students should start with the user guides.

## Requirements and source

Use the repository's GPL-3.0 source, Docker with Compose for deployment, a domain/host with persistent storage and a working SMTP service. Source: [ExaTest on GitHub](https://github.com/Exabyte-Technologies/ExaTest). Development uses Python 3.13 and Node.js 22 or later. Production requires PostgreSQL; SQLite is only a local convenience.

## Local development

```sh
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm ci --prefix frontend
DEBUG=1 .venv/bin/python backend/manage.py migrate
DEBUG=1 .venv/bin/python backend/manage.py seed_demo
```

Run the API, frontend and deadline worker in separate terminals:

```sh
DEBUG=1 .venv/bin/python backend/manage.py runserver 127.0.0.1:8000
npm run dev --prefix frontend
DEBUG=1 .venv/bin/python backend/manage.py expire_attempts --loop
```

Use the separate export worker/container for real PDF rendering and cleanup. The docs build runs with the frontend build and the development server regenerates guides on content changes. The local preview in the repository README uses example accounts; never seed real exam installations with demo credentials.

## Production configuration

Copy `.env.example` to `.env`, keep it outside version control and set every required value.

| Settings | Purpose |
| --- | --- |
| `DOMAIN` | Caddy site/domain configuration |
| `PUBLIC_ORIGIN`, `ALLOWED_HOSTS` | Exact public HTTPS origin and accepted hosts |
| `SECRET_KEY` | Unique long application secret; never reuse the example/local value |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Production database credentials |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_TLS`, `FROM_EMAIL` | Verification/reset/recovery email transport and sender |
| `DEBUG` | Development only; production must be off |
| `TRUST_PROXY` | Trust forwarded client information only behind the intended internal proxy |

Generate a secret locally rather than copying one from documentation:

```sh
python3 -c 'import secrets; print(secrets.token_urlsafe(64))'
docker compose up --build -d
docker compose exec web python manage.py bootstrap_admin admin@your-school.edu
```

The bootstrap command prompts securely for a password and creates a verified operator. Other teachers register and verify email. The base Compose file expects an existing external `npm` network and an upstream reverse proxy that terminates HTTPS. Forward to `exatest-proxy:80`, preserving `X-Forwarded-Proto` and `X-Real-IP`; only the upstream proxy should expose public ports.

Compose mounts its Caddy configuration from `compose.yaml`, overriding the configuration built into the image. After documentation or proxy changes, run `docker compose up -d --build --no-deps --force-recreate proxy`. Confirm `/docs/`, a nested guide and workspace Help load correctly. The documentation is served directly as static pages; missing guides return a documentation 404 rather than the application shell. See [operations](../OPERATIONS.md) for deployment smoke checks and the disposable Compose proxy regression test.

## Origin and storage

`PUBLIC_ORIGIN` is bound into SEB delivery configuration. Changing an installation's origin requires new deliveries/configurations and Strict build keys. PostgreSQL and media live in persistent volumes. Ordinary Compose shutdown preserves them; volume removal deletes data. Follow [backup and restore](../OPERATIONS.md) before upgrades.

## Health and release checks

Check `/api/v1/health`, `docker compose ps` and application/worker logs. Verify real email delivery, a full teacher/student workflow, SEB native devices, backup restoration and capacity on your actual HTTPS deployment. Local browser checks are not production acceptance. [Validation](../VALIDATION.md) records measured results and remaining limitations.
