#!/usr/bin/env python3
"""Writes disposable test attempts on a browser-permitted staging delivery."""

import argparse, concurrent.futures, http.cookiejar, json, math, statistics, threading, time, urllib.error, urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("origin")
parser.add_argument("delivery")
parser.add_argument("--students", type=int, default=200)
parser.add_argument("--rounds", type=int, default=6)
parser.add_argument("--interval", type=float, default=10)
args = parser.parse_args()
if not 1 <= args.students <= 1000 or args.rounds < 1 or args.interval < 0:
    parser.error("Invalid load parameters")
barrier = threading.Barrier(args.students)
lock = threading.Lock()
durations = []
errors = []
verified = 0


def student(index):
    global verified
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    origin = args.origin.rstrip("/")

    def request(path, data=None):
        token = next((c.value for c in jar if c.name == "csrftoken"), "")
        headers = {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
            "Referer": origin + "/take/" + args.delivery,
        }
        req = urllib.request.Request(
            origin + "/api/v1" + path,
            data=json.dumps(data).encode() if data is not None else None,
            headers=headers,
        )
        with opener.open(req, timeout=45) as response:
            return json.load(response)

    try:
        request("/session")
        barrier.wait(timeout=90)
        attempt = request(
            "/deliveries/" + args.delivery + "/enter",
            {"mode": "name", "first_name": "Load", "last_name": str(index)},
        )
        questions = attempt["questions"]
        answers = {}
        for round in range(args.rounds):
            q = questions[round % len(questions)]
            answer = (
                [0]
                if q["type"] in ("mcq", "multiple_select", "true_false")
                else (
                    "20" if q["type"] == "numerical" else f"Load answer {index}-{round}"
                )
            )
            answers[q["id"]] = answer
            started = time.perf_counter()
            attempt = request(
                "/attempts/" + attempt["id"] + "/save",
                {"revision": attempt["revision"], "answers": answers, "flags": []},
            )
            elapsed = time.perf_counter() - started
            if attempt["status"] != "running" or attempt["answers"] != answers:
                raise RuntimeError("Acknowledged answer integrity failure")
            with lock:
                durations.append(elapsed)
            if round < args.rounds - 1:
                time.sleep(args.interval)
        result = request(
            "/attempts/" + attempt["id"] + "/submit",
            {"revision": attempt["revision"], "answers": answers, "flags": []},
        )
        checked = request("/attempts/" + attempt["id"] + "/read", {})
        if result["status"] != "submitted" or checked["answers"] != answers:
            raise RuntimeError("Submitted answer integrity failure")
        with lock:
            verified += 1
    except Exception as error:
        barrier.abort()
        with lock:
            errors.append({"student": index, "error": str(error)})


with concurrent.futures.ThreadPoolExecutor(max_workers=args.students) as pool:
    list(pool.map(student, range(args.students)))
ordered = sorted(durations)
p95 = ordered[max(0, math.ceil(len(ordered) * 0.95) - 1)] if ordered else None
result = {
    "students": args.students,
    "verified_submissions": verified,
    "acknowledged_saves": len(durations),
    "save_p95_seconds": p95,
    "save_mean_seconds": statistics.mean(durations) if durations else None,
    "errors": errors,
    "passed": not errors and verified == args.students and p95 is not None and p95 < 1,
}
print(json.dumps(result, indent=2))
raise SystemExit(0 if result["passed"] else 1)
