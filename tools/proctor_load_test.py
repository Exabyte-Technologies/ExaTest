#!/usr/bin/env python3
"""Exercise live proctor controls against a seeded, disposable ExaTest instance."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
import json
import math
from threading import Event, Lock
import time
from urllib.request import Request, build_opener, HTTPCookieProcessor
from uuid import uuid4


def client(origin):
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))

    def request(path, body=None):
        token = next((cookie.value for cookie in jar if cookie.name == "csrftoken"), "")
        req = Request(
            origin + "/api/v1" + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Content-Type": "application/json",
                "X-CSRFToken": token,
                "Referer": origin + "/",
            },
        )
        with opener.open(req, timeout=20) as response:
            return json.load(response)

    request("/session")
    return request


def percentile(values, p):
    return sorted(values)[math.ceil(len(values) * p) - 1] if values else None


def run(origin, students):
    teacher = client(origin)
    teacher("/auth/login", {"email": "teacher@example.com", "password": "ExampleTeacher!28"})
    exam = next(test for test in teacher("/tests") if test["title"] == "Science foundations")
    delivery = teacher("/deliveries", {
        "test_id": exam["id"], "title": "Disposable proctor load check", "entry_mode": "name",
        "seb_required": False, "start_mode": "unified", "duration_minutes": 15,
    })
    delivery_path = "/deliveries/" + delivery["id"]
    lock = Lock()
    cancelled = Event()
    events = {name: [] for name in ("waiting", "start", "pause_class", "resume_class", "submitted")}
    timestamps = {}
    saves = []
    quiet_refreshes = []

    def record(name):
        with lock:
            events[name].append(time.monotonic())

    def student(index):
        # Avoid modelling every heartbeat as an identical synchronized burst.
        time.sleep((index % 40) * 0.04)
        request = client(origin)
        enrolled = request(delivery_path + "/enter", {
            "mode": "name", "first_name": "Load", "last_name": str(index),
        })
        assert enrolled["status"] == "waiting" and not enrolled["questions"]
        # A quiet lobby phase measures actual HTTP refreshes, not a theoretical rate.
        quiet_end = time.monotonic() + 32
        quiet_next = time.monotonic() + 10
        count = 0
        while quiet_next < quiet_end:
            time.sleep(max(0, quiet_next - time.monotonic()))
            check = request("/attempts/" + enrolled["id"] + "/live", {})
            assert check["live_state"] == "waiting"
            count += 1
            quiet_next += 10
        with lock:
            quiet_refreshes.append(count)
        record("waiting")
        path = "/attempts/" + enrolled["id"]
        stages = [("start", "running"), ("pause_class", "paused"), ("resume_class", "running")]
        revision = 0
        answers = {}
        qid = exam["questions"][0]["id"]
        for action, state in stages:
            limit = time.monotonic() + 45
            while not cancelled.is_set() and time.monotonic() < limit:
                poll_start = time.monotonic()
                live = request(path + "/live", {})
                if live["live_state"] == state:
                    record(action)
                    if state == "running":
                        loaded = request(path + "/read", {})
                        assert loaded["questions"] and loaded["revision"] == revision
                        assert loaded["answers"] == answers
                        answers[qid] = [index % 2]
                        for _ in range(3):
                            time.sleep(1.7)
                            before_save = time.monotonic()
                            result = request(path + "/save", {
                                "revision": revision, "control_revision": live["control_revision"],
                                "answers": answers,
                            })
                            assert result["answers"] == answers
                            revision = result["revision"]
                            with lock:
                                saves.append(time.monotonic() - before_save)
                            assert "chat" in result  # Saves already return status and chat deltas.
                    break
                delay = 5 if live["live_state"] == "paused" else 8 if live["live_state"] == "running" else 10
                time.sleep(max(0, delay - (time.monotonic() - poll_start)))
            else:
                raise RuntimeError(f"Student {index} did not observe {action}")
        result = request(path + "/submit", {
            "revision": revision, "control_revision": live["control_revision"], "answers": answers,
        })
        checked = request(path + "/read", {})
        assert result["status"] == "submitted" and checked["answers"] == answers
        record("submitted")

    def command(action):
        timestamps[action] = time.monotonic()
        teacher(delivery_path + "/proctor", {"action": action, "request_id": str(uuid4())})

    with ThreadPoolExecutor(max_workers=students) as pool:
        futures = [pool.submit(student, i) for i in range(students)]

        def wait_until(predicate):
            until = time.monotonic() + 45
            while not predicate():
                for future in futures:
                    if future.done():
                        future.result()
                if time.monotonic() >= until:
                    raise RuntimeError("Students did not reach the expected stage.")
                time.sleep(0.05)

        try:
            wait_until(lambda: len(events["waiting"]) == students)
            command("start")
            wait_until(lambda: len(saves) == students * 3)
            command("pause_class")
            wait_until(lambda: len(events["pause_class"]) == students)
            command("resume_class")
            wait_until(lambda: len(events["submitted"]) == students)
        finally:
            cancelled.set()
        for future in futures:
            future.result()

    latency = {
        name: max(observed - timestamps[name] for observed in events[name])
        for name in timestamps
    }
    result = {
        "students": students,
        "quiet_refreshes": sum(quiet_refreshes),
        "previous_quiet_refreshes": students * 15,
        "quiet_refresh_reduction": 1 - sum(quiet_refreshes) / (students * 15),
        "acknowledged_saves": len(saves),
        "verified_submissions": len(events["submitted"]),
        "autosave_p95_seconds": percentile(saves, 0.95),
        "max_control_detection_seconds": latency,
    }
    print(json.dumps(result, indent=2), flush=True)
    return max(latency.values()) <= 11 and result["autosave_p95_seconds"] < 1 and result["quiet_refresh_reduction"] >= 0.7


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--students", type=int, default=200)
    args = parser.parse_args()
    if not 1 <= args.students <= 200:
        parser.error("Choose between 1 and 200 students.")
    raise SystemExit(0 if run(args.origin.rstrip("/"), args.students) else 1)
