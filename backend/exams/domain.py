import math, uuid
from decimal import Decimal, InvalidOperation
from django.utils import timezone
from django.db import transaction
from rest_framework.exceptions import ValidationError
from . import question_system as questions_v2

TYPES = tuple(questions_v2.NAMES)


def validate_questions(items, publish=False):
    if not isinstance(items, list) or len(items) > 200:
        raise ValidationError("A test supports up to 200 questions.")
    seen = set()
    for q in items:
        if not isinstance(q, dict) or q.get("type") not in TYPES:
            raise ValidationError("Unsupported question type.")
        q.setdefault("id", str(uuid.uuid4()))
        try:
            uuid.UUID(str(q["id"]))
            if not isinstance(q["id"], str):
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise ValidationError("Question identifiers must be UUID strings.")
        if q.get("image"):
            import re

            if not isinstance(q["image"], str) or not re.fullmatch(
                r"/api/v1/media/[0-9a-f-]{36}", q["image"]
            ):
                raise ValidationError("Use an image uploaded through ExaTest.")
        identity = str(uuid.UUID(q["id"]))
        if identity in seen:
            raise ValidationError("Question identifiers must be unique.")
        seen.add(identity)
        if (
            not isinstance(q.get("prompt", ""), str)
            or len(q.get("prompt", "")) > 20000
            or publish
            and not q.get("prompt", "").strip()
        ):
            raise ValidationError("Every question needs a prompt before publishing.")
        try:
            points = float(q.get("points", 1))
            ungraded = questions_v2.grading_mode(q) == "ungraded"
            if isinstance(q.get("points"), bool) or not math.isfinite(points) or (points < 0 if ungraded else points <= 0) or points > 1000:
                raise ValueError()
            q["points"] = 0 if ungraded else points
        except (TypeError, ValueError):
            raise ValidationError("Question points must be between 0 and 1000.")
        if q["type"] in questions_v2.NEW_TYPES:
            questions_v2.validate_question(q, publish)
            continue
        auto_key = publish and questions_v2.grading_mode(q) == "auto"
        if q["type"] in ("mcq", "multiple_select", "true_false"):
            options = (
                ["True", "False"] if q["type"] == "true_false" else q.get("options", [])
            )
            if (
                not isinstance(options, list)
                or not 2 <= len(options) <= 20
                or not all(isinstance(o, str) for o in options)
            ):
                raise ValidationError("Choice questions need 2 to 20 text options.")
            q["options"] = options
            correct = q.get("correct", [])
            if (
                not isinstance(correct, list)
                or any(
                    type(i) is not int or i < 0 or i >= len(options) for i in correct
                )
                or len(correct) != len(set(correct))
            ):
                raise ValidationError("Select valid correct options.")
            if auto_key and (
                not correct or q["type"] != "multiple_select" and len(correct) != 1
            ):
                raise ValidationError("Choose the correct answer before publishing.")
        if (
            q["type"] == "blank"
            and auto_key
            and (
                not isinstance(q.get("accepted"), list)
                or not q["accepted"]
                or not all(isinstance(s, str) and s.strip() for s in q["accepted"])
            )
        ):
            raise ValidationError("Text answers need accepted answers.")
        if q["type"] == "numerical":
            try:
                if auto_key:
                    if not Decimal(str(q.get("answer"))).is_finite():
                        raise ValueError()
                tolerance = Decimal(str(q.get("tolerance", 0)))
                if not tolerance.is_finite() or tolerance < 0:
                    raise ValueError()
            except (InvalidOperation, ValueError, TypeError):
                raise ValidationError(
                    "Provide a finite numerical answer and nonnegative tolerance."
                )
        questions_v2.validate_common(q, publish)
    if publish and not items:
        raise ValidationError("Add a question before publishing.")
    return items


def public_questions(items):
    return [questions_v2.public_question(q) for q in items]


def grade(attempt):
    result = {}
    for q in attempt.delivery.version.payload["questions"]:
        answer = attempt.answers.get(q["id"])
        if q["type"] in questions_v2.NEW_TYPES or questions_v2.grading_mode(q) != "auto":
            result[q["id"]] = questions_v2.grade_question(q, answer)
            continue
        correct = False
        if q["type"] in ("mcq", "multiple_select", "true_false"):
            correct = isinstance(answer, list) and set(answer) == set(q["correct"])
        elif q["type"] == "blank":
            normalize = lambda s: (
                s.strip() if q.get("case_sensitive", False) else s.strip().casefold()
            )
            correct = isinstance(answer, str) and normalize(answer) in [
                normalize(x) for x in q["accepted"]
            ]
        elif q["type"] == "numerical":
            try:
                number = Decimal(str(answer))
                correct = number.is_finite() and abs(
                    number - Decimal(str(q["answer"]))
                ) <= Decimal(str(q.get("tolerance", 0)))
            except (InvalidOperation, TypeError):
                pass
        result[q["id"]] = {"score": q["points"] if correct else 0, "feedback": ""}
    return result


@transaction.atomic
def finish(attempt):
    locked = type(attempt).all_objects.select_for_update(of=("self",)).only("status").get(pk=attempt.pk)
    if locked.status == "submitted":
        attempt.refresh_from_db()
        return attempt
    if attempt.status == "running":
        from .response_assets import seal_attempt
        seal_attempt(attempt)
        attempt.status = "submitted"
        attempt.submitted_at = min(timezone.now(), attempt.deadline) if attempt.deadline else timezone.now()
        attempt.grades = grade(attempt)
        attempt.revision += 1
        attempt.save(update_fields=["status", "submitted_at", "grades", "revision", "answers"])
    return attempt


def validate_answers(answers, questions):
    if not isinstance(answers, dict):
        raise ValidationError("Answers must be an object.")
    by_id = {q["id"]: q for q in questions}
    for key, value in answers.items():
        q = by_id.get(key)
        if not q:
            raise ValidationError("Unknown question.")
        if q["type"] in questions_v2.NEW_TYPES:
            questions_v2.validate_answer(q, value)
        elif q["type"] in ("mcq", "multiple_select", "true_false"):
            if (
                not isinstance(value, list)
                or any(
                    type(i) is not int or i < 0 or i >= len(q["options"]) for i in value
                )
                or len(value) != len(set(value))
                or q["type"] != "multiple_select"
                and len(value) > 1
            ):
                raise ValidationError("Invalid choice answer.")
        elif not isinstance(value, str) or len(value) > 50000:
            raise ValidationError("Text answers must be at most 50,000 characters.")
    return answers
