import copy as copy_module
import csv, hashlib, io, math, re, secrets, uuid
from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import authenticate, login, logout, password_validation
from django.contrib.auth.hashers import make_password, check_password
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q, Count
from django.http import HttpResponse, FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, PermissionDenied, NotFound
from .models import (
    Teacher,
    Roster,
    RosterShare,
    Student,
    Test,
    TestShare,
    TestVersion,
    Delivery,
    Attempt,
    Allowance,
    Media,
    AuditEvent,
    RecoveryTicket,
    AuthorAsset,
)
from .domain import validate_questions, public_questions, finish, validate_answers
from .question_system import asset_urls, remap_assets, completion, requirements, public_question
from . import proctor, recovery, seb, lifecycle, access, notifications
from .working_tools import apply_documents
from .seb_schema import normalize_options, schema_data


def text(value, label, maximum=180):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValidationError(
            f"{label} is required and must be at most {maximum} characters."
        )
    return value.strip()


def integer(value, minimum, maximum, label):
    try:
        if isinstance(value, bool) or str(int(value)) != str(value):
            raise ValueError()
        result = int(value)
    except (ValueError, TypeError):
        raise ValidationError(f"{label} must be a whole number.")
    if result < minimum or result > maximum:
        raise ValidationError(f"{label} must be between {minimum} and {maximum}.")
    return result


def identifier(value):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        raise ValidationError("Invalid identifier.")


def teacher(request):
    if not request.user.is_authenticated or not request.user.verified:
        raise PermissionDenied("Sign in with a verified teacher account.")
    return request.user


def audit(user, action, resource):
    AuditEvent.objects.create(actor=user, action=action, resource=str(resource))


def test_for(user, pk, edit=False, owner=False):
    obj = get_object_or_404(Test.objects.select_related("owner"), pk=pk)
    if owner and obj.owner_id != user.pk:
        raise PermissionDenied("Only the owner can perform this action.")
    return access.require(user, obj, "edit" if edit else "view")


def roster_for(user, pk, manage=False, owner=False):
    obj = get_object_or_404(Roster.objects.select_related("owner"), pk=pk)
    if owner and obj.owner_id != user.pk:
        raise PermissionDenied("Only the owner can perform this action.")
    return access.require(user, obj, "add_students" if manage else "view")


def role(obj, user):
    values = access.permissions(user, obj)
    return "owner" if obj.owner_id == user.pk else ("edit" if "edit" in values else "manage" if "add_students" in values or "reset_passwords" in values else "view")


def test_data(obj, user):
    return {
        "id": obj.pk,
        "title": obj.title,
        "description": obj.description,
        "questions": obj.questions,
        "archived": obj.archived,
        "role": role(obj, user),
        "owner": obj.owner.email,
        **access.metadata(user, obj),
        "updated_at": obj.updated_at,
        "versions": obj.versions.count(),
    }


def roster_data(obj, user, full=False):
    result = {
        "id": obj.pk,
        "title": obj.title,
        "role": role(obj, user),
        "owner": obj.owner.email,
        **access.metadata(user, obj),
        "count": obj.students.count(),
    }
    if full:
        result["students"] = [
            {
                "id": s.pk,
                "username": s.username,
                "first_name": s.first_name,
                "last_name": s.last_name,
                "active": s.active,
            }
            for s in obj.students.order_by("last_name", "first_name")
        ]
        result["shares"] = []  # Sharing details use the permission-scoped sharing API.
    return result


def delivery_data(obj, private=False, user=None):
    result = {
        "public_origin": settings.PUBLIC_ORIGIN,
        "id": obj.pk,
        "title": obj.title,
        "entry_mode": obj.entry_mode,
        "fields": obj.fields,
        "seb_required": obj.seb_required,
        "duration_minutes": obj.duration_minutes,
        "timing_mode": obj.timing_mode,
        "timer_warning_minutes": obj.timer_warning_minutes,
        "opens_at": obj.opens_at,
        "closes_at": obj.closes_at,
        "closed": obj.closed,
        "allow_early_submission": obj.allow_early_submission or obj.timing_mode == "untimed",
        "start_mode": obj.start_mode,
        "unified_started_at": obj.unified_started_at,
        "class_paused": obj.class_paused_at is not None,
        "released": obj.released,
        "show_answers": obj.show_answers,
        "question_count": len(obj.version.payload["questions"]),
        "max_attempts": obj.max_attempts,
        "ready": seb.is_ready(obj),
        "seb_verification_mode": obj.seb_verification_mode,
        "version": obj.version.number,
        "instructions": obj.version.payload.get("description", ""),
        "requirements": requirements(obj.version.payload["questions"]),
    }
    if private:
        result.update(
            {
                "test_id": obj.version.test_id,
                "roster_id": obj.roster_id,
                "browser_keys": obj.browser_keys,
                "seb_options": obj.seb_options,
                "seb_config_revision": obj.seb_config_revision,
                "seb_effective_settings": seb.effective_preview(obj),
                "seb_locked": Attempt.all_objects.filter(delivery=obj).exists(),
                "attempt_count": obj.attempts.count(),
                "submitted_count": obj.attempts.filter(status="submitted").count(),
                "launch_url": f"{settings.PUBLIC_ORIGIN}/join/{obj.pk}",
                "config_url": f"/api/v1/deliveries/{obj.pk}/config?token={seb.launch_token(obj)}",
            }
        )
    if private and user:
        result.update(access.metadata(user, obj))
        values = access.permissions(user, obj)
        if "configure_seb" not in values:
            for field in ("browser_keys", "seb_options", "seb_effective_settings", "config_url"):
                result.pop(field, None)
        if "accommodations" in values and obj.roster_id:
            result["accommodation_students"] = list(obj.roster.students.values("id", "first_name", "last_name", "username"))
    return result


def completed_attempt_count(obj):
    states = {str(asset.pk): asset.state for asset in obj.response_assets.all()}
    return sum(completion(q, obj.answers.get(q["id"]), states) == "complete" for q in obj.delivery.version.payload["questions"])


def attempt_data(obj, private=False):
    from .response_assets import asset_data
    questions = obj.delivery.version.payload["questions"]
    attachments = list(obj.response_assets.all())
    referenced = {ident for answer in obj.answers.values() if isinstance(answer, dict) for ident in answer.get("files", [])}
    result = {
        "id": obj.pk,
        "delivery_id": obj.delivery_id,
        "title": obj.delivery.title,
        "first_name": obj.first_name,
        "last_name": obj.last_name,
        "status": obj.status,
        "blocked": obj.blocked,
        "revision": obj.revision,
        "started_at": obj.started_at,
        "deadline": obj.deadline,
        "last_seen": obj.last_seen,
        "submitted_at": obj.submitted_at,
        "answers": obj.answers,
        "essay_documents": obj.essay_documents,
        "annotations": obj.annotations,
        "response_assets": [asset_data(asset) for asset in attachments if private or str(asset.pk) in referenced],
        "flags": obj.flags,
        "questions": public_questions(questions),
        "released": obj.delivery.released and not obj.results_withheld,
        "submission_version": obj.submission_version,
        "grading_revision": obj.grading_revision,
        "server_time": timezone.now(),
        "instructions": obj.delivery.version.payload.get("description", ""),
        "total": sum(q["points"] for q in questions),
    }
    if private or (obj.status == "submitted" and obj.delivery.released and not obj.results_withheld):
        result["grades"] = obj.grades
        # Grading anchors hash private question definitions; students need geometry only.
        result["teacher_markings"] = obj.teacher_markings if private else {
            key: {**value, "anchor": ""} for key, value in obj.teacher_markings.items()
        }
        result["score"] = sum(g["score"] or 0 for g in obj.grades.values())
        result["grading_complete"] = bool(obj.grades) and all(
            g["score"] is not None for g in obj.grades.values()
        )
        if private:
            result["questions"] = questions
        elif obj.delivery.show_answers:
            result["questions"] = [
                {k: v for k, v in q.items() if k != "rubric"} for q in questions
            ]
    if obj.status in ("submitted", "saved") and not private:
        result["recovery_code"] = recovery.code(obj)
        if obj.status == "saved":
            result["resume_code"] = lifecycle.numeric_code(obj)
    result.update(proctor.live_state(obj, timezone.now()))
    if not private and proctor.state(obj) in ("waiting", "paused", "not_started", "saving", "saved"):
        result.update(questions=[], total=0)
    if private:
        result.update(
            {
                "battery_level": obj.battery_level, "battery_charging": obj.battery_charging, "battery_seen_at": obj.battery_seen_at,
                "deleted_at": obj.deleted_at,
                "eligible_actions": {action: lifecycle.eligibility(obj, action) for action in ("add_time", "remove_time", "pause", "resume", "force_submit", "save_later", "release_saved", "revoke_release", "replace_code", "set_untimed", "set_timed", "unblock", "retake", "trash", "restore", "reopen", "release_result")},
                "results_withheld": obj.results_withheld,
                "private_notes": obj.private_notes,
                "teacher_review_flags": obj.teacher_review_flags,
                "individually_paused": obj.individually_paused,
                "last_contact": obj.last_contact,
                "information": obj.information,
                "student_id": obj.student_id,
                "username": obj.student.username if obj.student else "Name entry",
            }
        )
    return result


@api_view(["GET"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def session(request):
    user = request.user
    return Response(
        {
            "code_execution_enabled": settings.CODE_RUNNER_ENABLED,
            "user": (
                {
                    "id": user.pk,
                    "name": user.first_name or user.email.split("@")[0],
                    "email": user.email,
                    "verified": user.verified,
                }
                if user.is_authenticated
                else None
            )
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def auth(request, action):
    data = request.data
    if action == "logout":
        logout(request)
        return Response({"ok": True})
    if action == "verify":
        try:
            payload = signing.loads(
                data.get("token", ""), salt="verify-email", max_age=86400
            )
            user = Teacher.objects.get(pk=payload["id"], email=payload["email"])
        except (signing.BadSignature, Teacher.DoesNotExist, KeyError, TypeError):
            raise ValidationError(
                "This verification link is invalid or expired. Request a new one."
            )
        user.verified = True
        user.save(update_fields=["verified"])
        return Response({"ok": True})
    if action == "reset-confirm":
        user = get_object_or_404(
            Teacher, pk=integer(data.get("user"), 1, 2147483647, "User")
        )
        if not default_token_generator.check_token(user, data.get("token", "")):
            raise ValidationError("The password reset link is invalid or expired.")
        password_validation.validate_password(data.get("password", ""), user)
        user.set_password(data["password"])
        user.save()
        return Response({"ok": True})
    email = text(data.get("email"), "Email", 254).lower()
    validate_email(email)
    if action == "login":
        user = authenticate(request, username=email, password=data.get("password", ""))
        if not user or not user.verified:
            raise ValidationError(
                "Sign-in failed. Check your details and verify your email."
            )
        login(request, user)
        return Response({"ok": True})
    if action not in ("register", "resend", "reset"):
        raise NotFound()
    user = Teacher.objects.filter(email=email).first()
    if action == "register" and not user:
        password_validation.validate_password(data.get("password", ""))
        user = Teacher.objects.create_user(
            username=email,
            email=email,
            password=data["password"],
            first_name=text(data.get("name"), "Name", 100),
        )
    if user and action in ("register", "resend") and not user.verified:
        token = signing.dumps({"id": user.pk, "email": user.email}, salt="verify-email")
        send_mail(
            "Verify your ExaTest email",
            f"Verify your account: {settings.PUBLIC_ORIGIN}/verify?token={token}\nThis link expires in 24 hours.",
            settings.DEFAULT_FROM_EMAIL,
            [email],
        )
    if user and action == "reset":
        token = default_token_generator.make_token(user)
        send_mail(
            "Reset your ExaTest password",
            f"Reset your password: {settings.PUBLIC_ORIGIN}/reset?user={user.pk}&token={token}",
            settings.DEFAULT_FROM_EMAIL,
            [email],
        )
    return Response(
        {
            "ok": True,
            "message": "If the address is eligible, an email has been sent. Check your inbox.",
        }
    )


def validate_media_references(questions, test_id=None):
    for url in asset_urls(questions):
        model = AuthorAsset if url.startswith("/api/v1/assets/") else Media
        if test_id is None or not model.objects.filter(pk=identifier(url.rsplit("/", 1)[-1]), test_id=test_id).exists():
            raise ValidationError("Use assets uploaded to this test. Copying a shared test also copies its assets.")


@api_view(["GET", "POST"])
def tests(request):
    user = teacher(request)
    if request.method == "GET":
        objects = (
            Test.objects.filter(Q(owner=user) | Q(pk__in=access.visible_ids(user, "tests")))
            .distinct()
            .order_by("-updated_at")
        )
        return Response([test_data(t, user) for t in objects])
    title = text(request.data.get("title"), "Test title")
    questions = validate_questions(request.data.get("questions", []))
    validate_media_references(questions)
    obj = Test.objects.create(
        owner=user,
        title=title,
        description=request.data.get("description", ""),
        questions=questions,
    )
    audit(user, "test.create", obj.pk)
    return Response(test_data(obj, user), status=201)


@api_view(["GET", "PATCH", "POST"])
def test_detail(request, pk):
    user = teacher(request)
    obj = test_for(user, pk)
    if request.method == "POST":
        access.require(user, obj, "copy")
    if request.method == "PATCH":
        if set(request.data) - {"archived"}:
            access.require(user, obj, "edit")
        if "archived" in request.data:
            access.require(user, obj, "archive")
    if request.method == "GET":
        result = test_data(obj, user)
        result["shares"] = []  # Sharing details use the permission-scoped sharing API.
        return Response(result)
    if request.method == "POST":
        from django.core.files.base import ContentFile

        with transaction.atomic():
            copied = Test.objects.create(
                owner=user,
                title=f"{obj.title[:170]} (copy)",
                description=obj.description,
                questions=[],
            )
            questions = copy_module.deepcopy(obj.questions)
            mapping = {}
            for url in asset_urls(questions):
                pdf = url.startswith("/api/v1/assets/")
                model = AuthorAsset if pdf else Media
                source = get_object_or_404(model, pk=identifier(url.rsplit("/", 1)[-1]), test=obj)
                clone = model.objects.create(test=copied, **({"name": source.name, "size": source.size, "pages": source.pages} if pdf else {}))
                with source.file.open("rb") as stream:
                    clone.file.save(f"{clone.pk}.{'pdf' if pdf else 'jpg'}", ContentFile(stream.read()))
                mapping[url] = f"/api/v1/{'assets' if pdf else 'media'}/{clone.pk}"
            copied.questions = remap_assets(questions, mapping)
            copied.save(update_fields=["questions"])
            audit(user, "test.copy", obj.pk)
        return Response(test_data(copied, user), status=201)
    with transaction.atomic():
        obj = Test.objects.select_for_update().get(pk=obj.pk)
        if request.data.get("updated_at") and request.data[
            "updated_at"
        ] != obj.updated_at.isoformat().replace("+00:00", "Z"):
            return Response(
                {"detail": "Another teacher edited this test. Reload before saving."},
                status=409,
            )
        obj.title = text(request.data.get("title", obj.title), "Test title")
        obj.description = str(request.data.get("description", obj.description))[:10000]
        if "questions" in request.data:
            obj.questions = validate_questions(request.data["questions"])
            validate_media_references(obj.questions, obj.pk)
        if "archived" in request.data:
            if obj.owner_id != user.pk:
                raise PermissionDenied("Only the owner can archive this test.")
            obj.archived = bool(request.data["archived"])
        obj.save()
        audit(user, "test.update", obj.pk)
    return Response(test_data(obj, user))


@api_view(["GET", "POST"])
def rosters(request):
    user = teacher(request)
    if request.method == "POST":
        obj = Roster.objects.create(
            owner=user, title=text(request.data.get("title"), "Roster title")
        )
        return Response(roster_data(obj, user, True), status=201)
    return Response(
        [
            roster_data(obj, user)
            for obj in Roster.objects.filter(Q(owner=user) | Q(pk__in=access.visible_ids(user, "rosters")))
            .distinct()
            .order_by("-created_at")
        ]
    )


@api_view(["GET", "POST"])
def roster_detail(request, pk):
    user = teacher(request)
    obj = roster_for(user, pk, manage=request.method == "POST")
    if request.method == "GET":
        return Response(roster_data(obj, user, True))
    if request.data.get("student_id"):
        sid = identifier(request.data["student_id"])
        # Attaching existing accounts requires access through an already shared roster.
        student = get_object_or_404(
            Student.objects.filter(
                Q(rosters__owner=user) | Q(rosters__pk__in=access.visible_ids(user, "rosters"))
            ).distinct(),
            pk=sid,
        )
        obj.students.add(student)
        return Response(roster_data(obj, user, True))
    rows = request.data.get("students", [])
    if (
        not isinstance(rows, list)
        or not 1 <= len(rows) <= 200
        or not all(isinstance(row, dict) for row in rows)
    ):
        raise ValidationError("Provide between 1 and 200 students.")
    credentials = []
    with transaction.atomic():
        for row in rows:
            first = text(row.get("first_name"), "First name", 100)
            last = text(row.get("last_name"), "Last name", 100)
            username = (
                re.sub(r"[^a-z0-9]", "", (first[:1] + last).lower())[:25] or "student"
            )
            username += "-" + secrets.token_hex(4)
            password = secrets.token_urlsafe(10)
            student = Student.objects.create(
                username=username,
                password=make_password(password),
                first_name=first,
                last_name=last,
            )
            obj.students.add(student)
            credentials.append(
                {
                    "id": str(student.pk),
                    "first_name": first,
                    "last_name": last,
                    "username": username,
                    "password": password,
                }
            )
        audit(user, "student.generate", obj.pk)
    response = Response({"credentials": credentials}, status=201)
    response["Cache-Control"] = "no-store"
    return response


@api_view(["POST"])
def student_reset(request, pk, student_id):
    user = teacher(request)
    roster = roster_for(user, pk)
    access.require(user, roster, "reset_passwords")
    student = get_object_or_404(roster.students, pk=student_id)
    password = secrets.token_urlsafe(10)
    student.password = make_password(password)
    student.save(update_fields=["password"])
    audit(user, "student.reset_password", student.pk)
    response = Response({"username": student.username, "password": password})
    response["Cache-Control"] = "no-store"
    return response


def delivery_fields(data):
    if not isinstance(data, list) or len(data) > 20:
        raise ValidationError("Add at most 20 optional information fields.")
    seen = set()
    for field in data:
        if not isinstance(field, dict):
            raise ValidationError("Invalid information field.")
        field["id"] = str(identifier(field.get("id", uuid.uuid4())))
        if field["id"] in seen:
            raise ValidationError("Field identifiers must be unique.")
        seen.add(field["id"])
        field["label"] = text(field.get("label"), "Field label", 100)
        if field.get("type") not in ("text", "number", "date", "select"):
            raise ValidationError("Unsupported information field type.")
        field["required"] = False
        if field["type"] == "select" and (
            not isinstance(field.get("options"), list)
            or not 1 <= len(field["options"]) <= 50
            or not all(isinstance(s, str) and s.strip() for s in field["options"])
        ):
            raise ValidationError("Dropdown fields need text options.")
    return data


@api_view(["GET"])
def seb_settings_schema(request):
    teacher(request)
    return Response(schema_data())


def verification_mode(value):
    if value not in ("config", "strict"):
        raise ValidationError("Choose Automatic or Strict SEB verification.")
    return value


@api_view(["GET", "POST"])
def deliveries(request):
    user = teacher(request)
    if request.method == "GET":
        return Response(
            [
                delivery_data(d, True, user)
                for d in Delivery.objects.filter(Q(owner=user) | Q(pk__in=access.visible_ids(user, "deliveries")))
                .select_related("version")
                .order_by("-created_at")
            ]
        )
    data = request.data
    if "seb_required" in data and type(data["seb_required"]) is not bool:
        raise ValidationError("seb_required must be a boolean.")
    seb_options = normalize_options(data.get("seb_options", {}))
    seb_mode = verification_mode(data.get("seb_verification_mode", "config"))
    obj = test_for(
        user, integer(data.get("test_id"), 1, 2147483647, "Test")
    )
    access.require(user, obj, "publish")
    if obj.archived:
        raise ValidationError("Restore the test before creating a delivery.")
    validate_questions(obj.questions, publish=True)
    validate_media_references(obj.questions, obj.pk)
    if any(q["type"] == "coding" for q in obj.questions):
        from .coding import require_runtime
        for q in obj.questions:
            if q["type"] == "coding":
                require_runtime(q["config"].get("language", {}))
    if type(data.get("allow_early_submission", True)) is not bool:
        raise ValidationError("Early submission must be a boolean.")
    start_mode = data.get("start_mode", "independent")
    if start_mode not in ("independent", "unified"):
        raise ValidationError("Choose Independent start or Unified start.")
    timing_mode = data.get("timing_mode", "timed")
    if timing_mode not in ("timed", "untimed"):
        raise ValidationError("Choose timed or untimed mode.")
    mode = data.get("entry_mode", "both")
    if mode not in ("account", "name", "both"):
        raise ValidationError("Choose a valid entry mode.")
    roster = roster_for(user, data["roster_id"]) if data.get("roster_id") else None
    if roster:
        access.require(user, roster, "use")
    if mode != "name" and not roster:
        raise ValidationError("Assign a roster for student account entry.")
    dates = {}
    for field in ("opens_at", "closes_at"):
        value = data.get(field)
        dates[field] = (
            parse_datetime(value) if isinstance(value, str) and value else None
        )
        if value and (not dates[field] or timezone.is_naive(dates[field])):
            raise ValidationError("Schedules must include a timezone.")
    if (
        dates["opens_at"]
        and dates["closes_at"]
        and dates["closes_at"] <= dates["opens_at"]
    ):
        raise ValidationError("Closing time must follow opening time.")
    with transaction.atomic():
        obj = Test.objects.select_for_update().get(pk=obj.pk)
        validate_questions(obj.questions, publish=True)
        validate_media_references(obj.questions, obj.pk)
        version = TestVersion.objects.create(
            test=obj,
            number=obj.versions.count() + 1,
            payload={
                "title": obj.title,
                "description": obj.description,
                "questions": obj.questions,
            },
        )
        d = Delivery.objects.create(
            owner=user,
            version=version,
            title=text(data.get("title", obj.title), "Delivery title"),
            roster=roster,
            allow_early_submission=data.get("allow_early_submission", True),
            entry_mode=mode,
            start_mode=start_mode,
            fields=delivery_fields(data.get("fields", [])),
            seb_required=bool(data.get("seb_required", True)),
            seb_options=seb_options,
            seb_verification_mode=seb_mode,
            timing_mode=timing_mode,
            timer_warning_minutes=integer(data.get("timer_warning_minutes", 5), 1, 60, "Timer warning"),
            duration_minutes=integer(
                data.get("duration_minutes", 45), 1, 1440, "Duration"
            ),
            max_attempts=integer(data.get("max_attempts", 1), 1, 100, "Attempt limit"),
            **dates,
        )
        d.seb_settings, quit_password = seb.make_settings(d, seb_options)
        d.config_key = seb.config_key(d.seb_settings)
        d.save()
        audit(user, "delivery.create", d.pk)
    result = delivery_data(d, True, user)
    result["quit_password"] = quit_password
    return Response(result, status=201)


@api_view(["GET", "PATCH"])
@permission_classes([AllowAny])
def delivery_detail(request, code):
    d = get_object_or_404(Delivery.objects.select_related("version"), pk=code)
    private = bool(access.permissions(request.user, d))
    if request.method == "GET":
        return Response(delivery_data(d, private, request.user if private else None))
    user = teacher(request)
    access.require(user, d, "view_progress")
    data = request.data
    field_permissions = {"closed": "close_entry" if data.get("closed") else "open_entry", "released": "release_results", "show_answers": "show_answers", "allow_early_submission": "submission_policy", "timing_mode": "set_timing", "timer_warning_minutes": "edit_settings", "closes_at": "edit_settings"}
    for field in data:
        access.require(user, d, field_permissions.get(field, "configure_seb"))
    config_fields = {
        "seb_options",
        "seb_verification_mode",
        "browser_keys",
        "reset_quit_password",
    }
    password = None
    with transaction.atomic():
        d = (
            Delivery.objects.select_for_update(of=("self",))
            .select_related("version")
            .get(pk=code)
        )
        editing_config = bool(config_fields.intersection(data))
        if editing_config:
            if Attempt.all_objects.filter(delivery=d).exists():
                raise ValidationError(
                    "SEB settings are locked after the first attempt starts. Create a new delivery to change them."
                )
            if (
                type(data.get("seb_config_revision")) is not int
                or data["seb_config_revision"] != d.seb_config_revision
            ):
                return Response(
                    {
                        "detail": "SEB settings changed or the configuration revision is missing. Reload before saving.",
                        "seb_config_revision": d.seb_config_revision,
                    },
                    status=409,
                )
            if (
                "reset_quit_password" in data
                and type(data["reset_quit_password"]) is not bool
            ):
                raise ValidationError("reset_quit_password must be a boolean.")
            options = normalize_options(data.get("seb_options", d.seb_options))
            mode = verification_mode(
                data.get("seb_verification_mode", d.seb_verification_mode)
            )
            regenerate = (
                options != normalize_options(d.seb_options)
                or mode != d.seb_verification_mode
                or bool(data.get("reset_quit_password"))
            )
            if regenerate and data.get("browser_keys"):
                raise ValidationError(
                    "Save the settings first, then register Browser Exam Keys for the new configuration."
                )
            d.seb_verification_mode = mode
            if regenerate:
                password = seb.regenerate(
                    d, options, bool(data.get("reset_quit_password"))
                )
            if "browser_keys" in data:
                keys = data["browser_keys"]
                if (
                    not isinstance(keys, list)
                    or len(keys) > 30
                    or not all(
                        isinstance(key, str) and re.fullmatch(r"[0-9a-fA-F]{64}", key)
                        for key in keys
                    )
                ):
                    raise ValidationError(
                        "Enter 64-character hexadecimal Browser Exam Keys."
                    )
                if keys and mode != "strict":
                    raise ValidationError(
                        "Browser Exam Keys are only used in Strict verification."
                    )
                approved = list(dict.fromkeys(key.lower() for key in keys))
                if not regenerate and approved != d.browser_keys:
                    d.seb_config_revision += 1
                d.browser_keys = approved
        for field in ("closed", "released", "show_answers", "allow_early_submission"):
            if field in data:
                if type(data[field]) is not bool:
                    raise ValidationError(f"{field} must be a boolean.")
                setattr(d, field, data[field])
        if "timing_mode" in data:
            if data["timing_mode"] not in ("timed", "untimed"):
                raise ValidationError("Choose timed or untimed mode.")
            if d.attempts.exists():
                raise ValidationError("Use individual student timing actions after attempts exist.")
            d.timing_mode = data["timing_mode"]
        if "timer_warning_minutes" in data:
            d.timer_warning_minutes = integer(data["timer_warning_minutes"], 1, 60, "Timer warning")
        if "closes_at" in data:
            value = data["closes_at"]
            close = parse_datetime(value) if isinstance(value, str) and value else None
            if value and (not close or timezone.is_naive(close)):
                raise ValidationError("Closing time must include a timezone.")
            if close and d.opens_at and close <= d.opens_at:
                raise ValidationError("Closing time must follow opening time.")
            d.closes_at = close
            attempts = list(d.attempts.select_for_update().filter(status__in=lifecycle.NONTERMINAL).order_by("pk"))
            for attempt in attempts:
                attempt.hard_close_at = close
                if attempt.status == "running":
                    if attempt.timing_mode == "untimed" or proctor.state(attempt) == "paused":
                        attempt.deadline = close
                    elif close and attempt.deadline:
                        attempt.deadline = min(close, attempt.deadline)
                attempt.control_revision += 1
            Attempt.objects.bulk_update(attempts, ["hard_close_at", "deadline", "control_revision"])
        d.save()
        audit(
            user, "delivery.seb_update" if editing_config else "delivery.update", d.pk
        )
    result = delivery_data(d, True, user)
    if password:
        result["quit_password"] = password
    return Response(result)


@api_view(["GET"])
@permission_classes([AllowAny])
def config(request, code):
    d = get_object_or_404(Delivery, pk=code)
    try:
        valid = signing.loads(
            request.query_params.get("token", ""), salt="seb-launch", max_age=600
        ) == {"delivery_id": str(d.pk), "revision": d.seb_config_revision}
    except signing.BadSignature:
        valid = False
    owner = "configure_seb" in access.permissions(request.user, d)
    if not valid and not owner:
        raise PermissionDenied("Launch link expired. Reopen the test link.")
    if not owner and d.opens_at and timezone.now() < d.opens_at:
        raise PermissionDenied("This delivery is not open yet.")
    response = HttpResponse(seb.config_bytes(d), content_type="application/seb")
    response["Content-Disposition"] = 'attachment; filename="ExaTest.seb"'
    response["Cache-Control"] = "no-store"
    return response


@api_view(["POST"])
@permission_classes([AllowAny])
def launch(request, code):
    d = get_object_or_404(Delivery, pk=code)
    # A student may need a fresh launch file to recover an existing attempt.
    if d.opens_at and timezone.now() < d.opens_at:
        raise PermissionDenied("This delivery is not open yet.")
    if not seb.is_ready(d):
        raise PermissionDenied(
            "The teacher has not finished SEB setup for this delivery. Automatic mode needs a valid configuration; Strict mode also needs approved Browser Exam Keys."
        )
    path = f"/api/v1/deliveries/{d.pk}/config?token={seb.launch_token(d)}"
    ticket = request.data.get("recovery_ticket")
    if ticket:
        ticket = text(ticket, "Recovery ticket", 128)
        if not re.fullmatch(r"[A-Za-z0-9_-]+", ticket):
            raise ValidationError("Invalid recovery ticket.")
        path += "&recovery_ticket=" + ticket
    return Response(
        {
            "config_url": settings.PUBLIC_ORIGIN + path,
            "recovery_query_supported": bool(d.seb_settings.get("startURLAppendQueryParameter")),
            "seb_url": ("sebs://" if settings.PUBLIC_ORIGIN.startswith("https://") else "seb://")
            + settings.PUBLIC_ORIGIN.split("://", 1)[1] + path,
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def verify_seb(request, code):
    d = get_object_or_404(Delivery, pk=code)
    seb.verify(request, d)
    return Response({"ok": True})


def check_window(d):
    now = timezone.now()
    if (
        d.closed
        or d.opens_at
        and now < d.opens_at
        or d.closes_at
        and now >= d.closes_at
    ):
        raise PermissionDenied("This delivery is not open.")


def bind_session(request, attempt):
    if not request.session.session_key:
        request.session.create()
    attempt.session_key = request.session.session_key
    attempt.save(update_fields=["session_key"])
    mapping = request.session.get("exam_attempts", {})
    mapping[str(attempt.pk)] = True
    request.session["exam_attempts"] = mapping


@api_view(["POST"])
@permission_classes([AllowAny])
def enter(request, code):
    # Serialize starts per delivery, protecting attempt limits and snapshot identity.
    with transaction.atomic():
        d = get_object_or_404(
            Delivery.objects.select_for_update(of=("self",), no_key=True).select_related(
                "version", "roster"
            ),
            pk=code,
        )
        seb.verify(request, d)
        mode = request.data.get("mode")
        if mode not in ("account", "name") or d.entry_mode not in ("both", mode):
            raise PermissionDenied("This entry method is not enabled.")
        student = None
        if mode == "account":
            student = Student.objects.filter(
                username=str(request.data.get("username", "")).lower(), active=True
            ).first()
            if (
                not student
                or not d.roster
                or not d.roster.students.filter(pk=student.pk).exists()
                or not check_password(
                    request.data.get("password", ""), student.password
                )
            ):
                raise ValidationError(
                    "Invalid credentials or this account is not assigned to this delivery."
                )
            first, last = student.first_name, student.last_name
            previous = d.attempts.filter(student=student)
            allowance = Allowance.objects.filter(delivery=d, student=student).first()
            limit = allowance.max_attempts if allowance else d.max_attempts
            extra = allowance.extra_minutes if allowance else 0
        else:
            previous = d.attempts.none()
            if request.session.session_key:
                previous = d.attempts.filter(
                    student=None, session_key=request.session.session_key
                )
            limit, extra = d.max_attempts, 0
        running = previous.filter(status__in=lifecycle.NONTERMINAL).select_for_update().first()
        if running:
            running.delivery = d
            proctor.expire(running, timezone.now())
        if running and running.status in lifecycle.NONTERMINAL:
            if running.blocked:
                raise PermissionDenied(
                    "This attempt is blocked. Ask your teacher to unlock it."
                )
            bind_session(request, running)
            return Response(attempt_data(running))
        check_window(d)
        if mode == "name":
            first = text(request.data.get("first_name"), "First name", 100)
            last = text(request.data.get("last_name"), "Last name", 100)
        if previous.exclude(status="not_started").count() >= limit:
            grant = previous.select_for_update().filter(retake_credits__gt=0).order_by("started_at").first() if student is None else None
            if not grant:
                raise PermissionDenied("Attempt limit reached. Ask your teacher for a retake.")
            grant.retake_credits -= 1
            lifecycle.save_control(grant)
        info = request.data.get("information", {})
        if not isinstance(info, dict):
            raise ValidationError("Invalid information fields.")
        information = {}
        for field in d.fields:
            value = info.get(field["id"], "")
            if value in ("", None):
                continue
            if not isinstance(value, str) or len(value) > 1000:
                raise ValidationError(
                    "Information fields must be text of at most 1,000 characters."
                )
            if field["type"] == "select" and value not in field["options"]:
                raise ValidationError("Choose a listed dropdown option.")
            if field["type"] == "number":
                try:
                    if not Decimal(value).is_finite():
                        raise ValueError()
                except Exception:
                    raise ValidationError("Enter a valid number.")
            if field["type"] == "date":
                from datetime import date

                try:
                    date.fromisoformat(value)
                except ValueError:
                    raise ValidationError("Enter a valid date.")
            information[field["id"]] = value
        token = secrets.token_urlsafe(24)
        now = timezone.now()
        is_untimed = d.timing_mode == "untimed" or (mode == "account" and allowance and allowance.untimed)
        cutoff = d.closes_at + timedelta(minutes=0 if is_untimed else extra) if d.closes_at else None
        waiting = (
            (d.start_mode == "unified" and not d.unified_started_at)
            or d.class_paused_at is not None
        )
        if not is_untimed and d.shared_deadline and d.shared_deadline <= (d.class_paused_at or now):
            raise PermissionDenied("The shared exam time has ended.")
        attempt = Attempt(
            delivery=d,
            student=student,
            first_name=first,
            last_name=last,
            information=information,
            recovery_hash=hashlib.sha256(token.encode()).hexdigest(),
            timing_mode="untimed" if is_untimed else "timed",
            deadline=d.closes_at,
            hard_close_at=cutoff,
            accommodation_minutes=extra,
            status="waiting",
            session_key="",
            last_contact=now,
        )
        if not waiting:
            proctor.activate(attempt, now)
            if d.start_mode == "independent":
                attempt.control_revision = 0  # Compatibility with existing API clients.
        attempt.save()
        bind_session(request, attempt)
        result = attempt_data(attempt)
        return Response(result, status=201)


@api_view(["POST"])
@permission_classes([AllowAny])
def recover(request, code):
    d = get_object_or_404(Delivery, pk=code)
    parts = str(request.data.get("recovery_code", "")).split(".", 1)
    if len(parts) != 2:
        raise ValidationError("Enter the full recovery code.")
    with transaction.atomic():
        a = get_object_or_404(
            Attempt.objects.select_for_update(), pk=identifier(parts[0]), delivery=d
        )
        if not recovery.valid(a, parts[1]):
            raise PermissionDenied("Invalid recovery code.")
        a.delivery = d
        proctor.expire(a, timezone.now())
        if a.status in lifecycle.NONTERMINAL:
            seb.verify(request, d)
        if a.blocked and a.status in proctor.ACTIVE:
            raise PermissionDenied(
                "This attempt is blocked. Ask your teacher to unlock it."
            )
        bind_session(request, a)
    return Response(attempt_data(a))


@api_view(["POST"])
@permission_classes([AllowAny])
def attempt_action(request, pk, action):
    with transaction.atomic():
        if action in ("assistance", "checkpoint", "resume"):
            # Message IDs must commit in delivery order for cursor-based chat.
            # Take locks in the same delivery -> attempt order as teacher commands.
            delivery_id = get_object_or_404(Attempt.objects.only("delivery_id"), pk=pk).delivery_id
            Delivery.objects.select_for_update(no_key=True).get(pk=delivery_id)
        a = get_object_or_404(
            Attempt.objects.select_for_update(of=("self",)).select_related(
                "delivery__version"
            ),
            pk=pk,
        )
        if (
            not request.session.get("exam_attempts", {}).get(str(a.pk))
            or a.session_key != request.session.session_key
        ):
            raise PermissionDenied("Sign in again or recover this attempt.")
        now = timezone.now()
        proctor.expire(a, now)
        if a.status in lifecycle.NONTERMINAL:
            if a.blocked:
                raise PermissionDenied(
                    "This attempt is blocked. Ask your teacher to unlock it."
                )
            try:
                seb.verify(request, a.delivery)
            except PermissionDenied as error:
                a.blocked = True
                a.save(update_fields=["blocked"])
                # Return rather than raising so the transaction commits the block.
                return Response(
                    {"detail": str(error.detail), "blocked": True}, status=403
                )
        notifications.battery(a, request.data.get("battery"), now)
        if action == "resume":
            lifecycle.resume(a, now)
            return Response(attempt_data(a))
        if action == "checkpoint":
            if a.status != "saving":
                return Response(attempt_data(a), status=200 if a.status == "saved" and a.checkpoint_confirmed else 409)
            if request.data.get("revision") != a.revision or request.data.get("control_revision") != a.control_revision:
                return Response({"detail": "A newer save exists; retain your device copy and ask your teacher.", "revision": a.revision}, status=409)
            answers = validate_answers(request.data.get("answers", a.answers), a.delivery.version.payload["questions"])
            from .response_assets import validate_response_assets
            validate_response_assets(a, answers)
            a.answers = answers
            apply_documents(a, request.data)
            flags = request.data.get("flags", a.flags)
            valid_ids = {q["id"] for q in a.delivery.version.payload["questions"]}
            if not isinstance(flags, list) or any(not isinstance(key, str) or key not in valid_ids for key in flags):
                raise ValidationError("Invalid flags.")
            a.flags = list(dict.fromkeys(flags))
            a.revision += 1
            lifecycle.settle_checkpoint(a, now, confirmed=True)
            return Response(attempt_data(a))
        if action in ("live", "assistance"):
            if action == "assistance":
                if a.status not in proctor.ACTIVE:
                    raise ValidationError("This attempt has ended.")
                changed = student_assistance(a, request.data, now)
                if changed and (request.data.get("action") == "message" or request.data.get("action") == "hand" and request.data.get("raised")):
                    notifications.help_event(a)
            if a.status in proctor.ACTIVE and (
                a.last_contact is None or now - a.last_contact >= timedelta(seconds=5)
            ):
                a.last_contact = now
                a.save(update_fields=["last_contact"])
            return Response({
                **proctor.live_state(a, now),
                "chat": proctor.message_page(
                    a.delivery, a, after=chat_cursor(request.data.get("after")),
                    before=chat_cursor(request.data.get("before")),
                ),
            })
        if action == "read":
            return Response(attempt_data(a))
        if action not in ("save", "submit"):
            raise NotFound()
        if proctor.state(a) in ("paused", "waiting"):
            return Response(
                {"detail": "Wait for the proctor before answering.", **proctor.live_state(a, now)},
                status=423,
            )
        if a.status != "running":
            return Response(attempt_data(a), status=200 if action == "submit" else 409)
        control_revision = request.data.get("control_revision", 0)
        if type(control_revision) is not int or control_revision != a.control_revision:
            return Response(
                {"detail": "Exam controls changed. Refresh your exam status.", **proctor.live_state(a, now)},
                status=423,
            )
        if request.data.get("revision") != a.revision:
            return Response(
                {
                    "detail": "A newer answer save exists. Reload this attempt.",
                    "revision": a.revision,
                },
                status=409,
            )
        if action == "submit" and not a.delivery.allow_early_submission and a.timing_mode != "untimed":
            return Response({
                "detail": "Submission is available when your exam time ends.",
                **proctor.live_state(a, now),
            }, status=423)
        answers = validate_answers(
            request.data.get("answers", a.answers),
            a.delivery.version.payload["questions"],
        )
        from .response_assets import validate_response_assets
        validate_response_assets(a, answers)
        a.answers = answers
        flags = request.data.get("flags", a.flags)
        valid_ids = {q["id"] for q in a.delivery.version.payload["questions"]}
        if not isinstance(flags, list) or not all(
            isinstance(x, str) and x in valid_ids for x in flags
        ):
            raise ValidationError("Invalid review flags.")
        a.flags = list(dict.fromkeys(flags))
        apply_documents(a, request.data)
        a.revision += 1
        a.last_contact = now
        a.save()
        if action == "submit":
            finish(a)
        result = attempt_data(a)
        result["chat"] = proctor.message_page(a.delivery, a, after=chat_cursor(request.data.get("after")))
        return Response(result)


@api_view(["GET", "POST"])
def monitor(request, code):
    user = teacher(request)
    d = access.delivery_for(user, code)
    if request.method == "GET":
        return Response(
            {
                "delivery": delivery_data(d, True, user),
                "attempts": [
                    access.attempt_data(user, a, attempt_data(a, True))
                    for a in (Attempt.all_objects.filter(delivery=d, deleted_at__isnull=False) if request.query_params.get("trash") == "1" else d.attempts.all()).select_related("student", "delivery__version").prefetch_related("response_assets").order_by(
                        "last_name", "started_at"
                    )
                ],
            }
        )
    access.require(user, d, "accommodations")
    sid = identifier(request.data.get("student_id"))
    student = get_object_or_404(Student, pk=sid)
    if not d.roster or not d.roster.students.filter(pk=student.pk).exists():
        raise ValidationError("Student must belong to the assigned roster.")
    if type(request.data.get("untimed", False)) is not bool:
        raise ValidationError("Untimed accommodation must be a boolean.")
    Allowance.objects.update_or_create(
        delivery=d,
        student=student,
        defaults={
            "max_attempts": integer(
                request.data.get("max_attempts", d.max_attempts), 1, 100, "Attempts"
            ),
            "extra_minutes": integer(
                request.data.get("extra_minutes", 0), 0, 1440, "Extra time"
            ),
            **({"untimed": request.data["untimed"]} if "untimed" in request.data else {}),
        },
    )
    audit(user, "delivery.accommodation", d.pk)
    return Response({"ok": True})


@api_view(["PATCH"])
def manage_attempt(request, pk):
    user = teacher(request)
    with transaction.atomic():
        a = get_object_or_404(
            Attempt.objects.select_for_update(of=("self",)).select_related(
                "delivery__version"
            ),
            pk=pk,
        )
        access.delivery_for(user, a.delivery_id)
        for field, capability in (("unblock", "unblock"), ("extra_minutes", "add_time"), ("grades", "grade_work")):
            if field in request.data:
                access.require(user, a.delivery, capability)
        if request.data.get("unblock"):
            a.blocked = False
        if "extra_minutes" in request.data:
            if a.status != "running":
                raise ValidationError("Only running attempts can receive extra time.")
            now = timezone.now()
            if a.deadline is not None and now >= a.deadline:
                raise ValidationError("This attempt has already expired.")
            proctor.extend(
                a, integer(request.data["extra_minutes"], 1, 1440, "Extra minutes"),
                now, individual=True,
            )
        if "grades" in request.data:
            if a.status != "submitted":
                raise ValidationError("Only submitted attempts can be graded.")
            if "grading_revision" in request.data and request.data["grading_revision"] != a.grading_revision:
                return Response({"detail": "Grades changed in another tab. Refresh before saving."}, status=409)
            data = request.data["grades"]
            if not isinstance(data, dict):
                raise ValidationError("Invalid grades.")
            questions = {q["id"]: q for q in a.delivery.version.payload["questions"]}
            for key, value in data.items():
                if key not in questions or not isinstance(value, dict):
                    raise ValidationError("Unknown question grade.")
                score = value.get("score")
                if score is not None and (
                    isinstance(score, bool)
                    or not isinstance(score, (int, float))
                    or not math.isfinite(score)
                    or score < 0
                    or score > questions[key]["points"]
                ):
                    raise ValidationError("Marks must be within the question’s points.")
                a.grades[key] = {
                    "score": score,
                    "feedback": str(value.get("feedback", ""))[:10000],
                }
            a.grading_revision += 1
        a.save()
        audit(user, "attempt.manage", a.pk)
    return Response(access.attempt_data(user, a, attempt_data(a, True)))


def csv_safe(value):
    value = str(value)
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


@api_view(["GET"])
def export(request, code):
    d = access.delivery_for(teacher(request), code, "export_reports")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Attempt",
            "First name",
            "Last name",
            "Username",
            "Status",
            "Score",
            "Total",
            "Grading complete",
            "Submitted at",
        ]
    )
    for a in d.attempts.select_related("student", "delivery__version"):
        row = attempt_data(a, True)
        writer.writerow(
            [
                csv_safe(value)
                for value in [
                    a.pk,
                    a.first_name,
                    a.last_name,
                    a.student.username if a.student else "",
                    a.status,
                    row["score"],
                    row["total"],
                    row["grading_complete"],
                    a.submitted_at or "",
                ]
            ]
        )
    audit(request.user, "results.export", d.pk)
    response = HttpResponse(output.getvalue(), content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="exatest-results.csv"'
    return response


@api_view(["POST"])
def upload(request, pk):
    user = teacher(request)
    obj = test_for(user, pk, edit=True)
    file = request.FILES.get("file")
    if not file or file.size > 10 * 1024 * 1024:
        raise ValidationError("Choose an image smaller than 10 MB.")
    from PIL import Image, UnidentifiedImageError
    from django.core.files.base import ContentFile

    try:
        image = Image.open(file)
        if (
            image.format not in ("PNG", "JPEG", "WEBP")
            or image.width * image.height > 25000000
        ):
            raise ValueError()
        image.load()
        image = image.convert("RGB")
        stream = io.BytesIO()
        image.save(stream, format="JPEG", quality=88)
    except (UnidentifiedImageError, ValueError, OSError, Image.DecompressionBombError):
        raise ValidationError("Use a PNG, JPEG or WebP image of at most 25 megapixels.")
    media = Media.objects.create(test=obj)
    media.file.save(f"{media.pk}.jpg", ContentFile(stream.getvalue()))
    return Response({"url": f"/api/v1/media/{media.pk}"}, status=201)


@api_view(["GET"])
@permission_classes([AllowAny])
def media(request, pk):
    obj = get_object_or_404(Media, pk=pk)
    allowed = False
    if request.user.is_authenticated:
        allowed = (
            "view" in access.permissions(request.user, obj.test)
        )
    if not allowed and request.user.is_authenticated:
        for delivery in Delivery.objects.filter(Q(owner=request.user) | Q(pk__in=access.visible_ids(request.user, "deliveries"))).select_related("version"):
            if "view_work" in access.permissions(request.user, delivery) and f"/api/v1/media/{obj.pk}" in asset_urls(delivery.version.payload["questions"]):
                allowed = True
                break
    if not allowed:
        ids = list(request.session.get("exam_attempts", {}).keys())
        attempts = Attempt.objects.filter(
            pk__in=ids, session_key=request.session.session_key
        ).select_related("delivery__version")
        for a in attempts:
            if (
                proctor.state(a) == "running" and not a.blocked and (a.deadline is None or a.deadline > timezone.now())
            ) or (a.status == "submitted" and a.delivery.released and not a.results_withheld):
                if f"/api/v1/media/{obj.pk}" in asset_urls([public_question(q) for q in a.delivery.version.payload["questions"]]):
                    allowed = True
                    break
    if not allowed:
        raise PermissionDenied()
    return FileResponse(obj.file.open("rb"), content_type="image/jpeg")


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return Response({"status": "ok"})


@api_view(["POST"])
@permission_classes([AllowAny])
def student_results(request, code):
    d = get_object_or_404(Delivery, pk=code)
    student = Student.objects.filter(
        username=str(request.data.get("username", "")).strip().lower(), active=True
    ).first()
    if not student or not check_password(
        request.data.get("password", ""), student.password
    ):
        raise PermissionDenied("Invalid student credentials.")
    a = (
        d.attempts.filter(student=student, status="submitted")
        .order_by("-submitted_at")
        .first()
    )
    if not a:
        raise ValidationError("No submitted attempt was found for this account.")
    bind_session(request, a)
    return Response(attempt_data(a))


def student_assistance(attempt, data, now):
    action = data.get("action")
    if action == "hand":
        raised = data.get("raised")
        if type(raised) is not bool:
            raise ValidationError("Choose whether to raise your hand.")
        if raised != (attempt.hand_raised_at is not None):
            attempt.hand_raised_at = now if raised else None
            attempt.save(update_fields=["hand_raised_at"])
            return True
    elif action == "message":
        return proctor.remember(
            attempt.delivery, attempt, identifier(data.get("request_id")),
            "student_message", {"text": text(data.get("text"), "Message", 1000)},
        )
    else:
        raise ValidationError("Unknown assistance action.")


@api_view(["GET", "POST"])
def proctor_controls(request, code):
    user = teacher(request)
    if request.method == "GET":
        d = access.delivery_for(user, code)
        attempt_id = request.query_params.get("attempt")
        selected = get_object_or_404(d.attempts, pk=identifier(attempt_id)) if attempt_id else None
        now = timezone.now()
        return Response({
            "closed": d.closed,
            "class_paused": d.class_paused_at is not None,
            "unified_started_at": d.unified_started_at,
            "server_time": now,
            "attempts": [
                {
                    "id": a.pk, "first_name": a.first_name, "last_name": a.last_name,
                    "username": a.student.username if a.student else "",
                    "started_at": a.started_at,
                    "control_revision": a.control_revision,
                    "timing_mode": a.timing_mode,
                    "last_seen": a.last_seen,
                    "answered_count": completed_attempt_count(a),
                    "live_state": proctor.state(a), "last_contact": a.last_contact,
                    "hand_raised_at": a.hand_raised_at if a.status in proctor.ACTIVE else None,
                    "individually_paused": a.individually_paused, "blocked": a.blocked,
                    "battery_level": a.battery_level, "battery_charging": a.battery_charging, "battery_seen_at": a.battery_seen_at,
                }
                for a in (Attempt.all_objects.filter(delivery=d, deleted_at__isnull=False) if request.query_params.get("trash") == "1" else d.attempts.all()).select_related("student", "delivery__version").prefetch_related("response_assets").order_by("last_name", "started_at")
            ],
            "announcements": proctor.message_page(
                d, after=chat_cursor(request.query_params.get("announcements_after")),
                before=chat_cursor(request.query_params.get("announcements_before")),
            ),
            "conversation": proctor.message_page(
                d, selected, broadcasts=False,
                after=chat_cursor(request.query_params.get("conversation_after")),
                before=chat_cursor(request.query_params.get("conversation_before")),
            ) if selected and "assist_students" in access.permissions(user, d) else {"items": [], "older_before": None},
            "allow_early_submission": d.allow_early_submission or d.timing_mode == "untimed",
            "conversation_attempt": selected.pk if selected else None,
        })

    with transaction.atomic():
        d = access.delivery_for(user, code, lock=True)
        data = request.data
        action = data.get("action")
        if action not in (
            "close_entry", "open_entry", "start", "pause_class", "resume_class",
            "extend_class", "pause_student", "resume_student", "resolve_hand",
            "announce", "teacher_message", "delete_announcement", "submission_policy",
        ):
            raise ValidationError("Unknown proctor action.")
        access.require(user, d, access.PROCTOR[action])
        payload = {}
        target = None
        if action in ("pause_student", "resume_student", "resolve_hand", "teacher_message"):
            target = get_object_or_404(
                d.attempts.select_for_update(), pk=identifier(data.get("attempt_id"))
            )
            target.delivery = d
        if action in ("announce", "teacher_message"):
            payload["text"] = text(data.get("text"), "Message", 1000)
        elif action == "extend_class":
            payload["minutes"] = integer(data.get("minutes"), 1, 1440, "Extra minutes")
        if action == "delete_announcement":
            payload["message_id"] = integer(data.get("message_id"), 1, 2**63-1, "Message")
        if action == "submission_policy":
            if type(data.get("allowed")) is not bool:
                raise ValidationError("Choose whether early submission is allowed.")
            payload["allowed"] = data["allowed"]
        if not proctor.remember(d, target, identifier(data.get("request_id")), action, payload):
            return Response({"ok": True})

        if action == "delete_announcement":
            message = get_object_or_404(
                proctor.ProctorEvent.objects.select_for_update(),
                delivery=d, pk=payload["message_id"], kind="announce",
            )
            message.deleted_at = timezone.now()
            message.save(update_fields=["deleted_at"])
        elif action == "submission_policy":
            d.allow_early_submission = payload["allowed"]
            d.save(update_fields=["allow_early_submission"])
        elif action in ("close_entry", "open_entry"):
            d.closed = action == "close_entry"
            d.save(update_fields=["closed"])
        elif action in ("start", "pause_class", "resume_class", "extend_class"):
            attempts = list(
                d.attempts.filter(status__in=proctor.ACTIVE)
                .select_for_update().order_by("pk")
            )
            update_class(d, action, attempts, payload)
        elif target:
            now = timezone.now()
            proctor.expire(target, now)
            if action == "resolve_hand":
                target.hand_raised_at = None
                target.save(update_fields=["hand_raised_at"])
            elif action in ("pause_student", "resume_student"):
                if target.status != "running":
                    raise ValidationError("Only in-progress attempts can be paused or resumed.")
                target.individually_paused = action == "pause_student"
                proctor.transition(target, target.individually_paused or d.class_paused_at is not None, now)
                target.save()
            elif target.status not in proctor.ACTIVE:
                raise ValidationError("This student’s attempt has ended.")
        audit(user, f"proctor.{action}", target.pk if target else d.pk)
    return Response({"ok": True})


def update_class(delivery, action, attempts, payload):
    now = timezone.now()
    for attempt in attempts:
        attempt.delivery = delivery
        proctor.expire(attempt, now)

    if action == "start":
        if delivery.start_mode != "unified":
            raise ValidationError("This delivery uses Independent start.")
        if delivery.unified_started_at:
            return
        if (delivery.opens_at and now < delivery.opens_at) or (
            delivery.closes_at and now >= delivery.closes_at
        ) or not seb.is_ready(delivery):
            raise ValidationError("The delivery must be open and ready to start.")
        delivery.unified_started_at = now
        delivery.shared_deadline = now + timedelta(minutes=delivery.duration_minutes) if delivery.timing_mode != "untimed" else None
        delivery.closed = True
    elif action == "pause_class":
        if delivery.start_mode == "unified" and not delivery.unified_started_at:
            raise ValidationError("Start the exam before pausing it.")
        if delivery.class_paused_at:
            return
        delivery.class_paused_at = now
    elif action == "resume_class":
        if not delivery.class_paused_at:
            return
        if delivery.shared_deadline and delivery.shared_deadline > delivery.class_paused_at:
            delivery.shared_deadline += now - delivery.class_paused_at
        delivery.class_paused_at = None
    else:
        if not any(a.status == "running" and a.timing_mode != "untimed" for a in attempts):
            raise ValidationError("There are no timed in-progress attempts to extend.")
        if delivery.shared_deadline and delivery.shared_deadline > (delivery.class_paused_at or now):
            delivery.shared_deadline += timedelta(minutes=payload["minutes"])

    delivery.save(update_fields=["unified_started_at", "shared_deadline", "class_paused_at", "closed"])
    changed = []
    for attempt in attempts:
        if attempt.status == "waiting" and action in ("start", "resume_class"):
            proctor.activate(attempt, now)
            proctor.expire(attempt, now)
            if attempt.status == "submitted":
                continue
        elif attempt.status == "running":
            if action == "extend_class":
                if attempt.timing_mode == "untimed":
                    continue
                proctor.extend(attempt, payload["minutes"], now)
            else:
                proctor.transition(
                    attempt, attempt.individually_paused or delivery.class_paused_at is not None, now
                )
        else:
            continue
        changed.append(attempt)
    Attempt.objects.bulk_update(changed, [
        "status", "started_at", "deadline", "hard_close_at", "paused_time", "paused_at", "control_revision",
    ], batch_size=100)


def chat_cursor(value):
    return None if value in (None, "") else integer(value, 0, 2**63 - 1, "Message cursor")


@api_view(["POST"])
@permission_classes([AllowAny])
def recovery_action(request, pk, action):
    with transaction.atomic():
        attempt = get_object_or_404(
            Attempt.objects.select_for_update(of=("self",)).select_related("delivery"), pk=pk
        )
        owner = "recovery" in access.permissions(request.user, attempt.delivery)
        bound = (
            request.session.get("exam_attempts", {}).get(str(pk))
            and attempt.session_key == request.session.session_key
        )
        if not owner and not (bound and attempt.status in ("submitted", "saved")):
            raise PermissionDenied("Recovery details are available after submission or from your teacher.")
        if action == "code":
            if owner:
                audit(request.user, "recovery.view", pk)
            return Response({"recovery_code": recovery.code(attempt), "resume_code": lifecycle.numeric_code(attempt) if attempt.status == "saved" else None})
        if action == "email":
            if not bound or attempt.status != "submitted":
                raise PermissionDenied("Submit this attempt before emailing the code.")
            address = text(request.data.get("email"), "Email address", 254)
            try:
                validate_email(address)
            except Exception:
                raise ValidationError("Enter a valid email address.")
            # Rate limits are per attempt even after repeated browser sessions.
            cutoff = timezone.now() - timedelta(minutes=10)
            if AuditEvent.objects.filter(
                action="recovery.email", resource=str(pk), created_at__gte=cutoff
            ).count() >= 3:
                raise ValidationError("Please wait before sending another recovery email.")
            try:
                send_mail(
                    f"Your recovery code for {attempt.delivery.title}",
                    f"Your recovery code is {recovery.code(attempt)}\n"
                    f"View your results at {settings.PUBLIC_ORIGIN}/results/{attempt.delivery_id}",
                    settings.DEFAULT_FROM_EMAIL, [address], fail_silently=False,
                )
            except Exception:
                return Response({"detail": "Email could not be sent. Please try again later."}, status=503)
            AuditEvent.objects.create(action="recovery.email", resource=str(pk))
            return Response({"sent": True})
        if action != "qr":
            raise NotFound()
        import base64
        import qrcode
        import qrcode.image.svg
        ticket = secrets.token_urlsafe(32)
        expiry = timezone.now() + timedelta(minutes=10)
        RecoveryTicket.objects.create(
            attempt=attempt, digest=hashlib.sha256(ticket.encode()).hexdigest(), expires_at=expiry,
        )
        url = f"{settings.PUBLIC_ORIGIN}/join/{attempt.delivery_id}#recovery_ticket={ticket}"
        image = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage)
        stream = io.BytesIO()
        image.save(stream)
        if owner:
            audit(request.user, "recovery.qr", pk)
        return Response({
            "url": url, "expires_at": expiry,
            "image": "data:image/svg+xml;base64," + base64.b64encode(stream.getvalue()).decode(),
        })


@api_view(["POST"])
@permission_classes([AllowAny])
def redeem_ticket(request, code):
    value = text(request.data.get("ticket"), "Recovery ticket", 128)
    with transaction.atomic():
        ticket = get_object_or_404(
            RecoveryTicket.objects.select_for_update(of=("self",)).select_related("attempt__delivery"),
            digest=hashlib.sha256(value.encode()).hexdigest(), attempt__delivery_id=code,
        )
        if ticket.consumed_at or timezone.now() >= ticket.expires_at:
            raise PermissionDenied("This recovery link has expired or was already used. Ask your teacher for a fresh QR.")
        a = Attempt.objects.select_for_update(of=("self",)).select_related("delivery__version").get(pk=ticket.attempt_id)
        proctor.expire(a, timezone.now())
        if request.data.get("results_only") is True and a.status != "submitted":
            raise PermissionDenied("This attempt is in progress. Open the exam entry link to rejoin.")
        if a.deleted_at:
            raise PermissionDenied("This attempt is unavailable.")
        if a.status in lifecycle.NONTERMINAL:
            seb.verify(request, a.delivery)
            if a.blocked:
                raise PermissionDenied("Ask your proctor to unlock this attempt before recovering.")
        bind_session(request, a)
        ticket.consumed_at = timezone.now()
        ticket.save(update_fields=["consumed_at"])
        return Response(attempt_data(a))
