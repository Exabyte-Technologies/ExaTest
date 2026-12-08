# Operate question services

## Upgrade and start

Apply migrations 0010 and 0011 with `python backend/manage.py migrate`. Back up the database and private media together. Run the API, existing exam worker/export worker, **media worker** (`process_media --loop`) and **code forwarding worker** (`process_code_runs --loop`). The media-worker Docker target installs FFmpeg/Poppler; app containers never compile student source. `migrate` and `runner-init` are one-shot services that exit with code 0 after successful setup.

The main Compose file wires `CODE_RUNNER_URL`, `CODE_RUNNER_TOKEN`, `CODE_RUNNER_LANGUAGES`, `CODE_RUNNER_MEMORY_KB`, `ATTEMPT_ASSET_LIMIT_MB`, `FILE_RESPONSE_LIMIT_MB`, `AUDIO_RESPONSE_LIMIT_MB`, `VIDEO_RESPONSE_LIMIT_MB` and `RECORDING_LIMIT_SECONDS` to application services. Set `COMPOSE_PROFILES=code-runner` in the stack environment to start `code-worker`, `runner-init`, `runner-api`, `runner-worker`, `runner-db` and `runner-redis`. The empty default skips building and starting them, and the web app starts independently. Credentials are generated automatically in private persistent volumes and reused across updates; there is no public runner port. Leave URL/token blank for automatic setup. Set both explicitly only for an external runner. See `deploy/runner/README.md` for Linux prerequisites, network placement and verification commands.

## Data and states

Author PDFs and sanitized images are bound to a test. Published versions preserve their nested asset URLs; test copies create owned copies and remap every reference. Response assets bind to an attempt, question and kind. Range requests are authenticated and private/no-store. GET metadata/preview and original/playback requests enforce the same attempt and teacher-work permissions.

Upload sessions accept sequential, checksummed 1 MB chunks and reject conflicting retries, cross-attempt IDs, stale revisions, state/deadline changes and quota overflow. Completed files cannot accept new chunks. The server joins only acknowledged parts. `process_media` claims jobs, validates duration/resolution, normalizes playback and generates protected PDF previews; stale claims become retryable after ten minutes. Originals are preserved on failure. Monitor processing errors and disk usage; do not expose raw media as a static directory.

Code runs persist source/hash, pinned language, control revision, state and bounded result. The forwarding worker makes authenticated Judge0 requests; its process has no local execution path. Runs expire after three minutes when stuck. Runtime catalogs cache for 60 seconds. Changes to active exam control invalidate access to prior Run output.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Recording cannot start | HTTPS/localhost secure context, OS permission, SEB microphone/camera settings, MediaRecorder availability; permit upload fallback only if intended |
| Upload retained on device | Connection, active exam/revision, size/quota; retry while running, or discard with confirmation |
| Attachment failed | Read validation message; verify extension/content, duration, resolution, and worker tools; original is teacher-accessible |
| Compatible PDF stays pending | Media worker running, Poppler installed, storage writable; review worker failures |
| Coding catalog empty | URL/token/network reachability and installed language allowlist |
| Code run stays queued | `process_code_runs`, Judge0 workers, cgroup v2 delegation and runner health |
| Runtime changed | Re-select installed version in a new draft/delivery; never silently substitute a published runtime |

## Acceptance

Run the full backend/frontend suites, docs/proxy checks and real audio/video/PDF processing. Run actual sandbox probes for success, compile/runtime failure, CPU/wall/memory/output limits, blocked network and private filesystem isolation. Browser checks do not prove native SEB capture, editor frames, file selection or exit behavior on Windows/macOS/iPadOS. Record those results separately in [SEB acceptance](../SEB-ACCEPTANCE.md).

Per-question installation caps may lower the classroom maxima. Publishing validates these caps; teachers should lower the corresponding question settings when an operator sets a lower ceiling. Existing snapshots remain immutable, but uploads/processing still enforce the operator ceiling. Smaller whole-attempt quotas include previously acknowledged attempts at replacement uploads.

## Bundled runner resources and recovery

The bundled API and sandbox worker default to one CPU each, with one concurrent execution. Configure `RUNNER_CONCURRENCY`, `RUNNER_API_CPUS`, `RUNNER_API_MEMORY`, `RUNNER_WORKER_CPUS` and `RUNNER_WORKER_MEMORY` to match the Docker host. Media caps use `MEDIA_WORKER_CPUS`/`MEDIA_WORKER_MEMORY`. A one-vCPU host can start the stack; class capacity depends on memory, chosen runtimes and load testing. Linux cgroup v2 and privileged sandbox support are required when execution is enabled.

Back up `runner-config`, `runner-client` and `runner-postgres` together while runner services are stopped. `runner-init` preserves credentials on redeploy and repairs derived files; it refuses unsafe automatic password rotation if credential state is lost. Do not delete only a runner configuration volume. Authenticated API health must pass before code-worker startup; web does not wait for the runner. First startup can take several minutes for Judge0 database setup.

Execution is optional: `COMPOSE_PROFILES=` skips the runner image and all six execution services; `COMPOSE_PROFILES=code-runner` enables them. Put this variable in the deployment environment used to resolve Compose. With execution off, students can still write/save/submit code, teachers can grade it, and the Run button is hidden. If runner services are already running, stop just those services once as described in [operations](../OPERATIONS.md); their data volumes remain intact.
