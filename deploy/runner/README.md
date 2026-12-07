# ExaTest isolated code runner

This is a separate Judge0 CE 1.13.1 service with Isolate 2.7 for Linux cgroup v2. The base Judge0 image is pinned by digest. Vendored unmodified Isolate source, license and archive checksum are recorded in [UPSTREAM.md](UPSTREAM.md). The Dockerfile records integration changes.

## Production prerequisites

Use a dedicated Linux VM with cgroup v2, Docker Engine/Compose, amd64 runtime support, and sufficient RAM/disk for compiler images. Keep it separate from the ExaTest application VM. The worker requires privileged namespace/mount/cgroup operations; this privilege must be confined to the dedicated runner VM. Do not mount the host root, Docker socket, ExaTest source, media, application database or secrets into the runner. Never disable Isolate, cgroups or network isolation to make a job pass.

The worker and its Postgres/Redis are on an internal network. Only the authenticated API service joins the API bridge. Its published endpoint binds to `127.0.0.1:2358` by default. For a separate application VM, use a private interface plus firewall/TLS or an authenticated tunnel; permit only the app's forwarding worker. Do not expose an unauthenticated endpoint to the Internet. The runner database contains submitted source, so apply retention/backups appropriate to your institution.

## Generate and start

From the repository root:

```sh
python3 deploy/runner/init.py
# Generates private deploy/runner/.env and judge0.conf; refuses overwrite.
docker compose --env-file deploy/runner/.env -f deploy/runner/compose.yaml build
docker compose --env-file deploy/runner/.env -f deploy/runner/compose.yaml up -d
```

The image builds Isolate for the Linux VM's native architecture. Official Judge0 runtimes are amd64; Docker Desktop on Apple silicon can emulate them for controlled local tests. Production acceptance should use the actual VM architecture/runtime versions. Do not use emulated local timings to size a production class.

Set the app's `CODE_RUNNER_URL` to the private API origin and `CODE_RUNNER_TOKEN` to `AUTHN_TOKEN` in the private configuration. Do not paste tokens in URLs or commit them. For app containers on Docker Desktop, a loopback host endpoint may be reached via `host.docker.internal` only when the chosen bind/firewall permits it. A host-run local API can use `http://127.0.0.1:2358`. `CODE_RUNNER_LANGUAGES` optionally narrows installed numeric IDs. Start `process_code_runs --loop` in the app deployment. The media worker is a different service.

Configuration disables student network, compiler/command overrides, callbacks, additional archives and batch/wait/delete endpoints. The application independently sends fixed bounded job parameters. Individual runtime versions remain pinned in published questions; changing an installed runtime requires a new validated definition.

## Verify before enabling

```sh
python3 tools/test_code_runner.py --config deploy/runner/judge0.conf
```

The controlled probes cover unauthenticated denial, Python success, compiled C++ success, compile/runtime errors, CPU/memory/output limits and denied access to runner networking/private files/environment. They exercise real Isolate jobs. They do not establish acceptance for every installed runtime. Test each runtime you intend to offer, including its memory/startup needs, before publishing it to students.

Check worker startup for cgroup errors and run a test through ExaTest's editor as well. The app must still save source when Run is unavailable. Pause/expiry/control changes must stop new runs and hide invalidated output. Source never executes in Django or its queue worker.

Stop this runner project with its exact Compose project name. For a disposable test only, `down --volumes` also removes its source/result database. Never run volume deletion against a production project. Update pinned dependencies and rerun probes as part of security maintenance; do not assume a successful old probe certifies a future host or runtime.
