from . import access
"""Versioned permission-scoped review and grading. Never binds a student session."""

import hashlib
import json
import math
import random
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.response import Response
from .models import Attempt, Delivery, GradingSession, SubmissionHistory
from .views import teacher, attempt_data, identifier, audit
from . import proctor, seb


def submission_snapshot(a):
    data = attempt_data(a, True)
    data.update(
        submission_version=a.submission_version,
        grading_revision=a.grading_revision,
        teacher_markings=a.teacher_markings,
        private_notes=a.private_notes,
        teacher_review_flags=a.teacher_review_flags,
    )
    data.pop("eligible_actions", None)
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


def anchor(data, question):
    qid = question["id"]
    return hashlib.sha256(
        json.dumps(
            {
                "question": question,
                "answer": data["answers"].get(qid),
                "document": data.get("essay_documents", {}).get(qid),
                "version": data["submission_version"],
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()


def session_for(request, delivery):
    access.require(teacher(request), delivery, "view_work")
    value = request.query_params.get("session") or request.data.get("session")
    return (
        get_object_or_404(
            GradingSession,
            pk=identifier(value),
            owner=teacher(request),
            delivery=delivery,
        )
        if value
        else None
    )


def review_data(a, session=None, version=None):
    if version and version != a.submission_version:
        data = dict(
            get_object_or_404(SubmissionHistory, attempt=a, version=version).snapshot
        )
        data["historical"] = True
    else:
        data = submission_snapshot(a)
        data["historical"] = False
    data["history_versions"] = list(
        a.history.order_by("-version").values_list("version", flat=True)
    )
    data["response_anchors"] = {q["id"]: anchor(data, q) for q in data["questions"]}
    data["anonymous"] = bool(session and session.anonymous)
    if session:
        if str(a.pk) not in session.candidates:
            raise PermissionDenied("This attempt is not part of this grading session.")
        data["candidate"] = session.candidates[str(a.pk)]
    if data["anonymous"]:
        data.update(
            first_name="Candidate",
            last_name=data["candidate"].removeprefix("Candidate "),
            username="",
            information={},
        )
        data.pop("student_id", None)
    return data


@api_view(["GET"])
def review(request, pk):
    a = get_object_or_404(
        Attempt.objects.select_related("student", "delivery__version"),
        pk=pk,
    )
    access.delivery_for(teacher(request), a.delivery_id, "view_work")
    version = request.query_params.get("version")
    try:
        version = int(version) if version else None
    except (ValueError, TypeError):
        raise ValidationError("Invalid submission version.")
    data = review_data(a, session_for(request, a.delivery), version)
    if "grade_work" not in access.permissions(request.user, a.delivery):
        data.pop("private_notes", None)
    data["permissions"] = sorted(access.permissions(request.user, a.delivery))
    return Response(data)


COLORS = {"red", "yellow", "green", "blue", "pink", "black"}


def validate_markings(value, data):
    if not isinstance(value, dict) or len(json.dumps(value).encode()) > 2_000_000:
        raise ValidationError("Teacher markings are too large.")
    questions = {q["id"]: q for q in data["questions"]}
    for qid, marking in value.items():
        if (
            qid not in questions
            or not isinstance(marking, dict)
            or set(marking) - {"anchor", "strokes", "highlights"}
        ):
            raise ValidationError("Invalid marking surface.")
        if marking.get("anchor") != anchor(data, questions[qid]):
            raise ValidationError("The response changed. Refresh before marking it.")
        strokes = marking.get("strokes", [])
        if not isinstance(strokes, list) or len(strokes) > 300:
            raise ValidationError("Use at most 300 drawing strokes per question.")
        for stroke in strokes:
            if not isinstance(stroke, dict) or set(stroke) - {
                "id",
                "tool",
                "color",
                "width",
                "points",
            }:
                raise ValidationError("Invalid drawing stroke.")
            if (
                not isinstance(stroke.get("id"), str)
                or len(stroke["id"]) > 64
                or stroke.get("tool")
                not in ("pen", "highlighter", "rectangle", "ellipse", "arrow")
                or stroke.get("color") not in COLORS
            ):
                raise ValidationError("Unsupported drawing tool or color.")
            width = stroke.get("width")
            if (
                type(width) not in (int, float)
                or not math.isfinite(width)
                or not 0.001 <= width <= 0.05
            ):
                raise ValidationError("Invalid drawing width.")
            points = stroke.get("points")
            if not isinstance(points, list) or not 2 <= len(points) <= 3000:
                raise ValidationError("Invalid drawing points.")
            if stroke["tool"] in ("rectangle", "ellipse", "arrow") and len(points) != 2:
                raise ValidationError("Shapes require two points.")
            for point in points:
                if (
                    not isinstance(point, list)
                    or len(point) != 2
                    or any(
                        type(n) not in (int, float)
                        or not math.isfinite(n)
                        or not 0 <= n <= 1
                        for n in point
                    )
                ):
                    raise ValidationError(
                        "Drawing coordinates must be inside the response."
                    )
        highlights = marking.get("highlights", [])
        if not isinstance(highlights, list) or len(highlights) > 100:
            raise ValidationError("Use at most 100 response highlights per question.")
        answer = data["answers"].get(qid, "")
        response = (
            "; ".join(questions[qid]["options"][n] for n in answer)
            if isinstance(answer, list)
            else str(answer)
        )
        for h in highlights:
            if (
                not isinstance(h, dict)
                or set(h) - {"id", "start", "end", "color", "note"}
                or not isinstance(h.get("id"), str)
                or len(h["id"]) > 64
                or h.get("color") not in COLORS
                or type(h.get("start")) is not int
                or type(h.get("end")) is not int
                or not 0 <= h["start"] < h["end"] <= len(response)
                or not isinstance(h.get("note", ""), str)
                or len(h.get("note", "")) > 10000
            ):
                raise ValidationError("Invalid response highlight.")
    return value


@api_view(["PATCH"])
def grade(request, pk):
    user = teacher(request)
    with transaction.atomic():
        source = get_object_or_404(Attempt.objects.only("delivery_id"), pk=pk)
        access.delivery_for(user, source.delivery_id, "grade_work", lock=True)
        a = get_object_or_404(
            Attempt.objects.select_for_update(of=("self",)).select_related(
                "delivery__version"
            ),
            pk=pk,
        )
        grading_context = session_for(request, a.delivery)
        if grading_context and str(a.pk) not in grading_context.candidates:
            raise PermissionDenied("This attempt is not part of this grading session.")
        if a.status != "submitted":
            raise ValidationError("Only submitted attempts can be graded.")
        if (
            type(request.data.get("grading_revision")) is not int
            or request.data["grading_revision"] != a.grading_revision
            or request.data.get("submission_version") != a.submission_version
        ):
            return Response(
                {
                    "detail": "This submission or its grades changed in another tab. Refresh and review your edits."
                },
                status=409,
            )
        data = submission_snapshot(a)
        questions = {q["id"]: q for q in data["questions"]}
        grades = request.data.get("grades", {})
        if not isinstance(grades, dict):
            raise ValidationError("Invalid grades.")
        for qid, value in grades.items():
            if qid not in questions or not isinstance(value, dict):
                raise ValidationError("Unknown question grade.")
            score, feedback = value.get("score"), value.get("feedback", "")
            if score is not None and (
                type(score) not in (int, float)
                or not math.isfinite(score)
                or not 0 <= score <= questions[qid]["points"]
            ):
                raise ValidationError("Marks must be within the question's points.")
            if not isinstance(feedback, str) or len(feedback) > 10000:
                raise ValidationError("Feedback must be at most 10,000 characters.")
            a.grades[qid] = {"score": score, "feedback": feedback}
        if "teacher_markings" in request.data:
            a.teacher_markings = validate_markings(
                request.data["teacher_markings"], data
            )
        if "private_notes" in request.data:
            notes = request.data["private_notes"]
            if not isinstance(notes, dict) or any(
                key not in questions or not isinstance(value, str) or len(value) > 10000
                for key, value in notes.items()
            ):
                raise ValidationError("Invalid private grading notes.")
            a.private_notes = notes
        if "teacher_review_flags" in request.data:
            flags = request.data["teacher_review_flags"]
            if (
                not isinstance(flags, list)
                or len(flags) > len(questions)
                or any(flag not in questions for flag in flags)
            ):
                raise ValidationError("Invalid review queue.")
            a.teacher_review_flags = list(dict.fromkeys(flags))
        a.grading_revision += 1
        a.save(
            update_fields=[
                "grades",
                "teacher_markings",
                "private_notes",
                "teacher_review_flags",
                "grading_revision",
            ]
        )
        audit(user, "grading.save", a.pk)
    result = review_data(a, session_for(request, a.delivery))
    result["permissions"] = sorted(access.permissions(user, a.delivery))
    return Response(result)


@api_view(["POST"])
def create_session(request, code):
    delivery = access.delivery_for(teacher(request), code, "view_work")
    ids = list(
        Attempt.objects.filter(delivery=delivery)
        .order_by("started_at", "pk")
        .values_list("pk", flat=True)
    )
    anonymous = request.data.get("anonymous", False)
    if type(anonymous) is not bool:
        raise ValidationError("Anonymous must be true or false.")
    if anonymous:
        random.SystemRandom().shuffle(ids)
    ids = [str(value) for value in ids]
    session = GradingSession.objects.create(
        owner=request.user,
        delivery=delivery,
        anonymous=anonymous,
        attempt_order=ids,
        candidates={value: f"Candidate {i + 1:03d}" for i, value in enumerate(ids)},
    )
    return Response({"id": session.pk}, status=201)


@api_view(["GET", "PATCH"])
@transaction.atomic
def grading_session(request, pk):
    s = get_object_or_404(
        GradingSession.objects.select_for_update(of=("self",)).select_related(
            "delivery__version"
        ),
        pk=pk,
        owner=teacher(request),
    )
    access.require(request.user, s.delivery, "view_work")
    if request.method == "PATCH":
        if request.data.get("refresh") is True:
            added = [
                str(value)
                for value in Attempt.objects.filter(delivery=s.delivery)
                .order_by("started_at", "pk")
                .values_list("pk", flat=True)
                if str(value) not in s.candidates
            ]
            if s.anonymous:
                random.SystemRandom().shuffle(added)
            for value in added:
                s.candidates[value] = f"Candidate {len(s.candidates) + 1:03d}"
            s.attempt_order += added
            s.save(update_fields=["attempt_order", "candidates"])
        else:
            value = request.data.get("anonymous")
            if type(value) is not bool:
                raise ValidationError("Anonymous must be true or false.")
            s.anonymous = value
            s.save(update_fields=["anonymous"])
    by_id = {
        str(a.pk): a
        for a in Attempt.objects.filter(delivery=s.delivery).select_related("student")
    }
    rows = []
    for key in s.attempt_order:
        if key not in by_id:
            continue
        a = by_id[key]
        rows.append(
            {
                "id": key,
                "label": (
                    s.candidates[key]
                    if s.anonymous
                    else f"{a.first_name} {a.last_name}"
                ),
                "status": a.status,
                "submission_version": a.submission_version,
                "grading_complete": bool(a.grades)
                and all(g.get("score") is not None for g in a.grades.values()),
                "ungraded": [
                    qid for qid, value in a.grades.items() if value.get("score") is None
                ],
                "review_flags": a.teacher_review_flags,
                "results_withheld": a.results_withheld,
            }
        )
    return Response(
        {
            "id": s.pk,
            "permissions": sorted(access.permissions(request.user, s.delivery)),
            "delivery_id": s.delivery_id,
            "title": s.delivery.title,
            "anonymous": s.anonymous,
            "attempts": rows,
            "questions": [
                {"id": q["id"], "prompt": q["prompt"], "points": q["points"]}
                for q in s.delivery.version.payload["questions"]
            ],
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def exit_exam(request, code):
    delivery = get_object_or_404(Delivery, pk=code)
    bound = request.session.get("exam_attempts", {})
    with transaction.atomic():
        attempts = list(
            Attempt.objects.select_for_update(of=("self",))
            .select_related("delivery__version")
            .filter(
                delivery=delivery,
                pk__in=[identifier(value) for value in bound],
                session_key=request.session.session_key,
            )
        )
        now = timezone.now()
        for a in attempts:
            proctor.expire(a, now)
            if a.status in ("running", "saving"):
                raise PermissionDenied(
                    "You cannot exit while your exam is running, paused, or uploading its final checkpoint."
                )
        seb.verify(request, delivery)
    return Response({"url": f"{settings.PUBLIC_ORIGIN}/exam-exit/{delivery.pk}"})
