"""Owner attempt management and short-code recovery endpoints."""
from datetime import timedelta
import hashlib
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.response import Response
from .models import Attempt, AttemptCommand, AuditEvent, Delivery, RateBucket
from . import lifecycle, proctor, seb, access
from .views import teacher, identifier, attempt_data, audit, bind_session


@api_view(["GET"])
def information(request, pk):
    a = get_object_or_404(Attempt.all_objects.select_related("student", "delivery__version"), pk=pk)
    user = teacher(request)
    access.delivery_for(user, a.delivery_id)
    data = attempt_data(a, True)
    data["deleted_at"] = a.deleted_at
    data["activity"] = list(AuditEvent.objects.filter(Q(resource=str(pk)) | Q(resource=str(a.delivery_id), action__startswith="proctor.")).order_by("-created_at").values("action", "created_at")[:50])
    return Response(access.attempt_data(user, a, data))


@api_view(["POST"])
def commands(request, code):
    user = teacher(request)
    data = request.data
    ids = data.get("attempt_ids")
    if not isinstance(ids, list) or not 1 <= len(ids) <= 200:
        raise ValidationError("Choose from 1 to 200 attempts.")
    ids = sorted(set(str(identifier(value)) for value in ids))
    request_id = identifier(data.get("request_id"))
    action = data.get("action")
    if action not in ("add_time", "remove_time", "pause", "resume", "force_submit", "save_later", "release_saved", "revoke_release", "replace_code", "set_untimed", "set_timed", "unblock", "retake", "trash", "restore", "reopen", "release_result"):
        raise ValidationError("Unknown student action.")
    params = data.get("params", {})
    if not isinstance(params, dict) or set(params) - {"minutes", "available_at", "untimed"}:
        raise ValidationError("Invalid action options.")
    if not isinstance(data.get("expected", {}), dict):
        raise ValidationError("Expected revisions must be an object.")
    payload = {"action": action, "attempt_ids": ids, "params": params, "expected": data.get("expected", {})}
    parsed = dict(params)
    if params.get("available_at"):
        try:
            value = parse_datetime(params["available_at"]) if isinstance(params["available_at"], str) else None
        except ValueError:
            value = None
        if not value or timezone.is_naive(value):
            raise ValidationError("Resume schedule must include a timezone.")
        parsed["available_at"] = value
    with transaction.atomic():
        delivery = access.delivery_for(user, code, access.COMMANDS[action], lock=True)
        previous = AttemptCommand.objects.filter(delivery=delivery, request_id=request_id).first()
        if previous:
            if previous.payload != payload:
                raise ValidationError("This request ID was already used for a different command.")
            return Response(previous.result)
        attempts = list(Attempt.all_objects.select_for_update(of=("self",)).select_related("delivery__version", "student").filter(delivery=delivery, pk__in=ids).order_by("pk"))
        if len(attempts) != len(ids):
            raise PermissionDenied("Every selected attempt must belong to this delivery.")
        now = timezone.now()
        for a in attempts:
            a.delivery = delivery
            if not a.deleted_at:
                proctor.expire(a, now)
        if any(type(payload["expected"].get(str(a.pk))) is not int or payload["expected"].get(str(a.pk)) != a.control_revision for a in attempts):
            return Response({"detail": "Student controls changed. Refresh the dialog and confirm again."}, status=409)
        outcomes = []
        for a in attempts:
            reason = lifecycle.operate(a, action, parsed, now)
            outcomes.append({"id": str(a.pk), "applied": reason is None, "detail": reason or "Updated."})
            if not reason:
                audit(user, "attempt." + action, a.pk)
        result = {"outcomes": outcomes}
        AttemptCommand.objects.create(delivery=delivery, request_id=request_id, payload=payload, result=result)
    return Response(result)


def code_budget(request, delivery_id, failed=False):
    if not request.session.session_key:
        request.session.create()
    ip = request.headers.get("X-Real-IP", request.META.get("REMOTE_ADDR", "unknown")) if settings.TRUST_PROXY else request.META.get("REMOTE_ADDR", "unknown")
    identities = [("session:" + request.session.session_key, 5, 60), ("ip:" + ip, 30, 300)]
    now = timezone.now()
    with transaction.atomic():
        for identity, limit, seconds in sorted(identities):
            key = hashlib.sha256(f"numeric:{delivery_id}:{identity}".encode()).hexdigest()
            row, _ = RateBucket.objects.get_or_create(key=key, defaults={"started_at": now})
            row = RateBucket.objects.select_for_update().get(pk=key)
            if now - row.started_at >= timedelta(seconds=seconds):
                row.started_at, row.count = now, 0
            if row.count >= limit:
                raise PermissionDenied("Too many code attempts. Wait before trying again or use your recovery code.")
            if failed:
                row.count += 1
            row.save()


@api_view(["POST"])
@permission_classes([AllowAny])
def resume_code(request, code):
    delivery = get_object_or_404(Delivery, pk=code)
    code_budget(request, code)
    value = request.data.get("code")
    if not isinstance(value, str) or len(value) != 6 or not value.isascii() or not value.isdigit():
        code_budget(request, code, failed=True)
        raise ValidationError("Enter the six-digit resume code.")
    digests = [lifecycle.numeric_digest(code, value, key) for key in [settings.SECRET_KEY, *getattr(settings, "SECRET_KEY_FALLBACKS", [])]]
    now = timezone.now()
    with transaction.atomic():
        a = Attempt.objects.select_for_update(of=("self",)).select_related("delivery__version").filter(delivery=delivery, resume_digest__in=digests, status="saved", resume_released=True, resume_available_at__lte=now, resume_expires_at__gt=now).first()
        if a:
            lifecycle.resume_allowed(a, now)
            seb.verify(request, delivery)
            bind_session(request, a)
            return Response(attempt_data(a))
    code_budget(request, code, failed=True)
    raise PermissionDenied("This code is unavailable or expired. Ask your teacher for help.")
