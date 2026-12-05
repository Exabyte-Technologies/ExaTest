#!/usr/bin/env python3
"""Rehearse a localhost demo backup/restore, restart and trusted-TLS load test.

Opt-in only: briefly quiesces the local preview, writes private backup artifacts,
restores to a uniquely named isolated Compose project, then removes only that
project and its volumes. Never run this against a class or production data.
"""
import argparse
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import ssl
import struct
import subprocess
import time
import urllib.error
import urllib.request
import zlib

ROOT = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--run-local-demo-drill", action="store_true")
args = parser.parse_args()
if not args.run_local_demo_drill:
    parser.error("Explicit --run-local-demo-drill is required; this briefly stops the local preview.")
project = "exatest-drill-" + secrets.token_hex(4)
folder = ROOT / "artifacts" / project
folder.mkdir(parents=True, mode=0o700)
os.chmod(folder, 0o700)
source = ["docker", "compose", "-f", "compose.yaml", "-f", "compose.local.yaml"]


def run(command, *, output=None, input=None, check=True):
    return subprocess.run(command, cwd=ROOT, stdin=input, stdout=output or subprocess.PIPE,
                          stderr=subprocess.PIPE, check=check)


class Client:
    def __init__(self, origin, cafile=None):
        self.origin = origin
        self.jar = http.cookiejar.CookieJar()
        handlers = [urllib.request.HTTPCookieProcessor(self.jar)]
        if cafile:
            handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(cafile))))
        self.opener = urllib.request.build_opener(*handlers)
        self.request("/session")

    def request(self, path, body=None, method=None, *, expected=200, content_type="application/json", binary=False):
        token = next((c.value for c in self.jar if c.name == "csrftoken"), "")
        data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.origin + (path if path.startswith("/api/") else "/api/v1" + path),
            data=data, method=method, headers={"Content-Type": content_type, "X-CSRFToken": token, "Referer": self.origin + "/"})
        try:
            response = self.opener.open(req, timeout=40)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            payload = response.read()
            assert response.status == expected, (path, response.status, payload[:300])
            return payload if binary else json.loads(payload)

    def login(self):
        self.request("/auth/login", {"email": "teacher@example.com", "password": "ExampleTeacher!28"})


SNAPSHOT = '''
import hashlib,json,pathlib
from django.apps import apps
from django.core import serializers
from django.conf import settings
result={}
for model in apps.get_models():
    rows=json.loads(serializers.serialize("json",model.objects.order_by(model._meta.pk.name)))
    result[model._meta.label]={"count":len(rows),"sha256":hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":")).encode()).hexdigest()}
result["media_files"]={str(p.relative_to(settings.MEDIA_ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(settings.MEDIA_ROOT).rglob("*")) if p.is_file()}
print(json.dumps(result,sort_keys=True))
'''


def snapshot(compose):
    result = run(compose + ["run", "--rm", "--no-deps", "-T", "web", "python", "manage.py", "shell", "--verbosity", "0", "-c", SNAPSHOT])
    return json.loads(result.stdout.decode().splitlines()[-1])


def ping(origin):
    for _ in range(60):
        try:
            with urllib.request.urlopen(origin + "/api/v1/health", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(1)
    raise RuntimeError("Preview did not return healthy after restart")


# A tiny generated PNG is solely a protected-media test fixture.
def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)


teacher = Client("http://localhost:8080")
teacher.login()
example = next(t for t in teacher.request("/tests") if t["title"] == "Science foundations")
test = teacher.request("/tests/" + str(example["id"]), {}, expected=201)
image = b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
image += png_chunk(b"IDAT", zlib.compress((b"\0" + b"\xff\0\0" * 2) * 2)) + png_chunk(b"IEND", b"")
boundary = "ExaTestFixture" + secrets.token_hex(8)
body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="fixture.png"\r\nContent-Type: image/png\r\n\r\n'.encode() + image + f"\r\n--{boundary}--\r\n".encode())
media = teacher.request(f'/tests/{test["id"]}/media', body, expected=201, content_type="multipart/form-data; boundary=" + boundary)
questions = test["questions"]
questions[0]["image"] = media["url"]
teacher.request(f'/tests/{test["id"]}', {"questions": questions, "title": "Recovery drill (example)"}, "PATCH")
media_hash = hashlib.sha256(teacher.request(media["url"], binary=True)).hexdigest()
delivery = teacher.request("/deliveries", {"test_id": test["id"], "entry_mode": "name", "seb_required": False,
    "title": "Recovery drill (example)", "duration_minutes": 45}, expected=201)
student = Client("http://localhost:8080")
attempt = student.request(f'/deliveries/{delivery["id"]}/enter', {"mode": "name", "first_name": "Recovery", "last_name": "Drill"}, expected=201)
code = teacher.request(f'/attempts/{attempt["id"]}/recovery/code', {})["recovery_code"]
answers = {questions[0]["id"]: [0]}
attempt = student.request(f'/attempts/{attempt["id"]}/save', {"revision": attempt["revision"], "answers": answers})
assert hashlib.sha256(student.request(media["url"], binary=True)).hexdigest() == media_hash

caddy = "{\n    skip_install_trust\n}\n" + (ROOT / "deploy/Caddyfile").read_text().replace("{$DOMAIN} {", "https://localhost:8443 {\n    tls internal")
(folder / "Caddyfile").write_text(caddy)
override = folder / "compose.drill.yaml"
override.write_text(f'''services:
  migrate:
    image: exatest-migrate
    environment: &drill_env
      DEBUG: "0"
      PUBLIC_ORIGIN: https://localhost:8443
      ALLOWED_HOSTS: localhost
  web:
    image: exatest-web
    environment: *drill_env
  worker:
    image: exatest-worker
    environment: *drill_env
  proxy:
    image: exatest-proxy
    ports: !override
      - "127.0.0.1:8443:8443"
    volumes:
      - "{folder / 'Caddyfile'}:/etc/caddy/Caddyfile:ro"
''')
clone = ["docker", "compose", "-p", project, "-f", "compose.yaml", "-f", str(override)]
report = {"project": project, "source_origin": "http://localhost:8080", "restored_origin": "https://localhost:8443"}
try:
    try:
        run(source + ["stop", "proxy", "web", "worker"])
        before = snapshot(source)
        (folder / "snapshot.json").write_text(json.dumps(before, indent=2) + "\n")
        with (folder / "database.dump").open("wb") as target:
            run(source + ["exec", "-T", "db", "sh", "-c", 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc'], output=target)
        with (folder / "media.tar.gz").open("wb") as target:
            run(source + ["run", "--rm", "--no-deps", "-T", "--entrypoint", "tar", "web", "-czf", "-", "-C", "/app/media", "."], output=target)
    finally:
        run(source + ["start", "web", "worker", "proxy"])
    ping("http://localhost:8080")
    after_restart = student.request(f'/attempts/{attempt["id"]}/read', {})
    assert after_restart["answers"] == answers and after_restart["status"] == "running"
    assert hashlib.sha256(student.request(media["url"], binary=True)).hexdigest() == media_hash
    report["service_restart"] = {"session_preserved": True, "answers_preserved": True, "protected_media_preserved": True}
    print("Source preview restarted; acknowledged answers and media preserved.", flush=True)

    run(clone + ["up", "-d", "--wait", "db"])
    with (folder / "database.dump").open("rb") as dump:
        run(clone + ["exec", "-T", "db", "sh", "-c", 'pg_restore --exit-on-error --clean --if-exists -U "$POSTGRES_USER" -d "$POSTGRES_DB"'], input=dump)
    with (folder / "media.tar.gz").open("rb") as archive:
        run(clone + ["run", "--rm", "--no-deps", "-T", "--entrypoint", "tar", "web", "-xzf", "-", "-C", "/app/media"], input=archive)
    restored = snapshot(clone)
    assert before == restored, "Restored database rows or media differ from the quiesced snapshot"
    report["restore"] = {"all_model_counts_and_hashes_match": True, "all_media_hashes_match": True,
                         "models_checked": len(before) - 1, "media_files_checked": len(before["media_files"])}
    run(clone + ["up", "-d", "--wait"])
    cafile = folder / "local-ca.crt"
    run(clone + ["cp", "proxy:/data/caddy/pki/authorities/local/root.crt", str(cafile)])
    restored_student = Client("https://localhost:8443", cafile)
    restored_student.request(media["url"], expected=403)
    recovered = restored_student.request(f'/deliveries/{delivery["id"]}/recover', {"recovery_code": code})
    assert recovered["answers"] == answers and recovered["status"] == "running"
    assert hashlib.sha256(restored_student.request(media["url"], binary=True)).hexdigest() == media_hash
    receipt = restored_student.request(f'/attempts/{attempt["id"]}/submit', {"revision": recovered["revision"], "answers": answers})
    assert receipt["status"] == "submitted" and receipt["answers"] == answers
    restored_teacher = Client("https://localhost:8443", cafile)
    restored_teacher.login()
    assert all(c.secure for c in restored_teacher.jar if c.name in ("sessionid", "csrftoken"))
    report["restored_http"] = {"tls_certificate_verified": True, "secure_cookies": True,
                              "recovery_submission_and_media": True, "anonymous_media_denied": True}
    practice = restored_teacher.request("/deliveries", {"test_id": test["id"], "entry_mode": "name", "seb_required": False,
        "title": "TLS load drill (example)", "duration_minutes": 30}, expected=201)
    proxy_id = run(clone + ["ps", "-q", "proxy"]).stdout.decode().strip()
    command = ["docker", "run", "--rm", "--network", "container:" + proxy_id,
        "-v", str(ROOT / "tools") + ":/validation:ro", "-v", str(cafile) + ":/certs/ca.crt:ro",
        "-e", "SSL_CERT_FILE=/certs/ca.crt", "exatest-web", "python", "/validation/load_test.py",
        "https://localhost:8443", practice["id"], "--students", "200", "--rounds", "6", "--interval", "10"]
    load = run(command, check=False)
    if load.stdout.strip():
        report["tls_load"] = json.loads(load.stdout)
    else:
        raise RuntimeError(load.stderr.decode()[-2000:])
    assert load.returncode == 0, report["tls_load"]
    # The original attempt remains on the source; verify it is independently recoverable.
    resumed = Client("http://localhost:8080").request(f'/deliveries/{delivery["id"]}/recover', {"recovery_code": code})
    assert resumed["answers"] == answers
    teacher.request(f'/deliveries/{delivery["id"]}', {"closed": True}, "PATCH")
    report["passed"] = True
finally:
    (folder / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    # Only this invocation's newly created project/volumes are removed.
    assert project.startswith("exatest-drill-") and project != "exatest"
    run(clone + ["down", "--volumes", "--remove-orphans"], check=False)
print(json.dumps(report, indent=2))
print("Private evidence: " + str(folder))
