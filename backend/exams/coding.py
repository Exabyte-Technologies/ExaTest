"""Server-only Judge0 adapter. Student programs never execute in Django."""

import base64
import hashlib
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from config.runner_credentials import runner_token
from django.core.cache import cache
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import proctor
from .domain import validate_questions
from .models import CodeRun, RateBucket
from .question_system import need, text, uid
from .response_assets import bound_attempt, question

DISABLED_MESSAGE = "Code execution is disabled on this server. You can still write and submit code for teacher marking."


def runner_request(path, payload=None, timeout=10):
    need(settings.CODE_RUNNER_ENABLED, DISABLED_MESSAGE)
    url = settings.CODE_RUNNER_URL
    parsed = urlsplit(url)
    need(
        parsed.scheme in ("http", "https")
        and parsed.hostname
        and not parsed.query
        and not parsed.fragment,
        "The installation's code runner is not configured.",
    )
    headers = {"Content-Type": "application/json"}
    try:
        token = runner_token(
            {
                "CODE_RUNNER_TOKEN": settings.CODE_RUNNER_TOKEN,
                "CODE_RUNNER_TOKEN_FILE": settings.CODE_RUNNER_TOKEN_FILE,
            }
        )
    except ImproperlyConfigured:
        raise ValidationError(
            "Code execution is not ready on this server. Your source is still saved."
        ) from None
    if token:
        headers["X-Auth-Token"] = token
    request = Request(
        url + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=headers,
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
            need(
                len(raw) <= 2 * 1024 * 1024, "The code runner returned too much output."
            )
            return json.loads(raw)
    except (HTTPError, URLError, TimeoutError, ValueError, OSError):
        raise ValidationError(
            "The isolated code runner is unavailable. Your code is still saved; try Run again later."
        )


def language_catalog(refresh=False):
    identity = hashlib.sha256(
        (
            settings.CODE_RUNNER_URL
            + settings.CODE_RUNNER_LANGUAGES
            + settings.CODE_RUNNER_TOKEN
            + settings.CODE_RUNNER_TOKEN_FILE
            + str(settings.CODE_RUNNER_ENABLED)
        ).encode()
    ).hexdigest()
    key = "coding-catalog:" + identity
    result = None if refresh else cache.get(key)
    if result is None:
        raw = (
            runner_request("/languages")
            if settings.CODE_RUNNER_ENABLED
            else json.loads(
                (
                    Path(__file__).parent / "fixtures" / "runner_editor_languages.json"
                ).read_text()
            )
        )
        need(
            isinstance(raw, list),
            "The code runner returned an invalid language catalog.",
        )
        configured = [
            v.strip() for v in settings.CODE_RUNNER_LANGUAGES.split(",") if v.strip()
        ]
        need(
            all(v.isdigit() for v in configured),
            "The installation's runtime allowlist is invalid.",
        )
        allowed = {int(v) for v in configured}
        result = []
        for language in raw:
            if (
                not isinstance(language, dict)
                or type(language.get("id")) is not int
                or not isinstance(language.get("name"), str)
            ):
                continue
            name = language["name"]
            if (
                language["id"] == 89
                or "multi-file" in name.lower()
                or "plain text" in name.lower()
                or allowed
                and language["id"] not in allowed
            ):
                continue
            version = re.search(r"\((.*)\)\s*$", name)
            result.append(
                {
                    "id": language["id"],
                    "name": name[: version.start()].strip() if version else name,
                    "version": version[1] if version else "installed",
                }
            )
        cache.set(key, result, 60)
    return result


def require_runtime(language):
    if not settings.CODE_RUNNER_ENABLED:
        return
    installed = next(
        (l for l in language_catalog() if l["id"] == language.get("id")), None
    )
    need(
        installed is not None and installed == language,
        "The chosen runtime is unavailable or changed version. Select an installed runtime before delivering this question.",
    )


@api_view(["GET"])
def languages(request):
    from .views import teacher

    teacher(request)
    try:
        result = language_catalog()
        return Response(
            {
                "languages": result,
                "ready": settings.CODE_RUNNER_ENABLED,
                "execution_enabled": settings.CODE_RUNNER_ENABLED,
                **(
                    {"detail": DISABLED_MESSAGE}
                    if not settings.CODE_RUNNER_ENABLED
                    else {}
                ),
            }
        )
    except ValidationError as error:
        detail = error.detail
        message = (
            " ".join(str(item) for item in detail)
            if isinstance(detail, list)
            else str(detail)
        )
        return Response({"languages": [], "ready": False, "detail": message})


def rate_limit(identity):
    now = timezone.now()
    bucket, _ = RateBucket.objects.get_or_create(
        key="code-run:" + identity, defaults={"started_at": now}
    )
    bucket = RateBucket.objects.select_for_update().get(pk=bucket.pk)
    if bucket.started_at <= now - timezone.timedelta(minutes=1):
        bucket.started_at, bucket.count = now, 0
    need(
        bucket.count < 10,
        "You can run code ten times per minute. Wait a moment before trying again.",
    )
    bucket.count += 1
    bucket.save()


def create_run(q, source, stdin, *, attempt=None, teacher=None):
    need(settings.CODE_RUNNER_ENABLED, DISABLED_MESSAGE)
    need(q and q["type"] == "coding", "Choose a coding question.")
    source = text(source, 100000)
    need(source.strip(), "Enter some code before running.")
    stdin = text(stdin, 16000)
    language = q["config"].get("language", {})
    require_runtime(language)
    owner = {"attempt": attempt} if attempt else {"teacher": teacher}
    CodeRun.objects.filter(
        **owner,
        state__in=("queued", "running"),
        created_at__lt=timezone.now() - timezone.timedelta(minutes=3),
    ).update(
        state="failed",
        result={"detail": "This run timed out. Check the code worker before retrying."},
    )
    need(
        not CodeRun.objects.filter(**owner, state__in=("queued", "running")).exists(),
        "Wait for your current run to finish.",
    )
    need(
        CodeRun.objects.filter(state__in=("queued", "running")).count() < 100,
        "The code runner queue is full. Try again shortly.",
    )
    rate_limit(str(attempt.pk) if attempt else "teacher:" + str(teacher.pk))
    return CodeRun.objects.create(
        **owner,
        question_id=q["id"],
        control_revision=attempt.control_revision if attempt else 0,
        source_hash=hashlib.sha256(source.encode()).hexdigest(),
        source=source,
        stdin=stdin,
        language=language,
    )


def run_data(run):
    return {
        "id": str(run.pk),
        "state": run.state,
        "source_hash": run.source_hash,
        "language": run.language,
        **run.result,
    }


@api_view(["POST"])
@permission_classes([AllowAny])
def student_run(request, pk):
    with transaction.atomic():
        a = bound_attempt(request, pk, writable=True, lock=True)
        q = question(a, uid(request.data.get("question_id")))
        run = create_run(
            q, request.data.get("source", ""), request.data.get("stdin", ""), attempt=a
        )
        return Response(run_data(run), status=202)


@api_view(["POST"])
def teacher_run(request, pk):
    from .views import teacher, test_for

    user = teacher(request)
    test_for(user, pk, edit=True)
    q = request.data.get("question")
    validate_questions([q], publish=True)
    with transaction.atomic():
        # A teacher may run an unsaved coding draft, but can never set runner
        # URLs, compiler flags, callbacks, mounts or resource limits.
        from .models import Teacher

        Teacher.objects.select_for_update().get(pk=user.pk)
        run = create_run(
            q,
            request.data.get("source", ""),
            request.data.get("stdin", ""),
            teacher=user,
        )
        return Response(run_data(run), status=202)


@api_view(["GET"])
@permission_classes([AllowAny])
def run_status(request, pk):
    run = get_object_or_404(
        CodeRun.objects.select_related("attempt__delivery__version"), pk=pk
    )
    if run.attempt_id:
        a = bound_attempt(request, run.attempt_id)
        if (
            proctor.state(a) != "running"
            or a.control_revision != run.control_revision
            or (a.deadline and a.deadline <= timezone.now())
        ):
            return Response(
                {
                    "id": str(run.pk),
                    "state": "invalidated",
                    "detail": "The exam state changed; this run's output is no longer available.",
                }
            )
    elif not request.user.is_authenticated or request.user.pk != run.teacher_id:
        raise PermissionDenied()
    if not settings.CODE_RUNNER_ENABLED:
        return Response(
            {"id": str(run.pk), "state": "disabled", "detail": DISABLED_MESSAGE}
        )
    if run.state in (
        "queued",
        "running",
    ) and run.created_at < timezone.now() - timezone.timedelta(minutes=3):
        run.state, run.result = "failed", {
            "detail": "This run timed out. Your source is retained; ask the teacher to check the code worker."
        }
        run.save(update_fields=["state", "result", "updated_at"])
    return Response(run_data(run))


def process_run(run):
    need(settings.CODE_RUNNER_ENABLED, DISABLED_MESSAGE)
    if run.attempt_id:
        a = run.attempt
        if (
            a.blocked
            or proctor.state(a) != "running"
            or a.control_revision != run.control_revision
            or (a.deadline and a.deadline <= timezone.now())
        ):
            return {
                "state": "invalidated",
                "detail": "The exam state changed before this run started.",
            }
    require_runtime(run.language)
    encode = lambda value: base64.b64encode(value.encode()).decode()
    payload = {
        "language_id": run.language["id"],
        "source_code": encode(run.source),
        "stdin": encode(run.stdin),
        "cpu_time_limit": 3,
        "cpu_extra_time": 0,
        "wall_time_limit": 10,
        "memory_limit": settings.CODE_RUNNER_MEMORY_KB,
        "stack_limit": 64000,
        "max_processes_and_or_threads": 60,
        "max_file_size": 1024,
        "enable_network": False,
        "number_of_runs": 1,
    }
    submitted = runner_request("/submissions?base64_encoded=true&wait=false", payload)
    token = submitted.get("token", "") if isinstance(submitted, dict) else ""
    need(
        re.fullmatch(r"[0-9a-f-]{36}", token), "The code runner did not accept the job."
    )
    result = {}
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        result = runner_request(
            f"/submissions/{token}?base64_encoded=true&fields=stdout,stderr,compile_output,status,time,memory"
        )
        need(
            isinstance(result, dict) and isinstance(result.get("status"), dict),
            "The code runner returned an invalid result.",
        )
        if result["status"].get("id") not in (1, 2):
            break
        time.sleep(0.5)
    else:
        raise ValidationError(
            "The code runner did not finish within its queue allowance. Try again later."
        )
    decoded = {}
    remaining = 65536
    for name in ("compile_output", "stdout", "stderr"):
        try:
            raw = result.get(name) or ""
            need(isinstance(raw, str), "Invalid encoded runner output.")
            # Judge0's Ruby encoder inserts MIME line breaks, including a final newline.
            value = base64.b64decode(re.sub(r"[\t\r\n ]", "", raw), validate=True)
        except (ValueError, TypeError):
            value = b"Output could not be decoded."
        decoded[name] = value[:remaining].decode("utf-8", errors="replace")
        if len(value) > remaining:
            decoded[name] += "\n[Output truncated at 64 KB]"
        remaining = max(0, remaining - len(value))
    return {
        "state": "finished",
        **decoded,
        "status": result["status"].get("description", "Finished"),
        "time": result.get("time"),
        "memory": result.get("memory"),
    }
