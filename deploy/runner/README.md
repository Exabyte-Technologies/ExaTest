# ExaTest isolated code runner

This is a separate Judge0 CE 1.13.1 service with Isolate 2.7 for Linux cgroup v2. The base Judge0 image is pinned by digest. Vendored unmodified Isolate source, license and archive checksum are recorded in [UPSTREAM.md](UPSTREAM.md). The Dockerfile records integration changes.

## Automatic main deployment

The repository's root `compose.yaml` includes the runner. Execution is disabled by default. Set `COMPOSE_PROFILES=code-runner` in the stack `.env`/deployment environment and deploy with `docker compose up -d --build` to enable it; no extra stack or manually entered runner key is required. Leave `COMPOSE_PROFILES` empty on smaller servers: the runner image and its six optional services are skipped while the core app starts independently. Coding answers still save and can be teacher marked. Leave `CODE_RUNNER_URL` and `CODE_RUNNER_TOKEN` blank. The one-shot `runner-init` creates credentials in persistent `runner-config`/`runner-client` volumes; the app mounts only the client token read-only. The API and sandbox mount no application secrets or data. Redis and runner Postgres use their generated passwords.

The main runner API has no published port. Only `web` and `code-worker` join its private client network. Only code-worker waits for its authenticated health check; web starts independently of the runner. Credentials are read lazily when execution is requested, so missing initialization cannot prevent the core app from starting. Initial database setup may take several minutes. `runner-init` exiting with code 0 is expected, like `migrate`.

Defaults use one CPU per runner container, one concurrent job and a 1 GB worker limit. Override `RUNNER_CONCURRENCY`, `RUNNER_API_CPUS`, `RUNNER_API_MEMORY`, `RUNNER_WORKER_CPUS` and `RUNNER_WORKER_MEMORY` when sizing the installation. CPU caps can share a one-vCPU host; memory/runtime/class capacity must still be measured. Back up `runner-config`, `runner-client` and `runner-postgres` together. Initialization reuses saved credentials and will not silently reset an existing database's password.

The sandbox still needs privileged namespace/mount/cgroup operations and Linux cgroup v2; use a Docker host dedicated to ExaTest. For a stronger host boundary, the separately deployed runner described below remains supported. Setting both `CODE_RUNNER_URL` and `CODE_RUNNER_TOKEN` overrides the managed client configuration; the standard Compose stack starts its bundled containers only when `COMPOSE_PROFILES=code-runner`.

## Separate-host production prerequisites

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

For the bundled deployment, these commands build disposable verification images and exercise the main Compose wiring without reading the installation `.env` or changing its services:

```sh
python3 tools/test_runner_config.py
python3 tools/test_code_runner_profiles.py
docker build --target runner-init -t exatest-managed-runner-init-check .
docker build --target app -t exatest-managed-app-check .
docker build --platform linux/amd64 -t exatest-managed-runner:1.13.1-isolate2.7 deploy/runner
python3 tools/test_managed_runner.py
```

The integration check starts an owned local project, verifies authenticated language discovery and teacher/student HTTP Runs, recreates the initializer and restarts clients to verify credential persistence, then performs real resource/isolation probes. Its temporary services/volumes are removed afterward. `--keep` preserves only that owned test project for diagnosis.

For the separate-host deployment, use:

```sh
python3 tools/test_code_runner.py --config deploy/runner/judge0.conf
```

The controlled probes cover unauthenticated denial, Python success, compiled C++ success, compile/runtime errors, CPU/memory/output limits and denied access to runner networking/private files/environment. They exercise real Isolate jobs. They do not establish acceptance for every installed runtime. Test each runtime you intend to offer, including its memory/startup needs, before publishing it to students.

Check worker startup for cgroup errors and run a test through ExaTest's editor as well. The app must still save source when Run is unavailable. Pause/expiry/control changes must stop new runs and hide invalidated output. Source never executes in Django or its queue worker.

Stop this runner project with its exact Compose project name. For a disposable test only, `down --volumes` also removes its source/result database. Never run volume deletion against a production project. Update pinned dependencies and rerun probes as part of security maintenance; do not assume a successful old probe certifies a future host or runtime.

The profile-plan check verifies both production/local configurations and uses Docker dry-run builds to prove that disabled execution excludes its heavy image and that enabled execution builds the shared runner image only once. `tools/test_code_runner_disabled.py` exercises all seven core services without a runner or token file; pass `--browser` for the built student editor/autosave/submission check. Its default verification image names are listed in `--help`.
