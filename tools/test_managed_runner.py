#!/usr/bin/env python3
"""Verify the main Compose runner wiring in an owned, disposable local project.

Uses prebuilt app/runner/init images (see --help), real PostgreSQL/Redis/Isolate,
HTTP code Runs, authenticated readiness, persistence on redeploy, and isolation
probes. Never reads installation credentials or changes existing services.
"""
import argparse
import http.cookiejar
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.request import HTTPCookieProcessor, Request, build_opener
import uuid
from test_docs_proxy import compose_config

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-image", default="exatest-managed-app-check")
    parser.add_argument(
        "--runner-image", default="exatest-managed-runner:1.13.1-isolate2.7"
    )
    parser.add_argument("--init-image", default="exatest-managed-runner-init-check")
    parser.add_argument(
        "--keep",
        action="store_true",
        help="Keep only this owned test project for diagnosis.",
    )
    args = parser.parse_args()
    project = "exatest-managed-check-" + uuid.uuid4().hex[:8]
    config = compose_config(
        "compose.yaml",
        environment={
            "COMPOSE_PROFILES": "code-runner",
            "CODE_RUNNER_URL": "",
            "CODE_RUNNER_TOKEN": "",
            "POSTGRES_DB": "exatest",
            "POSTGRES_USER": "exatest",
            "RUNNER_CONCURRENCY": "1",
            "RUNNER_API_CPUS": "1",
            "RUNNER_WORKER_CPUS": "1",
            "RUNNER_API_MEMORY": "768m",
            "RUNNER_WORKER_MEMORY": "1g",
        },
    )
    config["name"] = project
    services = config["services"]
    wanted = {
        "db",
        "migrate",
        "web",
        "code-worker",
        "runner-init",
        "runner-db",
        "runner-redis",
        "runner-api",
        "runner-worker",
    }
    config["services"] = services = {
        key: value for key, value in services.items() if key in wanted
    }
    with socket.socket() as port_probe:
        port_probe.bind(("127.0.0.1", 0))
        port = port_probe.getsockname()[1]
    origin = "http://127.0.0.1:" + str(port)
    for name, service in services.items():
        service.pop("container_name", None)
        service.pop("build", None)
        if name in {"db", "migrate", "web", "code-worker"} and name != "db":
            service["image"] = args.app_image
            service["environment"].update(
                DEBUG="1", PUBLIC_ORIGIN=origin, ALLOWED_HOSTS="127.0.0.1,localhost"
            )
        elif name in {"runner-api", "runner-worker"}:
            service["image"] = args.runner_image
        elif name == "runner-init":
            service["image"] = args.init_image
    services["web"]["ports"] = [
        {
            "target": 8000,
            "published": str(port),
            "host_ip": "127.0.0.1",
            "protocol": "tcp",
        }
    ]
    # Preserve the actual service wiring while isolating all named resources.
    for resource in config["volumes"].values():
        resource.pop("name", None)
    config["networks"].pop("npm", None)
    for resource in config["networks"].values():
        resource.pop("name", None)
    assert not services["runner-api"].get("ports")
    assert set(services["runner-worker"]["networks"]) == {"runner-backend"}
    assert set(services["web"]["networks"]) == {"backend", "runner-client"}
    assert config["networks"]["runner-client"]["internal"]
    assert config["networks"]["runner-backend"]["internal"]
    assert services["web"]["environment"]["CODE_RUNNER_TOKEN"] == ""
    assert services["web"]["environment"]["CODE_RUNNER_URL"] == "http://runner-api:2358"
    assert services["runner-worker"]["cpus"] <= 1
    assert not any(
        mount.get("source") in {"media", "postgres"}
        for mount in services["runner-worker"]["volumes"]
    )

    directory = Path(tempfile.mkdtemp(prefix=project + "-"))
    file = directory / "compose.json"
    file.write_text(json.dumps(config))
    command = [
        "docker",
        "compose",
        "--profile",
        "code-runner",
        "-p",
        project,
        "-f",
        str(file),
    ]

    def compose(*args, capture=False):
        return subprocess.run(
            [*command, *args],
            check=True,
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE if capture else None,
        ).stdout

    def digest():
        value = compose(
            "exec",
            "-T",
            "web",
            "python",
            "-c",
            "from config.runner_credentials import runner_token; import hashlib,os; print(hashlib.sha256(runner_token(os.environ).encode()).hexdigest())",
            capture=True,
        ).strip()
        assert len(value) == 64
        return value

    try:
        print(
            "Starting automatic runner with no manually provided credentials: "
            + project,
            flush=True,
        )
        compose(
            "up",
            "-d",
            "--wait",
            "--wait-timeout",
            "360",
            "web",
            "code-worker",
            "runner-worker",
        )
        first_digest = digest()

        def client():
            jar = http.cookiejar.CookieJar()
            opener = build_opener(HTTPCookieProcessor(jar))

            def request(path, data=None, method=None):
                csrf = next(
                    (cookie.value for cookie in jar if cookie.name == "csrftoken"), ""
                )
                req = Request(
                    origin + "/api/v1" + path,
                    data=json.dumps(data).encode() if data is not None else None,
                    method=method,
                    headers={
                        "Content-Type": "application/json",
                        "X-CSRFToken": csrf,
                        "Referer": origin + "/",
                    },
                )
                with opener.open(req, timeout=30) as response:
                    return json.load(response)

            request("/session")
            return request

        compose("exec", "-T", "web", "python", "manage.py", "seed_demo", "--expanded")
        teacher = client()
        teacher(
            "/auth/login",
            {"email": "teacher@example.com", "password": "ExampleTeacher!28"},
        )
        catalog = teacher("/coding/languages")
        assert catalog["ready"] and len(catalog["languages"]) > 10, catalog
        print(
            "Managed token loaded; authenticated installed runtime catalog is ready.",
            flush=True,
        )
        tests = teacher("/tests")
        test = next(
            item for item in tests if item["title"] == "Expanded question practice"
        )
        test = teacher("/tests/" + str(test["id"]))
        question = next(q for q in test["questions"] if q["type"] == "coding")
        run = teacher(
            "/tests/" + str(test["id"]) + "/code-runs",
            {"question": question, "source": "print(42)", "stdin": ""},
        )

        def wait(run, request):
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                result = request("/code-runs/" + run["id"])
                if result["state"] not in ("queued", "running"):
                    assert (
                        result["state"] == "finished"
                        and result.get("stdout", "").strip() == "42"
                    ), result
                    return
                time.sleep(0.5)
            raise AssertionError("Code Run did not finish.")

        wait(run, teacher)
        delivery = next(
            item
            for item in teacher("/deliveries")
            if item["title"] == "Expanded formats practice"
        )
        student = client()
        attempt = student(
            "/deliveries/" + delivery["id"] + "/enter",
            {
                "mode": "account",
                "username": "example-student",
                "password": "ExampleStudent!28",
            },
        )
        q = next(q for q in attempt["questions"] if q["type"] == "coding")
        student(
            "/attempts/" + attempt["id"] + "/save",
            {
                "revision": attempt["revision"],
                "control_revision": attempt["control_revision"],
                "answers": {q["id"]: {"kind": "coding", "source": "print(42)"}},
            },
        )
        run = student(
            "/attempts/" + attempt["id"] + "/code-runs",
            {
                "question_id": q["id"],
                "source": "print(42)",
                "control_revision": attempt["control_revision"],
            },
        )
        wait(run, student)
        print(
            "Teacher and student HTTP Runs returned 42 through the real code-worker.",
            flush=True,
        )
        # Force initializer and client recreation; stable credentials must still
        # authenticate against the existing runner/DB, with no key copy step.
        compose("up", "-d", "--force-recreate", "runner-init")
        compose(
            "up",
            "-d",
            "--wait",
            "--wait-timeout",
            "360",
            "web",
            "code-worker",
            "runner-worker",
        )
        compose("restart", "web", "code-worker")
        assert digest() == first_digest, "Managed token changed across redeploy."
        for _ in range(60):
            try:
                assert teacher("/coding/languages")["ready"]
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise AssertionError("Recreated app did not reconnect.")
        print(
            "Redeployment preserved credentials, runner data and automatic client connection.",
            flush=True,
        )
        # Probe the same private service from its authorized app network; no
        # runner port is published or host filesystem made visible to the worker.
        container = compose("ps", "-q", "web", capture=True).strip()
        subprocess.run(
            [
                "docker",
                "cp",
                str(ROOT / "tools/test_code_runner.py"),
                container + ":/tmp/runner-probes.py",
            ],
            check=True,
        )
        compose(
            "exec",
            "-T",
            "web",
            "python",
            "-c",
            "from pathlib import Path; import os; path=Path('/tmp/runner-probe.conf'); path.write_text('AUTHN_TOKEN='+Path(os.environ['CODE_RUNNER_TOKEN_FILE']).read_text().strip()+'\\n'); path.chmod(0o600)",
        )
        compose(
            "exec",
            "-T",
            "web",
            "python",
            "/tmp/runner-probes.py",
            "--origin",
            "http://runner-api:2358",
            "--config",
            "/tmp/runner-probe.conf",
        )
        print(
            "PASS: bundled Compose runner, automatic credentials, redeploy and real sandbox isolation.",
            flush=True,
        )
    finally:
        if args.keep:
            print("Owned test configuration retained at " + str(file), flush=True)
        else:
            subprocess.run(
                [*command, "down", "--volumes", "--remove-orphans"],
                cwd=ROOT,
                check=False,
            )
            file.unlink(missing_ok=True)
            directory.rmdir()


if __name__ == "__main__":
    main()
