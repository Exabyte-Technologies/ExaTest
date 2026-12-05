#!/usr/bin/env python3
"""Exercise website SEB configuration through the proxy using seeded demo data.

Proofs are synthetic, derived from downloaded settings. This validates HTTP
contracts, not native kiosk enforcement or real SEB launch/compatibility.
"""
import base64
import gzip
import hashlib
import http.cookiejar
import json
import plistlib
import sys
import urllib.error
import urllib.request

origin = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")


def client():
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def request(path, data=None, method=None, status=200, binary=False):
        req = urllib.request.Request(
            origin + (path if path.startswith("/api/") else "/api/v1" + path),
            data=json.dumps(data).encode() if data is not None else None,
            method=method,
            headers={"Content-Type": "application/json", "Referer": origin + "/",
                     "X-CSRFToken": next((c.value for c in jar if c.name == "csrftoken"), "")},
        )
        try:
            response = opener.open(req, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            body = response.read()
            assert response.status == status, (path, response.status, body)
            return body if binary else json.loads(body)

    request("/session")
    return request


def canonical(value):
    if isinstance(value, dict):
        return "{" + ",".join('"' + key + '":' + canonical(value[key]) for key in sorted(value, key=str.lower)
                               if key != "originatorVersion" and value[key] != {}) + "}"
    if isinstance(value, list):
        return "[" + ",".join(canonical(item) for item in value) + "]"
    if isinstance(value, bytes):
        value = base64.b64encode(value).decode()
    if isinstance(value, str):
        return '"' + value + '"'
    return json.dumps(value, separators=(",", ":"))


def download(request, delivery):
    outer = gzip.decompress(request(delivery["config_url"], binary=True))
    assert outer[:4] == b"plnd"
    settings = plistlib.loads(gzip.decompress(outer[4:]))
    return settings, hashlib.sha256(canonical(settings).encode()).hexdigest()


def proof(delivery, key, browser=None):
    url = origin + "/take/" + delivery["id"]
    data = {"url": url, "configKey": hashlib.sha256((url + key).encode()).hexdigest()}
    if browser:
        data["browserExamKey"] = hashlib.sha256((url + browser).encode()).hexdigest()
    return data


teacher, student = client(), client()
teacher("/auth/login", {"email": "teacher@example.com", "password": "ExampleTeacher!28"})
schema = teacher("/seb/settings-schema")
assert schema["version"] == 1
sample = next(t for t in teacher("/tests") if t["title"] == "Science foundations")
report = {}
for mode in ("config", "strict"):
    d = teacher("/deliveries", {"test_id": sample["id"], "title": "SEB API smoke " + mode,
        "entry_mode": "name", "seb_required": True, "seb_verification_mode": mode,
        "seb_options": {"settings": {"showTime": False}, "advanced": {"showReloadButton": True}}}, status=201)
    path = "/deliveries/" + d["id"]
    assert d["ready"] == (mode == "config")
    old_url, old_revision = d["config_url"], d["seb_config_revision"]
    settings, old_key = download(teacher, d)
    assert not settings["showTime"] and settings["showReloadButton"]
    assert d["seb_effective_settings"]["examKeySalt"] == "[managed by ExaTest]"
    teacher(path, {"seb_config_revision": old_revision, "seb_options": {"settings": {"showTime": True}}}, "PATCH")
    teacher(path, {"seb_config_revision": old_revision, "seb_options": {}}, "PATCH", status=409)
    student(old_url, status=403)
    d = teacher(path)
    settings, key = download(teacher, d)
    assert key != old_key and settings["showTime"] and d["seb_config_revision"] == old_revision + 1
    public = student(path)
    assert not {"seb_options", "config_key", "browser_keys", "seb_effective_settings"}.intersection(public)
    student(path + "/verify", {"seb": proof(d, old_key)}, status=403)
    if mode == "strict":
        student(path + "/verify", {"seb": proof(d, key)}, status=403)
        d = teacher(path, {"seb_config_revision": d["seb_config_revision"], "browser_keys": ["a" * 64]}, "PATCH")
        student(path + "/verify", {"seb": proof(d, key, "b" * 64)}, status=403)
    p = proof(d, key, "a" * 64 if mode == "strict" else None)
    student(path + "/verify", {"seb": p})
    student(path + "/launch", {})
    a = student(path + "/enter", {"mode": "name", "first_name": "SEB", "last_name": "Smoke", "seb": p}, status=201)
    code = teacher("/attempts/" + a["id"] + "/recovery/code", {})["recovery_code"]
    assert teacher(path)["seb_locked"]
    teacher(path, {"seb_config_revision": d["seb_config_revision"], "reset_quit_password": True}, "PATCH", status=400)
    answers = {sample["questions"][0]["id"]: [0]}
    a = student("/attempts/" + a["id"] + "/save", {"revision": a["revision"], "answers": answers, "seb": p})
    second = client()
    a = second(path + "/recover", {"recovery_code": code, "seb": p})
    assert a["answers"] == answers
    a = second("/attempts/" + a["id"] + "/submit", {"revision": a["revision"], "answers": answers, "seb": p})
    assert a["status"] == "submitted" and a["answers"] == answers
    teacher(path, {"closed": True}, "PATCH")
    report[mode] = {"delivery_id": d["id"], "attempt_id": a["id"], "passed": True}
print(json.dumps({"passed": True, "proofs": "synthetic; native app not exercised", "modes": report}, indent=2))
