from datetime import timedelta

from django.db.models import Q, Max
from rest_framework.exceptions import ValidationError

from .domain import finish
from .models import ProctorEvent


ACTIVE = ("waiting", "running")
ZERO = timedelta()
MESSAGE_KINDS = ("announce", "teacher_message", "student_message")


def expire(attempt, now):
    if attempt.status == "saving":
        from .lifecycle import settle_checkpoint
        if attempt.checkpoint_due_at and now >= attempt.checkpoint_due_at:
            settle_checkpoint(attempt, now, confirmed=False)
        return
    if attempt.status not in ACTIVE or attempt.deadline is None or now < attempt.deadline:
        return
    if attempt.status == "running":
        finish(attempt)
    else:
        attempt.status = "not_started"
        attempt.save(update_fields=["status"])


def capped(deadline, cutoff):
    return min(deadline, cutoff) if cutoff else deadline


def hard_close(attempt):
    # Older courses did not store the closing cap separately. Preserve a
    # deadline already extended beyond the scheduled cutoff.
    if attempt.hard_close_at is None and attempt.delivery.closes_at:
        attempt.hard_close_at = max(
            x for x in (attempt.delivery.closes_at, attempt.deadline) if x
        )
    return attempt.hard_close_at


def activate(attempt, now):
    delivery = attempt.delivery
    if delivery.start_mode == "unified":
        base = delivery.shared_deadline
        if base is None:
            if delivery.timing_mode != "untimed" or not delivery.unified_started_at:
                return
            base = now
    else:
        base = now + timedelta(minutes=delivery.duration_minutes)
    attempt.deadline = (attempt.hard_close_at if attempt.timing_mode == "untimed" else capped(now + attempt.saved_remaining, attempt.hard_close_at) if attempt.saved_remaining is not None else capped(
        base + timedelta(minutes=attempt.accommodation_minutes), attempt.hard_close_at
    ))
    attempt.status = "running"
    attempt.started_at = now
    attempt.control_revision += 1


def transition(attempt, paused, now):
    if attempt.status != "running" or paused == (state(attempt) == "paused"):
        return
    cutoff = hard_close(attempt)
    if paused:
        attempt.paused_at = now
        attempt.paused_time = max(ZERO, attempt.deadline - now) if attempt.timing_mode != "untimed" and attempt.deadline else None
        attempt.deadline = cutoff
    else:
        attempt.deadline = capped(now + (attempt.paused_time or ZERO), cutoff) if attempt.timing_mode != "untimed" else cutoff
        attempt.paused_time = None
        attempt.paused_at = None
    attempt.control_revision += 1


def extend(attempt, minutes, now, individual=False):
    if attempt.timing_mode == "untimed":
        raise ValidationError("Assign a timed duration before changing remaining minutes.")
    increment = timedelta(minutes=minutes)
    cutoff = hard_close(attempt)
    if individual and cutoff:
        cutoff += increment
        attempt.hard_close_at = cutoff
    if attempt.paused_time is not None:
        extended = attempt.paused_time + increment
        if cutoff:
            extended = min(extended, max(attempt.paused_time, cutoff - now))
        attempt.paused_time = extended
        attempt.deadline = cutoff
    else:
        attempt.deadline = capped(attempt.deadline + increment, cutoff)


def state(attempt):
    if attempt.status == "running" and (attempt.paused_at is not None or attempt.paused_time is not None):
        return "paused"
    return attempt.status


def live_state(attempt, now):
    return {
        "allow_early_submission": attempt.delivery.allow_early_submission or attempt.timing_mode == "untimed",
        "timing_mode": attempt.timing_mode,
        "timer_warning_minutes": attempt.delivery.timer_warning_minutes,
        "saved_at": attempt.saved_at,
        "checkpoint_due_at": attempt.checkpoint_due_at,
        "checkpoint_confirmed": attempt.checkpoint_confirmed,
        "resume_released": attempt.resume_released,
        "resume_available_at": attempt.resume_available_at,
        "resume_expires_at": attempt.resume_expires_at,
        "status": attempt.status,
        "live_state": state(attempt),
        "control_revision": attempt.control_revision,
        "deadline": attempt.deadline,
        "remaining_seconds": (
            attempt.saved_remaining.total_seconds() if attempt.status in ("saved", "saving") and attempt.saved_remaining is not None else
            attempt.paused_time.total_seconds() if attempt.paused_time is not None else None
        ),
        "server_time": now,
        "blocked": attempt.blocked,
        "hand_raised_at": attempt.hand_raised_at,
    }


def remember(delivery, attempt, request_id, kind, payload):
    event, created = ProctorEvent.objects.get_or_create(
        delivery=delivery,
        request_id=request_id,
        defaults={"attempt": attempt, "kind": kind, "payload": payload},
    )
    if not created and (
        event.attempt_id != (attempt.pk if attempt else None)
        or event.kind != kind
        or event.payload != payload
    ):
        raise ValidationError("This request ID was already used for a different action.")
    return created


def message_page(delivery, attempt=None, *, broadcasts=True, after=None, before=None):
    audience = Q(attempt_id=attempt.pk, kind__in=MESSAGE_KINDS[1:]) if attempt else Q(pk__in=[])
    if broadcasts:
        audience |= Q(attempt__isnull=True, kind="announce")
    cursor = ProctorEvent.objects.filter(delivery=delivery).aggregate(value=Max("pk"))["value"] or 0
    rows = ProctorEvent.objects.filter(audience, delivery=delivery, pk__lte=cursor)
    if after is not None and before is None:
        # Page through changes in event order, including deletion events. Advancing
        # only to the last examined event prevents bursts from skipping messages.
        changes = ProctorEvent.objects.filter(
            audience | (Q(kind="delete_announcement") if broadcasts else Q(pk__in=[])),
            delivery=delivery, pk__gt=after, pk__lte=cursor,
        ).order_by("pk")
        changes = list(changes[:51])
        if len(changes) > 50:
            cursor = changes[49].pk
        changes = changes[:50]
        ids = [event.payload["message_id"] if event.kind == "delete_announcement" else event.pk
               for event in changes]
        rows = list(rows.filter(pk__in=ids).order_by("-pk"))
        more = False
    else:
        if before is not None:
            rows = rows.filter(pk__lt=before)
        rows = list(rows.order_by("-id")[:51])
        more = len(rows) > 50
        rows = rows[:50]
    return {
        "items": [
            {"id": row.pk, "kind": row.kind, "text": "" if row.deleted_at else row.payload["text"],
             "deleted": row.deleted_at is not None, "created_at": row.created_at}
            for row in reversed(rows)
        ],
        "older_before": rows[-1].pk if more else None,
        "cursor": cursor,
    }


def messages(delivery, attempt=None, *, broadcasts=True):
    return message_page(delivery, attempt, broadcasts=broadcasts)["items"]
