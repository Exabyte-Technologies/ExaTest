"""In-app notifications only. Payloads never contain work, messages or credentials."""

from datetime import timedelta
from django.http import Http404
from django.core.exceptions import ValidationError as ModelValidationError
from rest_framework.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from .models import Notification, Teacher, AccessGrant, Attempt, Delivery
from . import access


def put(
    user,
    key,
    kind,
    title,
    body,
    resource_kind="",
    resource="",
    invitation=None,
    required_permission="",
    force=False,
):
    fields = dict(
        kind=kind,
        title=title[:220],
        body=body[:600],
        resource_kind=resource_kind,
        resource=str(resource),
        invitation=invitation,
        required_permission=required_permission,
    )
    with transaction.atomic():
        row, created = Notification.objects.get_or_create(
            recipient=user, key=key, defaults=fields
        )
        if not created and (
            force or any(getattr(row, k) != v for k, v in fields.items())
        ):
            for key, value in fields.items():
                setattr(row, key, value)
            row.read_at = row.archived_at = None
            row.save()
    return row


def recipients(delivery, permission):
    ids = set(
        AccessGrant.objects.filter(
            kind="deliveries", resource=str(delivery.pk), active=True
        ).values_list("recipient_id", flat=True)
    )
    ids.add(delivery.owner_id)
    return [
        user
        for user in Teacher.objects.filter(pk__in=ids, verified=True)
        if permission in access.permissions(user, delivery)
    ]


def exam_event(attempt, key, title, body, permission="receive_alerts", force=False):
    for user in recipients(attempt.delivery, permission):
        put(
            user,
            f"exam:{attempt.pk}:{key}",
            "exam",
            title,
            body,
            "deliveries",
            str(attempt.delivery_id),
            required_permission=permission,
            force=force,
        )


def battery(attempt, value, now):
    if attempt.status not in ("waiting", "running") or not isinstance(value, dict):
        return
    level, charging = value.get("level"), value.get("charging")
    if level is not None and (type(level) is not int or not 0 <= level <= 100):
        return
    if charging is not None and type(charging) is not bool:
        return
    if (level is None) != (charging is None):
        return
    severity = (
        2
        if level is not None and not charging and level <= 10
        else 1 if level is not None and not charging and level <= 20 else 0
    )
    if charging or (level is not None and level > 25):
        attempt.battery_warning = 0
    if severity > attempt.battery_warning:
        attempt.battery_warning = severity
        exam_event(
            attempt,
            "battery",
            "Critical student battery" if severity == 2 else "Low student battery",
            f"{attempt.first_name} {attempt.last_name} reports {level}% battery while discharging. Check their power connection.",
            force=True,
        )
    attempt.battery_level, attempt.battery_charging, attempt.battery_seen_at = (
        level,
        charging,
        now,
    )
    attempt.save(
        update_fields=[
            "battery_level",
            "battery_charging",
            "battery_seen_at",
            "battery_warning",
        ]
    )


def help_event(attempt):
    exam_event(
        attempt,
        "help",
        "A student needs assistance",
        f"{attempt.first_name} {attempt.last_name} requested help in {attempt.delivery.title}. Open student assistance.",
        "assist_students",
        force=True,
    )


def visible_rows(user, archived=False):
    cache = {}
    rows = (
        Notification.objects.filter(recipient=user)
        .select_related("invitation__grant", "invitation__grantor")
        .order_by("-updated_at", "-pk")
    )
    if not archived:
        rows = rows.filter(archived_at__isnull=True)
    for row in rows:
        if row.required_permission:
            key = (row.resource_kind, row.resource)
            if key not in cache:
                try:
                    cache[key] = access.permissions(user, access.resource(*key))
                except (Http404, ValidationError, ModelValidationError):
                    cache[key] = set()
            if row.required_permission not in cache[key]:
                continue
        yield row


def scan():
    """Called at most every 30 seconds by the existing expiry worker."""
    now = timezone.now()
    for a in Attempt.objects.filter(
        status__in=["running", "saved"], deleted_at__isnull=True
    ).select_related("delivery__owner", "delivery__version"):
        if (
            a.status == "running"
            and not a.paused_at
            and a.last_contact
            and now - a.last_contact > timedelta(minutes=2)
        ):
            exam_event(
                a,
                "offline",
                "Student connection needs attention",
                f"{a.first_name} {a.last_name} has not contacted the server for over two minutes.",
            )
        if a.status == "saved" and a.saved_at and not a.checkpoint_confirmed:
            exam_event(
                a,
                "checkpoint",
                "Unconfirmed saved work",
                f"{a.first_name} {a.last_name}'s final save checkpoint was not confirmed. Check their device before continuing.",
            )
    for d in Delivery.objects.select_related("owner", "version"):
        rows = d.attempts.filter(deleted_at__isnull=True).exclude(status="not_started")
        total = rows.count()
        submitted = rows.filter(status="submitted")
        count = submitted.count()
        if not count:
            continue
        question_ids = [q["id"] for q in d.version.payload["questions"]]
        ungraded = sum(
            any(a.grades.get(key, {}).get("score") is None for key in question_ids)
            for a in submitted.only("id", "grades")
        )
        for user in recipients(d, "grade_work"):
            put(
                user,
                f"milestone:{d.pk}",
                "grading",
                "Grading progress",
                f"{d.title}: {count} of {total} attempts submitted; {ungraded} submissions need grading.",
                "deliveries",
                str(d.pk),
                required_permission="grade_work",
            )
        if count == total:
            for user in recipients(d, "receive_alerts"):
                put(
                    user,
                    f"submitted:{d.pk}",
                    "milestone",
                    "All current attempts submitted",
                    f"All {count} current attempts in {d.title} are submitted.",
                    "deliveries",
                    str(d.pk),
                    required_permission="receive_alerts",
                )
