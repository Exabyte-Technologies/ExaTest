#!/usr/bin/env python3
"""Check rich working data, 200-student checkpoints, numeric reentry and bulk submission.

Run only against a seeded disposable installation. Creates fictional attempts.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event, Lock
import time
from uuid import uuid4
from proctor_load_test import client, percentile


def run(origin, count):
    teacher = client(origin)
    teacher("/auth/login", {"email": "teacher@example.com", "password": "ExampleTeacher!28"})
    exam = next(item for item in teacher("/tests") if item["title"] == "Science foundations")
    delivery = teacher("/deliveries", {"test_id": exam["id"], "title": "Disposable expanded lifecycle workload", "entry_mode": "name", "seb_required": False, "duration_minutes": 45})
    path = "/deliveries/" + delivery["id"]
    choice = next(q for q in exam["questions"] if q["type"] == "mcq")["id"]
    essay = next(q for q in exam["questions"] if q["type"] == "essay")["id"]
    lock, stop = Lock(), Event()
    stages = {key: 0 for key in ("before_saves", "checkpoints", "recoveries", "after_saves", "verified")}
    saves, checkpoint_times, command_times = [], [], {}

    def record(key):
        with lock:
            stages[key] += 1

    def student(index):
        time.sleep((index % 30) * .025)
        request = client(origin)
        attempt = request(path + "/enter", {"mode": "name", "first_name": "Lifecycle", "last_name": str(index)})
        attempt_path = "/attempts/" + attempt["id"]
        revision, control = attempt["revision"], attempt["control_revision"]
        answers, documents, annotations = {}, {}, {}

        def save_round(number):
            nonlocal revision, answers, documents, annotations
            text = f"Student {index} rich response, round {number}."
            answers = {choice: [1], essay: text}
            documents = {essay: {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": text, "marks": [{"type": "strong"}]}]}]}}
            annotations = {choice: {"note": f"Working note {index}, round {number}", "eliminated": [0], "highlights": [{"id": f"range-{index}", "target": "prompt", "start": 0, "end": 5, "color": "yellow"}]}}
            started = time.monotonic()
            response = request(attempt_path + "/save", {"revision": revision, "control_revision": control, "answers": answers, "flags": [choice], "essay_documents": documents, "annotations": annotations})
            assert response["answers"] == answers and response["essay_documents"] == documents and response["annotations"] == annotations
            revision = response["revision"]
            with lock:
                saves.append(time.monotonic() - started)

        for number in range(3):
            time.sleep(1.7)
            save_round(number)
            record("before_saves")

        deadline = time.monotonic() + 70
        while not stop.is_set() and time.monotonic() < deadline:
            live = request(attempt_path + "/live", {})
            if live["status"] == "saving":
                started = time.monotonic()
                saved = request(attempt_path + "/checkpoint", {"revision": revision, "control_revision": live["control_revision"], "answers": answers, "flags": [choice], "essay_documents": documents, "annotations": annotations})
                assert saved["status"] == "saved" and saved["checkpoint_confirmed"]
                assert saved["essay_documents"] == documents and saved["annotations"] == annotations
                short_code = saved["resume_code"]
                with lock:
                    checkpoint_times.append(time.monotonic() - started)
                record("checkpoints")
                break
            assert live["status"] != "saved", "Final checkpoint timed out before the device uploaded."
            time.sleep(8)
        else:
            raise RuntimeError("Checkpoint request did not arrive.")

        deadline = time.monotonic() + 70
        while not stop.is_set() and time.monotonic() < deadline:
            live = request(attempt_path + "/live", {})
            if live["resume_released"]:
                replacement = client(origin)
                recovered = replacement(path + "/resume-code", {"code": short_code})
                assert recovered["id"] == attempt["id"] and recovered["status"] == "saved"
                attempt = replacement(attempt_path + "/resume", {})
                request = replacement
                revision, control = attempt["revision"], attempt["control_revision"]
                assert attempt["answers"] == answers and attempt["essay_documents"] == documents and attempt["annotations"] == annotations
                record("recoveries")
                break
            time.sleep(10)
        else:
            raise RuntimeError("Teacher release was not observed.")

        for number in range(3, 6):
            time.sleep(1.7)
            save_round(number)
            record("after_saves")
        deadline = time.monotonic() + 70
        while not stop.is_set() and time.monotonic() < deadline:
            live = request(attempt_path + "/live", {})
            if live["status"] == "submitted":
                result = request(attempt_path + "/read", {})
                assert result["answers"] == answers and result["essay_documents"] == documents and result["annotations"] == annotations and result["flags"] == [choice]
                record("verified")
                return
            time.sleep(8)
        raise RuntimeError("Bulk submission was not observed.")

    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(student, index) for index in range(count)]

        def wait_for(key, target):
            deadline = time.monotonic() + 90
            while stages[key] < target:
                for future in futures:
                    if future.done():
                        future.result()
                if time.monotonic() > deadline:
                    raise RuntimeError(f"Timeout waiting for {key}: {stages[key]}/{target}")
                time.sleep(.05)

        def command(action):
            roster = teacher(path + "/proctor")["attempts"]
            started = time.monotonic()
            response = teacher(path + "/commands", {"request_id": str(uuid4()), "action": action, "attempt_ids": [a["id"] for a in roster], "expected": {a["id"]: a["control_revision"] for a in roster}})
            assert len(response["outcomes"]) == count and all(item["applied"] for item in response["outcomes"])
            command_times[action] = time.monotonic() - started

        try:
            wait_for("before_saves", count * 3)
            command("save_later")
            wait_for("checkpoints", count)
            command("release_saved")
            wait_for("recoveries", count)
            wait_for("after_saves", count * 3)
            command("force_submit")
            wait_for("verified", count)
            for future in futures:
                future.result()
        finally:
            stop.set()
    result = {"students": count, "acknowledged_saves": len(saves), "confirmed_checkpoints": stages["checkpoints"], "numeric_recoveries": stages["recoveries"], "verified_submissions": stages["verified"], "autosave_p95_seconds": percentile(saves, .95), "checkpoint_p95_seconds": percentile(checkpoint_times, .95), "bulk_command_seconds": command_times, "lost_acknowledged_work": 0}
    print(json.dumps(result, indent=2), flush=True)
    return result["autosave_p95_seconds"] < 1 and result["verified_submissions"] == count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--students", type=int, default=200)
    args = parser.parse_args()
    if not 1 <= args.students <= 200:
        parser.error("Choose between 1 and 200 students.")
    raise SystemExit(0 if run(args.origin.rstrip("/"), args.students) else 1)
