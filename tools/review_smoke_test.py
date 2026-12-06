#!/usr/bin/env python3
"""Exercise grading/history and real report files on a seeded disposable instance."""
import argparse
from copy import deepcopy
from http.cookiejar import CookieJar
import io
import json
from pathlib import Path
import tempfile
import time
from urllib.request import Request, build_opener, HTTPCookieProcessor
from uuid import uuid4
import zipfile
from PIL import Image, ImageDraw
from pypdf import PdfReader


class Client:
    def __init__(self, origin):
        self.origin, self.jar = origin.rstrip("/"), CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.jar))
        self.call("/session")

    def call(self, path, body=None, method=None, raw=False, content_type=None):
        csrf = next((c.value for c in self.jar if c.name == "csrftoken"), "")
        payload = (
            body
            if isinstance(body, bytes)
            else json.dumps(body).encode() if body is not None else None
        )
        request = Request(
            self.origin + "/api/v1" + path,
            data=payload,
            method=method,
            headers={
                "Content-Type": content_type or "application/json",
                "X-CSRFToken": csrf,
                "Referer": self.origin + "/",
            },
        )
        with self.opener.open(request, timeout=40) as response:
            data = response.read()
            return data if raw else json.loads(data)


def run(origin, output):
    teacher = Client(origin)
    teacher.call(
        "/auth/login", {"email": "teacher@example.com", "password": "ExampleTeacher!28"}
    )
    source = next(
        t for t in teacher.call("/tests") if t["title"] == "Science foundations"
    )
    questions = deepcopy(source["questions"])
    test = teacher.call(
        "/tests", {"title": "Disposable report workflow check", "questions": questions}
    )
    image = Image.new("RGB", (260, 140), "#faf6ef")
    ImageDraw.Draw(image).rectangle((30, 30, 230, 110), outline="#27834a", width=4)
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    boundary = uuid4().hex
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="diagram.png"\r\nContent-Type: image/png\r\n\r\n'.encode()
        + stream.getvalue()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    media = teacher.call(
        f'/tests/{test["id"]}/media',
        body,
        content_type="multipart/form-data; boundary=" + boundary,
    )
    questions[0]["image"] = media["url"]
    teacher.call(f'/tests/{test["id"]}', {"questions": questions}, "PATCH")
    delivery = teacher.call(
        "/deliveries",
        {
            "test_id": test["id"],
            "title": "Disposable report workflow check",
            "entry_mode": "name",
            "seb_required": False,
            "duration_minutes": 30,
        },
    )
    base = "/deliveries/" + delivery["id"]
    attempts = []
    clients = []
    for index in range(2):
        student = Client(origin)
        clients.append(student)
        a = student.call(
            base + "/enter",
            {
                "mode": "name",
                "first_name": "FictionalAlpha" if index == 0 else "FictionalBeta",
                "last_name": "Example",
            },
        )
        answers, documents = {}, {}
        for q in questions:
            if q["type"] in ("mcq", "multiple_select", "true_false"):
                answer = q["correct"]
            elif q["type"] == "blank":
                answer = q["accepted"][0]
            elif q["type"] == "numerical":
                answer = q["answer"]
            elif q["type"] == "essay":
                paragraphs = [
                    (
                        "植物吸收阳光。日本語の例。 A change in rainfall affects plants, herbivores, and predators. "
                        * 8
                    ).strip()
                    for _ in range(12 if index == 0 else 2)
                ]
                answer = "\n".join(paragraphs)
                documents[q["id"]] = {
                    "type": "doc",
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [
                                {
                                    "type": "text",
                                    "text": text,
                                    "marks": [{"type": "strong"}] if n == 0 else [],
                                }
                            ],
                        }
                        for n, text in enumerate(paragraphs)
                    ],
                }
            else:
                answer = "A cactus stores water and reduces water loss."
            answers[q["id"]] = answer
        annotations = {
            questions[0]["id"]: {
                "note": "Student observation",
                "highlights": [
                    {
                        "id": str(uuid4()),
                        "target": "prompt",
                        "start": 0,
                        "end": 5,
                        "color": "pink",
                        "note": "Student highlight note",
                    }
                ],
            }
        }
        a = student.call(
            "/attempts/" + a["id"] + "/save",
            {
                "revision": a["revision"],
                "answers": answers,
                "essay_documents": documents,
                "annotations": annotations,
            },
        )
        a = student.call(
            "/attempts/" + a["id"] + "/submit",
            {
                "revision": a["revision"],
                "answers": answers,
                "essay_documents": documents,
                "annotations": annotations,
            },
        )
        review = teacher.call("/attempts/" + a["id"] + "/review")
        essay = next(q for q in questions if q["type"] == "essay")
        marks = {
            essay["id"]: {
                "anchor": review["response_anchors"][essay["id"]],
                "strokes": [
                    {
                        "id": str(uuid4()),
                        "tool": "arrow",
                        "color": "red",
                        "width": 0.003,
                        "points": [[0.1, 0.02], [0.3, 0.04]],
                    }
                ],
                "highlights": [
                    {
                        "id": str(uuid4()),
                        "start": 0,
                        "end": 4,
                        "color": "blue",
                        "note": "Explain this connection.",
                    }
                ],
            }
        }
        manual = {
            q["id"]: {"score": q["points"], "feedback": "Useful causal explanation."}
            for q in questions
            if q["type"] in ("short", "essay")
        }
        review = teacher.call(
            "/attempts/" + a["id"] + "/grading",
            {
                "submission_version": review["submission_version"],
                "grading_revision": review["grading_revision"],
                "grades": manual,
                "teacher_markings": marks,
                "private_notes": {
                    essay["id"]: "PRIVATEGRADE must not appear in reports"
                },
                "teacher_review_flags": [essay["id"]],
            },
            "PATCH",
        )
        attempts.append(review)
    session = teacher.call(base + "/grading-sessions", {"anonymous": True})["id"]
    context = teacher.call("/grading-sessions/" + session)
    assert all(row["label"].startswith("Candidate ") for row in context["attempts"])
    # Reopen one submission, verify its archive, and export that immutable version.
    first = teacher.call("/attempts/" + attempts[0]["id"] + "/information")
    command = teacher.call(
        base + "/commands",
        {
            "request_id": str(uuid4()),
            "attempt_ids": [first["id"]],
            "expected": {first["id"]: first["control_revision"]},
            "action": "reopen",
            "params": {"minutes": 10},
        },
    )
    assert command["outcomes"][0]["applied"]
    current = clients[0].call("/attempts/" + first["id"] + "/read", {})
    assert (
        current["status"] == "saved"
        and not current["released"]
        and not current["resume_released"]
    )
    archive = teacher.call("/attempts/" + first["id"] + "/review?version=1")
    assert archive["historical"] and archive["teacher_markings"] and archive["grades"]
    requests = [
        (
            "unicode-archive",
            {"format": "individual", "attempt_ids": [first["id"]], "version": 1},
        ),
        ("anonymous-combined", {"format": "combined", "session": session}),
        ("individual-reports", {"format": "zip"}),
        ("scores", {"format": "csv", "session": session}),
        (
            "recovery-cards",
            {"kind": "recovery", "format": "combined", "include_qr": True},
        ),
    ]
    jobs = [
        (label, teacher.call(base + "/exports", {"timezone": "Asia/Macau", **body}))
        for label, body in requests
    ]
    evidence = []
    for label, job in jobs:
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            job = teacher.call("/exports/" + job["id"])
            if job["status"] in ("ready", "failed", "cancelled"):
                break
            time.sleep(1)
        assert job["status"] == "ready", job
        payload = teacher.call("/exports/" + job["id"] + "/download", raw=True)
        extension = (
            "zip"
            if label == "individual-reports"
            else "csv" if label == "scores" else "pdf"
        )
        path = output / (label + "." + extension)
        path.write_bytes(payload)
        record = {
            "label": label,
            "bytes": len(payload),
            "path": str(path),
            "passed": True,
        }
        if extension == "pdf":
            pdf = PdfReader(io.BytesIO(payload))
            text = "\n".join(page.extract_text() for page in pdf.pages)
            assert "PRIVATEGRADE" not in text
            if label == "unicode-archive":
                assert (
                    "植物吸收阳光" in text
                    and "日本語の例" in text
                    and "Useful causal explanation" in text
                )
                assert any(
                    "/Image" == obj.get_object().get("/Subtype")
                    for page in pdf.pages
                    for obj in page.get("/Resources", {}).get("/XObject", {}).values()
                ), "Missing embedded diagram"
            if label == "anonymous-combined":
                assert (
                    "Candidate" in text
                    and "FictionalAlpha" not in text
                    and "FictionalBeta" not in text
                )
            record["pages"] = len(pdf.pages)
        elif extension == "zip":
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                assert len(archive.namelist()) == 2
                record["individual_pdfs"] = len(archive.namelist())
        else:
            assert "Candidate" in payload.decode(
                "utf-8-sig"
            ) and "FictionalAlpha" not in payload.decode("utf-8-sig")
        evidence.append(record)
    return {
        "passed": True,
        "delivery_id": delivery["id"],
        "attempt_ids": [a["id"] for a in attempts],
        "question_types": len(questions),
        "reopen_history": True,
        "exports": evidence,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?", default="http://localhost:8084")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        print(json.dumps(run(args.origin, args.output), indent=2))
    else:
        with tempfile.TemporaryDirectory(prefix="exatest-review-check-") as directory:
            print(json.dumps(run(args.origin, Path(directory)), indent=2))
