# Architecture and data flow

ExaTest uses React/TypeScript for the application, Django/DRF for the API, PostgreSQL for production persistence and Caddy for static serving/HTTPS. It requires neither Redis nor an AI account. The documentation is generated static HTML with a small separate client script.

![ExaTest service and request architecture](../assets/architecture.svg "Only Caddy exposes public ports. Application/database workers communicate on the internal network; PDF Chromium has no external rendering network.")

## Services

| Service | Responsibility |
| --- | --- |
| proxy | Serve application/docs/assets, terminate HTTPS, apply path-scoped headers and reverse proxy API/admin/static requests |
| web | Django behind four Gunicorn workers with four threads, request-time validation, authentication, grading and attempt lifecycle |
| worker | Finalize expired attempts/checkpoint timeouts about every five seconds; scan grouped notifications at most every 30 seconds |
| export-worker | Queue/render PDF/ZIP/CSV jobs, notify completion/failure and clean expired snapshots/files |
| db | PostgreSQL state, session data, rate buckets, grants, notifications and queues |
| migrate | Apply versioned schema changes before dependent services start |

## Main data boundaries

Tests are editable drafts. Deliveries reference immutable test versions. Attempts hold revision-controlled working answers and control state. Submissions/history preserve previous versions for reopening/review. Rosters reuse global student accounts. Grants are scoped independently to tests, rosters or deliveries and are resolved against current delegation authority.

Answer revisions prevent stale overwrite. Control revisions prevent commands/edits racing with changed exam state. Grading revisions prevent stale marking. Request IDs make retries idempotent, but mismatched request payloads are refused. Session-bound student operations and SEB proof are checked before work is exposed or accepted.

## Browser delivery

The app sends adaptive status/chat deltas rather than a second parallel chat poller. Saves include current status. Local pending work helps reconnect on the same device; server acknowledgement is authoritative. PDF rendering uses trusted HTML, bundled fonts and a browser isolated from external fetching.

## Documentation isolation

Documentation is built from repository Markdown and served under `/docs/`, independently of the exam API. Help embeds it in a same-origin iframe. Only documentation HTML includes the supplied Tawk support initializer. The app/exam CSP does not allow Tawk scripts, and no application identity/work is passed to the widget. Tawk's service is external and subject to its own availability; guides remain readable if it is blocked.
