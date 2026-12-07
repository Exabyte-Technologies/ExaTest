#!/usr/bin/env python3
"""Multi-teacher acceptance on a disposable, seeded DEBUG instance.

Seed qa-proctor/qa-assistant/qa-grader@example.test as verified fictional teachers
with the standard ExampleTeacher!28 seed password before running. No email is sent.
"""
import argparse
import json
import time
from urllib.error import HTTPError
from uuid import uuid4
from review_smoke_test import Client


def denied(fn, status=403):
    try:
        fn()
    except HTTPError as error:
        assert error.code == status, error.code
    else:
        raise AssertionError("Unauthorized action succeeded")


def login(origin, email):
    client = Client(origin)
    client.call("/auth/login", {"email": email, "password": "ExampleTeacher!28"})
    return client


def run(origin):
    owner = login(origin, "teacher@example.com")
    proctor = login(origin, "qa-proctor@example.test")
    assistant = login(origin, "qa-assistant@example.test")
    grader = login(origin, "qa-grader@example.test")
    question = {
        "id": str(uuid4()),
        "type": "essay",
        "prompt": "Explain a useful test strategy.",
        "points": 5,
    }
    test = owner.call(
        "/tests",
        {"title": "Disposable inbox and access check", "questions": [question]},
    )
    delivery = owner.call(
        "/deliveries",
        {
            "test_id": test["id"],
            "title": "Disposable shared delivery",
            "seb_required": False,
            "entry_mode": "name",
            "duration_minutes": 30,
        },
    )
    base = "/deliveries/" + delivery["id"]

    def invite(client, target, permissions, resource=base):
        return client.call(
            resource + "/shares", {"email": target, "permissions": permissions}
        )["invitation"]

    def accept(client, value):
        return client.call(
            "/invitations/" + value["id"] + "/decision",
            {"action": "accept", "revision": value["revision"]},
        )

    view = invite(
        owner, "qa-proctor@example.test", ["view"], "/tests/" + str(test["id"])
    )
    denied(lambda: proctor.call("/tests/" + str(test["id"])))
    accept(proctor, view)
    denied(lambda: proctor.call("/tests/" + str(test["id"]), {}))
    assert proctor.call("/tests/" + str(test["id"]))["shared_by"]["name"]
    permissions = [
        "view_progress",
        "close_entry",
        "pause_student",
        "add_time",
        "receive_alerts",
        "manage_sharing",
    ]
    invitation = invite(owner, "qa-proctor@example.test", permissions)
    denied(lambda: proctor.call(base + "/monitor"), 404)
    assert any(
        row["invitation"] and row["invitation"]["id"] == invitation["id"]
        for row in proctor.call("/inbox")["items"]
    )
    accept(proctor, invitation)
    guest = Client(origin)
    attempt = guest.call(
        base + "/enter",
        {"mode": "name", "first_name": "Fictional", "last_name": "Battery"},
    )
    attempt = guest.call(
        "/attempts/" + attempt["id"] + "/save",
        {
            "revision": attempt["revision"],
            "control_revision": attempt["control_revision"],
            "answers": {question["id"]: "Retained work"},
            "flags": [],
        },
    )
    peer = proctor.call(base + "/monitor")["attempts"][0]
    assert peer["answers"] == {} and "grades" not in peer
    denied(lambda: proctor.call("/attempts/" + attempt["id"] + "/recovery/code", {}))
    denied(lambda: proctor.call(base + "/exports", {"kind": "reports"}))
    delegated = invite(
        proctor, "qa-assistant@example.test", ["view_progress", "pause_student"]
    )
    accept(assistant, delegated)
    assistant.call(
        base + "/proctor",
        {
            "action": "pause_student",
            "attempt_id": attempt["id"],
            "request_id": str(uuid4()),
        },
    )
    assert (
        guest.call("/attempts/" + attempt["id"] + "/live", {})["live_state"] == "paused"
    )
    assistant.call(
        base + "/proctor",
        {
            "action": "resume_student",
            "attempt_id": attempt["id"],
            "request_id": str(uuid4()),
        },
    )
    assert (
        guest.call("/attempts/" + attempt["id"] + "/read", {})["answers"][
            question["id"]
        ]
        == "Retained work"
    )
    proctor.call(
        base + "/proctor", {"action": "close_entry", "request_id": str(uuid4())}
    )
    denied(
        lambda: proctor.call(
            base + "/proctor", {"action": "open_entry", "request_id": str(uuid4())}
        )
    )
    guest.call(
        "/attempts/" + attempt["id"] + "/live",
        {"battery": {"level": 20, "charging": False}},
    )
    guest.call(
        "/attempts/" + attempt["id"] + "/live",
        {"battery": {"level": 10, "charging": False}},
    )
    assert any(
        row["title"] == "Critical student battery"
        for row in proctor.call("/inbox?filter=exam")["items"]
    )
    submitted = guest.call(
        "/attempts/" + attempt["id"] + "/submit",
        {
            "revision": attempt["revision"],
            "control_revision": attempt["control_revision"] + 2,
            "answers": attempt["answers"],
            "flags": [],
        },
    )
    assert submitted["status"] == "submitted"
    grading = invite(
        owner,
        "qa-grader@example.test",
        ["view_progress", "grade_work", "export_reports"],
    )
    accept(grader, grading)
    review = grader.call("/attempts/" + attempt["id"] + "/review")
    marked = grader.call(
        "/attempts/" + attempt["id"] + "/grading",
        {
            "submission_version": review["submission_version"],
            "grading_revision": review["grading_revision"],
            "grades": {question["id"]: {"score": 4, "feedback": "Useful explanation"}},
        },
        "PATCH",
    )
    assert marked["score"] == 4
    job = grader.call(base + "/exports", {"kind": "reports", "format": "combined"})
    end = time.monotonic() + 90
    while time.monotonic() < end:
        job = grader.call("/exports/" + job["id"])
        if job["status"] == "ready":
            break
        assert job["status"] in ("queued", "rendering"), job
        time.sleep(1)
    assert job["status"] == "ready"
    assert any(
        row["title"] == "Export ready" and row["resource"] == delivery["id"]
        for row in grader.call("/inbox")["items"]
    )
    assert grader.call("/exports/" + job["id"] + "/download", raw=True).startswith(
        b"%PDF"
    )
    owner.call(base + "/shares", {"email": "qa-grader@example.test"}, "DELETE")
    denied(lambda: grader.call("/exports/" + job["id"] + "/download", raw=True))
    proctor.call(base + "/shares", {"leave": True}, "DELETE")
    denied(lambda: proctor.call(base + "/monitor"), 404)
    denied(lambda: assistant.call(base + "/monitor"), 404)
    assert (
        owner.call(base + "/monitor")["attempts"][0]["answers"][question["id"]]
        == "Retained work"
    )
    return {
        "passed": True,
        "delivery_id": delivery["id"],
        "attempt_id": attempt["id"],
        "test_id": test["id"],
        "invitations": "acceptance and delegated access verified",
        "battery": "20/10% advisory thresholds reached authorized inbox",
        "work_integrity": True,
        "shared_grading_and_pdf": True,
        "revoke_and_self_leave": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    print(json.dumps(run(args.origin), indent=2))
