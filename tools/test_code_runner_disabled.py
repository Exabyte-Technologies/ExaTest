#!/usr/bin/env python3
"""Start all seven core services with execution disabled and no runner credentials.
Uses owned disposable resources and prebuilt verification images. --browser also
checks source editing/submission through the built student UI using WebKit.
"""
import argparse
import http.cookiejar
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener
import uuid
from test_docs_proxy import compose_config

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-image", default="exatest-runner-off-app-check")
    parser.add_argument("--proxy-image", default="exatest-runner-off-proxy-check")
    parser.add_argument("--media-image", default="exatest-runner-off-media-check")
    parser.add_argument("--export-image", default="exatest-runner-off-export-check")
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    project = "exatest-runner-off-check-" + uuid.uuid4().hex[:8]
    config = compose_config(
        "compose.yaml",
        environment={
            "COMPOSE_PROFILES": "",
            "CODE_RUNNER_URL": "",
            "CODE_RUNNER_TOKEN": "",
            "POSTGRES_USER": "exatest",
            "POSTGRES_DB": "exatest",
            "RUNNER_IMAGE": "unused.invalid/runner-must-not-pull:x",
        },
    )
    config["name"] = project
    assert len(config["services"]) == 7
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    origin = "http://127.0.0.1:" + str(port)
    for name, service in config["services"].items():
        service.pop("container_name", None)
        service.pop("build", None)
        if name == "db":
            continue
        service["image"] = {
            "proxy": args.proxy_image,
            "media-worker": args.media_image,
            "export-worker": args.export_image,
        }.get(name, args.app_image)
        if name != "proxy":
            service["environment"].update(
                DEBUG="1", PUBLIC_ORIGIN=origin, ALLOWED_HOSTS="127.0.0.1,localhost"
            )
            assert service["environment"]["COMPOSE_PROFILES"] == ""
    config["services"]["proxy"]["ports"] = [
        {
            "target": 80,
            "published": str(port),
            "host_ip": "127.0.0.1",
            "protocol": "tcp",
        }
    ]
    for value in config["volumes"].values():
        value.pop("name", None)
    for value in config["networks"].values():
        value.pop("name", None)
        value.pop("external", None)
    directory = Path(tempfile.mkdtemp(prefix=project + "-"))
    file = directory / "compose.json"
    file.write_text(json.dumps(config))
    command = ["docker", "compose", "-p", project, "-f", str(file)]

    def compose(*args, capture=False):
        return subprocess.run(
            [*command, *args],
            cwd=ROOT,
            check=True,
            text=True,
            env={**os.environ, "COMPOSE_PROFILES": ""},
            stdout=subprocess.PIPE if capture else None,
        ).stdout

    def client():
        jar = http.cookiejar.CookieJar()
        opener = build_opener(HTTPCookieProcessor(jar))

        def request(path, data=None, method=None):
            token = next(
                (cookie.value for cookie in jar if cookie.name == "csrftoken"), ""
            )
            req = Request(
                origin + "/api/v1" + path,
                data=json.dumps(data).encode() if data is not None else None,
                method=method,
                headers={
                    "Content-Type": "application/json",
                    "X-CSRFToken": token,
                    "Referer": origin + "/",
                },
            )
            with opener.open(req, timeout=30) as response:
                return json.load(response)

        request("/session")
        return request

    try:
        compose("up", "-d", "--wait", "--wait-timeout", "180")
        # The token volume starts empty: disabled execution must not load it.
        compose(
            "exec",
            "-T",
            "web",
            "python",
            "-c",
            "from django.conf import settings; import django,os; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); django.setup(); from pathlib import Path; assert not settings.CODE_RUNNER_ENABLED; assert not settings.CODE_RUNNER_TOKEN; assert not Path(os.environ['CODE_RUNNER_TOKEN_FILE']).exists(); print('Core startup passed with no managed credential file.')",
        )
        compose("exec", "-T", "web", "python", "manage.py", "seed_demo", "--expanded")
        teacher = client()
        teacher(
            "/auth/login",
            {"email": "teacher@example.com", "password": "ExampleTeacher!28"},
        )
        assert not teacher("/session")["code_execution_enabled"]
        catalog = teacher("/coding/languages")
        assert (
            not catalog["ready"]
            and not catalog["execution_enabled"]
            and len(catalog["languages"]) > 20
        )
        test = next(
            t for t in teacher("/tests") if t["title"] == "Expanded question practice"
        )
        test = teacher("/tests/" + str(test["id"]))
        question = next(q for q in test["questions"] if q["type"] == "coding")
        teacher("/tests/" + str(test["id"]), {"questions": [question]}, "PATCH")
        delivery = teacher(
            "/deliveries",
            {
                "test_id": test["id"],
                "title": "Code without execution",
                "entry_mode": "name",
                "seb_required": False,
            },
        )
        student = client()
        a = student(
            "/deliveries/" + delivery["id"] + "/enter",
            {"mode": "name", "first_name": "HTTP", "last_name": "Disabled"},
        )
        q = a["questions"][0]
        source = {q["id"]: {"kind": "coding", "source": "print(42)"}}
        try:
            student(
                "/attempts/" + a["id"] + "/code-runs",
                {"question_id": q["id"], "source": "print(42)", "control_revision": 0},
            )
            raise AssertionError("Disabled execution accepted a run")
        except HTTPError as error:
            assert error.code == 400 and "disabled" in error.read().decode()
        a = student(
            "/attempts/" + a["id"] + "/save",
            {"revision": a["revision"], "control_revision": 0, "answers": source},
        )
        a = student(
            "/attempts/" + a["id"] + "/submit",
            {"revision": a["revision"], "control_revision": 0, "answers": source},
        )
        assert a["status"] == "submitted" and a["answers"] == source
        teacher(
            "/attempts/" + a["id"] + "/manage",
            {
                "grades": {
                    q["id"]: {
                        "score": q["points"],
                        "feedback": "Source graded without execution",
                    }
                }
            },
            "PATCH",
        )
        print(
            "All seven core services healthy; offline language selection, publishing, source submission and teacher marking passed.",
            flush=True,
        )
        if args.browser:
            from playwright.sync_api import sync_playwright

            output = ROOT / "artifacts/code-execution-disabled"
            output.mkdir(parents=True, exist_ok=True)
            with sync_playwright() as p:
                browser = p.webkit.launch(headless=True)
                page = browser.new_page(viewport={"width": 1360, "height": 900})
                page.set_default_timeout(20000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(origin + "/take/" + delivery["id"], wait_until="networkidle")
                if page.get_by_role(
                    "button", name="Check this device", exact=True
                ).count():
                    page.get_by_role(
                        "button", name="Check this device", exact=True
                    ).click()
                    page.get_by_text("Device checks passed.", exact=False).wait_for()
                page.get_by_label("First name", exact=True).fill("Browser")
                page.get_by_label("Last name", exact=True).fill("Disabled")
                page.get_by_role(
                    "button", name="Start or resume test", exact=True
                ).click()
                page.get_by_text("Question 1 of 1", exact=True).wait_for()
                assert (
                    page.get_by_role("button", name="Run code", exact=True).count() == 0
                )
                page.get_by_text(
                    "Code execution is disabled on this server. You can still write and submit code for teacher marking.",
                    exact=True,
                ).wait_for()
                with page.expect_response(
                    lambda response: response.url.endswith("/save")
                    and response.request.method == "POST"
                ):
                    page.frame_locator(".code-editor-shell iframe").locator(
                        ".cm-content"
                    ).fill("print(21 * 2)")
                page.screenshot(path=str(output / "student-editor.png"), full_page=True)
                page.get_by_role(
                    "button", name="Review & submit", exact=True
                ).last.click()
                page.get_by_role("button", name="Submit", exact=True).click()
                page.get_by_role("button", name="Submit test", exact=True).click()
                page.get_by_role(
                    "heading", name="Your test is submitted.", exact=True
                ).wait_for()
                assert not errors, errors
                browser.close()
            print(
                "Built WebKit UI: no Run button; source editor, autosave and submission passed.",
                flush=True,
            )
        print("PASS: execution disabled, no runner started or required.", flush=True)
    finally:
        if args.keep:
            print("Owned test configuration retained at " + str(file), flush=True)
        else:
            subprocess.run(
                [*command, "down", "--volumes", "--remove-orphans"],
                cwd=ROOT,
                check=False,
                env={**os.environ, "COMPOSE_PROFILES": ""},
            )
            file.unlink(missing_ok=True)
            directory.rmdir()


if __name__ == "__main__":
    main()
