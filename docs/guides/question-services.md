# Operate question services

## Upgrade and start

Apply migrations 0010 and 0011 with `python backend/manage.py migrate`. Back up the database and private media together. Run the API, existing exam worker/export worker, **media worker** (`process_media --loop`) and **code forwarding worker** (`process_code_runs --loop`). The media-worker Docker target installs FFmpeg/Poppler; app containers never compile student source.

The main Compose file wires `CODE_RUNNER_URL`, `CODE_RUNNER_TOKEN`, `CODE_RUNNER_LANGUAGES`, `CODE_RUNNER_MEMORY_KB`, `ATTEMPT_ASSET_LIMIT_MB`, `FILE_RESPONSE_LIMIT_MB`, `AUDIO_RESPONSE_LIMIT_MB`, `VIDEO_RESPONSE_LIMIT_MB` and `RECORDING_LIMIT_SECONDS` to application services. The runner has its own Compose project and database. Generate its private configuration with `deploy/runner/init.py`; generated secrets are ignored by Git. See `deploy/runner/README.md` for Linux prerequisites, network placement and verification commands.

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
