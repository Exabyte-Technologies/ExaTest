# Operations

## Services and configuration

`proxy` serves the React build and documentation over internal HTTP port 80; the upstream reverse proxy provides HTTPS through the existing external `npm` network. `web` runs four Gunicorn workers with four threads each; `worker` finalizes deadlines; `export-worker` renders reports and cleans expired exports; `media-worker` inspects files, normalizes recordings and produces PDF previews; `code-worker` forwards bounded jobs to the separate runner; `db` is PostgreSQL; `migrate` applies schema migrations before startup.

Required production settings are in `.env.example`. Keep `.env` out of version control. `PUBLIC_ORIGIN` is immutable for an existing SEB delivery: changing it requires new deliveries/configurations (and new Browser Exam Keys in Strict mode). Do not put an extra reverse proxy in front without reviewing forwarded-host/protocol handling. The app trusts `X-Real-IP` only with `TRUST_PROXY=1`, set by Compose, and only the internal app network should reach Gunicorn.

The upstream proxy must preserve `X-Forwarded-Proto` and `X-Real-IP` when forwarding to `exatest-proxy:80`. Compose mounts its inline `caddyfile` configuration over `/etc/caddy/Caddyfile`; changing only `deploy/Caddyfile` does not change that deployment. Both configurations serve `/docs/` as static HTML with documentation-specific security headers. Keep any extra upstream CSP or framing headers from overriding these path-specific rules: the Help iframe needs same-origin documentation framing, and Tawk.to is allowed only on documentation pages.

Check status:

```sh
docker compose ps
docker compose logs --tail=100 web worker media-worker code-worker export-worker proxy
```

`/api/v1/health` checks the database. Access logs omit request bodies; Caddy does not enable access logs, avoiding persistence of launch tokens. Django’s admin provides operator account administration and a read-only audit-event viewer. Student passwords and recovery codes are hashed. No service retrieves existing student passwords.

## Back up

Back up PostgreSQL and the media volume together during a maintenance window. Stop starts/writes first to make a coherent backup. Volumes survive ordinary `docker compose down`; never use `down --volumes` unless deliberately deleting all records.

```sh
mkdir -p backups
chmod 700 backups
docker compose stop proxy web worker export-worker media-worker code-worker
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backups/exatest.dump
docker compose run --rm --no-deps --entrypoint tar web -czf - -C /app/media . > backups/media.tar.gz
docker compose start web worker export-worker media-worker code-worker proxy
```

Encrypt backups and restrict their access. Store an off-host copy and record the application revision and `.env` separately in your secret store.

## Restore

Use the same application revision and an empty destination installation. Start PostgreSQL, restore its dump, restore media, then run migrations and start services. Test this procedure on a separate host before relying on backups.

```sh
docker compose up -d db
docker compose exec -T db sh -c 'pg_restore --clean --if-exists -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < backups/exatest.dump
docker compose run --rm --no-deps --entrypoint tar web -xzf - -C /app/media < backups/media.tar.gz
docker compose up -d
```

If restoring into a database without existing schema, omit `--clean --if-exists`. Existing browser sessions in the backup may have expired; students can resume with credentials or recovery codes subject to original deadlines.

## Updates

Schedule maintenance outside active exams. Back up, obtain reviewed source, then run `docker compose up --build -d`. Schema migrations are versioned and forward-only. Application rollback alone may not reverse a database migration; restore the matching backup where necessary. Preserve volumes and secrets.

For documentation/proxy-only changes, rebuild and recreate just that service:

```sh
docker compose up -d --build --no-deps --force-recreate proxy
python3 tools/docs_smoke_test.py https://your-exatest-domain.example
```

Verify `/docs` redirects to `/docs/`, nested guides and search load, and an unknown guide returns a documentation 404 instead of the React application. Check workspace Help as well. Before deployment, `npm run test:docs:proxy --prefix frontend` runs the HTTP checks through the actual Compose-mounted Caddy configuration in disposable containers; it does not start the database or modify running Compose services.

## Monitoring and capacity

Monitor HTTP errors, p95 answer-save latency, database CPU/connections, disk usage, backup success and worker health. Start capacity validation on a reference Linux host with 4 vCPU, 8 GB RAM and SSD storage; the intended first-release capacity is 200 concurrent students, not a measured guarantee.

`tools/load_test.py` tests a browser-permitted **disposable name-entry delivery** with concurrent starts, repeated saves and submission. It writes real attempts; use a staging installation, never an active class delivery. Run it against PostgreSQL over the actual HTTPS proxy and record host details and the output. The required target is p95 saves below one second and zero lost acknowledged answers. Default timing simulates one save every 10 seconds for one minute. Increase duration for endurance tests.

```sh
python3 tools/load_test.py https://staging.example.com DELIVERY_UUID --students 200 --rounds 6 --interval 10
```

The benchmark must also confirm that startup traffic does not throttle an entire class behind one NAT. A single-host Compose deployment is not high availability. Multi-host operation, object storage and failover are later work.

## Local recovery and TLS rehearsal

With the seeded localhost demo running and no class using it, run:

```sh
python3 tools/recovery_drill.py --run-local-demo-drill
```

This briefly stops the local preview to take a coherent database/media backup, restarts it and verifies saved answers and images, then restores into a uniquely named isolated Compose project. It checks all model/media hashes, recovery/submission, Secure cookies, private media and 200 students over certificate-verified local HTTPS. Only the new clone and its volumes are removed. Private dumps and evidence remain under ignored `artifacts/exatest-drill-*/` with a restricted directory. The local CA is supplied directly to test clients; no system trust settings are changed. Do not use this seeded-demo command against production data.

## Expanded question services

See [question service operations](guides/question-services.md) for protected storage, per-question/attempt limits, queued validation, stale jobs and runtime pinning. The optional coding runner belongs on a separate Linux VM with its own credentials, database and internal worker network; follow `deploy/runner/README.md`. Native capture/editor/file/PDF acceptance is recorded separately in [SEB acceptance](SEB-ACCEPTANCE.md).
