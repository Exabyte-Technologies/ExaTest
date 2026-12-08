# ExaTest

A Docker-hosted testing platform for teachers and students. Built with React, TypeScript, Django, PostgreSQL and Safe Exam Browser integration.

## What is included

- Verified email/password teacher accounts and password recovery.
- Reusable individual student accounts, bulk credential generation, one-time credential exports, and password resets.
- Accepted invitations for test, roster and delivery sharing, with presets, granular permissions, delegation and self-removal.
- Teacher inbox for sharing decisions, assistance, device warnings, grouped progress and completed exports.
- Required first/last name entry with optional teacher-defined text, number, date and dropdown fields.
- 22 question types: choices, Text answers, paragraph blanks, rich essays/PDF references, numbers, dropdowns, ordering, hotspots, matching, tables/scales, classification, hot text, drawing, coding, private files and audio/video.
- Rich option text/images, opt-in formatting, private answer keys/rubrics, exact or component partial credit, ungraded surveys, reordering, duplication and preview.
- Immutable delivery snapshots, schedules, timers, per-student accommodations and retakes.
- Website-managed SEB settings, generated `.seb` files and Config Keys, Automatic verification without manual keys, and optional Strict build verification.
- SEB-required or browser-permitted deliveries, launch links, revision-controlled configuration downloads and settings locked after students begin.
- Live proctoring with separate admission and pause controls, a Unified start waiting room, class time extensions, announcements, hand requests, and private replies.
- Chat-style announcements and private assistance, a movable student chat window, searchable students and announcement deletion.
- A separate Check your work page, confirmation before submission and an owner-controlled early submission policy.
- Device-local pending saves, post-submission recovery codes/email, one-use recovery QR links, revision-controlled autosaves and server-side deadlines.
- Adaptive status refresh with chat deltas, save-aware polling, hidden/offline suspension and reconnect checks. See [chat and recovery](docs/CHAT-PROCTORING.md).
- Live attempt monitoring, manual grading, teacher-controlled results release and CSV exports.
- Compact student clock and supported-device battery indicators, with low-battery warnings. See [sharing and inbox](docs/SHARING-INBOX.md).

Expanded exam tools include bulk student actions, recoverable response Trash, teacher-released saved attempts with six-digit reentry, untimed accommodations, rich essays, highlights/notes, an option eliminator, line reader, configurable timer visibility, and separate receipt/results screens. See [exam tools and attempt management](docs/EXAM-TOOLS.md).

The expanded system includes resumable checksummed media uploads, compatible PDF/playback processing, and an optional isolated coding runner in the Docker deployment. Start with [question guides](docs/guides/questions.md), [question service operations](docs/guides/question-services.md) and the [runner setup](deploy/runner/README.md). Further ideas are in [the roadmap](docs/ROADMAP.md).

## Documentation

Open `/docs/` for the complete public, searchable platform documentation, including teacher/student walkthroughs and a separate Technical section. The signed-out homepage links to it; workspace Help embeds the same site. Guides include fictional app screenshots and accessible lifecycle/recovery/service diagrams.

Sources and navigation are in `docs/`; `npm run build --prefix frontend` builds the app and static documentation together. `npm run test:docs --prefix frontend`, `python3 tools/check_docs.py` (after build), and `DEBUG=1 .venv/bin/python tools/update_docs_reference.py --check` verify templates, links/assets and registry coverage. The documentation alone includes the configured Tawk.to support widget.

Compose mounts its Caddy configuration from `compose.yaml`, overriding the image's `deploy/Caddyfile`. After pulling documentation or proxy changes, rebuild and recreate the proxy with `docker compose up -d --build --no-deps --force-recreate proxy`. Check `/docs/` and a nested guide; missing guides must return the documentation's own 404 page. `npm run test:docs:proxy --prefix frontend` builds a disposable proxy and tests the actual Compose-mounted configuration, scoped security headers and upstream forwarding without starting or changing the installation's services.

## Local development

Requires Python 3.13 and Node.js 24 or later (Docker builds use Node.js 26). SQLite is used only for convenient local development; production uses PostgreSQL.

```sh
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm ci --prefix frontend
DEBUG=1 .venv/bin/python backend/manage.py migrate
DEBUG=1 .venv/bin/python backend/manage.py seed_demo --expanded
```

Run these in separate terminals:

```sh
DEBUG=1 .venv/bin/python backend/manage.py runserver 127.0.0.1:8000
npm run dev --prefix frontend
DEBUG=1 .venv/bin/python backend/manage.py expire_attempts --loop
DEBUG=1 .venv/bin/python backend/manage.py process_media --loop
DEBUG=1 .venv/bin/python backend/manage.py process_code_runs --loop
```

Open [http://localhost:5173](http://localhost:5173). Use that hostname consistently; `PUBLIC_ORIGIN` defaults to this URL. SEB requires a trusted HTTPS origin for actual device testing, not this HTTP development server.

Demo seeding is explicit, idempotent, and disabled unless `DEBUG=1`:

| Role | Username | Password |
| --- | --- | --- |
| Teacher | teacher@example.com | ExampleTeacher!28 |
| Student | example-student | ExampleStudent!28 |

Demo data is labelled as examples and includes a normal-browser practice delivery. Do not use these credentials in production. With the development console email backend, verification and recovery links print in the backend terminal.

## Local Docker preview

With Docker running, copy `.env.example` to `.env` and set unique secrets as below. Then:

```sh
docker compose -f compose.yaml -f compose.local.yaml up --build -d
docker compose -f compose.yaml -f compose.local.yaml exec web python manage.py seed_demo
```

Open [http://localhost:8080](http://localhost:8080). This override binds only to localhost and enables development settings. Use it for previewing browser-permitted tests, never for production exams or real student data. Production SEB testing needs trusted HTTPS.

## Docker production deployment

1. Point your domain’s DNS at the Docker host. Open ports 80 and 443, including UDP 443 if desired.
2. Copy `.env.example` to `.env` and configure the domain, exact HTTPS origin, PostgreSQL password and SMTP settings. Generate a unique application secret with `python3 -c 'import secrets; print(secrets.token_urlsafe(64))'`.
3. Start Docker and run:

```sh
docker compose up --build -d
docker compose exec web python manage.py bootstrap_admin admin@your-school.edu
```

The base Compose configuration connects the internal HTTP proxy on port 80 to the existing external `npm` network. Configure your upstream reverse proxy to provide HTTPS and forward to `exatest-proxy:80`, preserving `X-Forwarded-Proto` and `X-Real-IP`. A one-shot migration service must complete before web/worker startup. The bootstrap command prompts securely for an admin password; this account is verified immediately. Other teachers use open registration with email verification.

Only the reverse proxy exposes ports. PostgreSQL and question media use persistent Docker volumes. The worker finalizes expired attempts every five seconds; request handling also checks deadlines. No external AI or ChatGPT account is needed. Code execution is off by default on Docker deployments. Set `COMPOSE_PROFILES=code-runner` in the stack environment to start Judge0, its sandbox worker and private Redis/PostgreSQL. Leave `COMPOSE_PROFILES` empty to skip downloading/building/starting those services; the rest of the app starts independently, and students can still submit code for teacher marking. A one-shot `runner-init` generates persistent credentials, and the app reads its token from a read-only volume. Leave `CODE_RUNNER_URL` and `CODE_RUNNER_TOKEN` blank to use this bundled runner. See [runner operation](deploy/runner/README.md).

Full [operations and backup instructions](docs/OPERATIONS.md), [SEB setup](docs/SEB.md), [API overview](docs/API.md), and [validation checklist](docs/VALIDATION.md) are included.

## Checks

```sh
DEBUG=1 .venv/bin/python backend/manage.py test exams
DEBUG=1 .venv/bin/python backend/manage.py check
DEBUG=1 .venv/bin/python backend/manage.py makemigrations --check --dry-run
npm run build --prefix frontend
npm test --prefix frontend
docker compose --env-file .env.example config --quiet
```

Actual Windows/macOS/iOS/iPadOS SEB acceptance and the 200-student production benchmark are release gates; automated key-verification tests alone do not establish native-device compatibility or production capacity.

Run the media worker with FFmpeg and Poppler installed, or use its Docker target. The optional `seed_demo --expanded` practice includes all 22 types. For local browser verification, see `tools/test_question_browser.py`; its capture devices are explicit test doubles. Real sandbox probes are in `tools/test_code_runner.py`.

## License and fonts

The existing GPL-3.0 license is preserved. General Sans is bundled locally for reliable exam delivery under the Indian Type Foundry Free Font License; see `frontend/src/assets/FONT-LICENSE.txt` and its upstream link. No external font request is made during an exam.

## Source and license

The canonical checkout is `~/Files/GitHub/ExaTest/`. Application source is released under the repository’s [GPL-3.0 license](LICENSE). Bundled font attribution and terms are in [FONT-LICENSE.txt](frontend/src/assets/FONT-LICENSE.txt). Runtime secrets, databases, backups, dependency directories and generated builds are excluded by `.gitignore`.

The client targets the Windows, macOS and Apple mobile device families supported by SEB. See [compatibility and local testing](docs/COMPATIBILITY.md) for the current evidence and native acceptance limits.

Teacher review, submission reopening, grading modes, reports, account settings, and credential exports are described in [Teacher review and reports](docs/TEACHER-REVIEW.md). Run the `export-worker` Compose service for PDF/ZIP exports and expiry cleanup.
