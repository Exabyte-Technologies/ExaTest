#!/usr/bin/env python3
"""Validate a seeded localhost/staging installation using explicit demo credentials."""

import http.cookiejar, json, re, sys, urllib.request

origin = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8080"


def client():
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def request(path, data=None, method=None):
        csrf = next((c.value for c in jar if c.name == "csrftoken"), "")
        req = urllib.request.Request(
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


with urllib.request.urlopen(origin, timeout=15) as response:
    html = response.read().decode()
    assert response.status == 200
scripts = re.findall(r'src="(/assets/[^"]+\.js)"', html)
assert scripts, "No compiled frontend script"
with urllib.request.urlopen(origin + scripts[0]) as response:
    assert "javascript" in response.headers.get("Content-Type", "")
teacher = client()
teacher(
    "/auth/login", {"email": "teacher@example.com", "password": "ExampleTeacher!28"}
)
tests = teacher("/tests")
test = next(t for t in tests if t["title"] == "Science foundations")
delivery = teacher(
    "/deliveries",
    {
        "test_id": test["id"],
        "title": "HTTP smoke practice (example)",
        "entry_mode": "name",
        "seb_required": False,
        "duration_minutes": 30,
    },
)
student = client()
attempt = student(
    "/deliveries/" + delivery["id"] + "/enter",
    {"mode": "name", "first_name": "HTTP", "last_name": "Smoke"},
)
recovery_code = ""
assert all("correct" not in q and "rubric" not in q for q in attempt["questions"])
answers = {}
for q in test["questions"]:
    answers[q["id"]] = (
        q.get("correct", [])
        if q["type"] in ("mcq", "multiple_select", "true_false")
        else (
            q["accepted"][0]
            if q["type"] == "blank"
            else (
                q["answer"]
                if q["type"] == "numerical"
                else "Example explanation for smoke validation."
            )
        )
    )
attempt = student(
    "/attempts/" + attempt["id"] + "/save",
    {"revision": attempt["revision"], "answers": answers},
)
assert attempt["answers"] == answers
attempt = student(
    "/attempts/" + attempt["id"] + "/submit",
    {"revision": attempt["revision"], "answers": answers},
)
recovery_code = attempt["recovery_code"]
assert attempt["status"] == "submitted" and "grades" not in attempt
manual = {
    q["id"]: {"score": q["points"], "feedback": "Example feedback"}
    for q in test["questions"]
    if q["type"] in ("short", "essay")
}
teacher("/attempts/" + attempt["id"] + "/manage", {"grades": manual}, "PATCH")
teacher("/deliveries/" + delivery["id"], {"released": True, "closed": True}, "PATCH")
result = student("/attempts/" + attempt["id"] + "/read", {})
assert (
    result["released"] and result["grading_complete"] and result["answers"] == answers
)
assert all("correct" not in q and "rubric" not in q for q in result["questions"])
recovered = client()(
    "/deliveries/" + delivery["id"] + "/recover", {"recovery_code": recovery_code}
)
assert recovered["status"] == "submitted" and recovered["id"] == attempt["id"]
# Reopen the disposable delivery so the separate capacity script may exercise it.
teacher("/deliveries/" + delivery["id"], {"closed": False}, "PATCH")
print(
    json.dumps(
        {
            "passed": True,
            "delivery_id": delivery["id"],
            "attempt_id": attempt["id"],
            "question_types": len(test["questions"]),
            "frontend_asset": scripts[0],
            "grade": result["score"],
            "total": result["total"],
        },
        indent=2,
    )
)
