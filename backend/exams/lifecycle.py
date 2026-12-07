"""Attempt transitions shared by owner commands, student checkpoints and expiry."""
import hashlib
import hmac
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError, PermissionDenied
from .models import Attempt, Allowance, SubmissionHistory, RecoveryTicket
from . import proctor
from .domain import finish

NONTERMINAL = ("waiting", "running", "saving", "saved")


def numeric_digest(delivery_id, value, key=None):
    return hmac.new((key or settings.SECRET_KEY).encode(), f"resume-lookup:{delivery_id}:{value}".encode(), hashlib.sha256).hexdigest()


def numeric_code(a):
    for key in [settings.SECRET_KEY, *getattr(settings, "SECRET_KEY_FALLBACKS", [])]:
        digest = hmac.new(key.encode(), f"resume-code:{a.pk}:{a.resume_generation}".encode(), hashlib.sha256).digest()
        value = f"{int.from_bytes(digest, 'big') % 1000000:06d}"
        if hmac.compare_digest(numeric_digest(a.delivery_id, value, key), a.resume_digest):
            return value
    return None


def issue_code(a):
    # Call while holding the delivery lock, so active codes are unique per test.
    while True:
        a.resume_generation += 1
        digest = hmac.new(settings.SECRET_KEY.encode(), f"resume-code:{a.pk}:{a.resume_generation}".encode(), hashlib.sha256).digest()
        value = f"{int.from_bytes(digest, 'big') % 1000000:06d}"
        a.resume_digest = numeric_digest(a.delivery_id, value)
        if not Attempt.objects.filter(delivery_id=a.delivery_id, resume_digest=a.resume_digest).exclude(pk=a.pk).exists():
            break


def remaining(a, now):
    if a.timing_mode == "untimed":
        return None
    if a.status in ("saved", "saving"):
        return a.saved_remaining
    if proctor.state(a) == "paused":
        return a.paused_time
    if a.status == "waiting":
        return a.saved_remaining if a.saved_remaining is not None else timedelta(minutes=a.delivery.duration_minutes + a.accommodation_minutes)
    return max(timedelta(), a.deadline - now) if a.deadline else timedelta()


def save_control(a):
    a.save(update_fields=[field.name for field in a._meta.concrete_fields if not field.primary_key and field.name != "last_seen"])


def request_checkpoint(a, now):
    a.saved_remaining = remaining(a, now)
    a.saved_from_phase = a.status
    a.status = "saving"
    a.checkpoint_due_at = now + timedelta(seconds=20)
    a.checkpoint_confirmed = False
    a.hand_raised_at = None
    a.resume_released = False
    a.resume_available_at = None
    a.resume_expires_at = None
    issue_code(a)
    a.control_revision += 1


def settle_checkpoint(a, now, confirmed):
    from .response_assets import seal_attempt
    seal_attempt(a)
    a.status = "saved"
    a.saved_at = now
    a.deadline = None
    a.paused_time = None
    a.paused_at = None
    a.checkpoint_due_at = None
    a.checkpoint_confirmed = confirmed
    a.control_revision += 1
    a.save()


def resume_allowed(a, now):
    if a.status != "saved" or not a.resume_released or (a.resume_available_at and now < a.resume_available_at):
        raise PermissionDenied("Wait for your teacher to release this saved attempt.")
    if a.blocked:
        raise PermissionDenied("Ask your teacher to allow continuation first.")
    cutoff = a.delivery.closes_at
    if cutoff and now >= cutoff:
        raise PermissionDenied("The closing time has passed. Ask your teacher to extend it.")


def resume(a, now):
    resume_allowed(a, now)
    a.hard_close_at = a.delivery.closes_at
    a.status = "running"
    a.deadline = a.hard_close_at if a.timing_mode == "untimed" else proctor.capped(now + (a.saved_remaining or timedelta()), a.hard_close_at)
    if a.saved_from_phase == "waiting" and a.delivery.start_mode == "unified" and not a.delivery.unified_started_at:
        a.status = "waiting"
        a.deadline = a.hard_close_at
    if a.status == "running" and (a.delivery.class_paused_at or a.individually_paused):
        proctor.transition(a, True, now)
    a.resume_digest = ""
    a.resume_released = False
    a.control_revision += 1
    save_control(a)
    proctor.expire(a, now)


def eligibility(a, action):
    if a.deleted_at:
        return None if action == "restore" else "This attempt is in Trash."
    if action == "restore":
        return "This attempt is not in Trash."
    if action == "reopen":
        return None if a.status == "submitted" else "Only submitted attempts can be reopened."
    if action == "release_result":
        return None if a.status == "submitted" else "Only submitted results can be released."
    if action in ("trash", "retake", "unblock"):
        return None
    if action in ("release_saved", "revoke_release", "replace_code"):
        return None if a.status == "saved" else "Save this attempt for later first."
    if action == "save_later":
        return None if a.status in proctor.ACTIVE else "Only waiting or working attempts can be saved for later."
    if action == "force_submit":
        return None if a.status == "running" or (a.status in ("saved", "saving") and a.saved_from_phase != "waiting") else "Only started, unsubmitted attempts can be force submitted."
    if action in ("pause", "resume"):
        return None if a.status == "running" else "Only working or paused attempts support this action."
    if action in ("add_time", "remove_time", "set_timed", "set_untimed"):
        if a.status not in NONTERMINAL:
            return "This attempt has ended."
        if action in ("add_time", "remove_time") and a.timing_mode == "untimed":
            return "This attempt is untimed."
        if a.status in ("saving", "waiting") and action in ("add_time", "remove_time"):
            return "Wait until the checkpoint or waiting period ends."
        return None
    raise ValidationError("Unknown student action.")


def operate(a, action, params, now):
    reason = eligibility(a, action)
    if reason:
        return reason
    if action in ("add_time", "remove_time", "set_timed"):
        minutes = params.get("minutes")
        if type(minutes) is not int or not 1 <= minutes <= 1440:
            raise ValidationError("Minutes must be a whole number from 1 to 1,440.")
    if action == "reopen":
        if a.student_id and Attempt.objects.filter(delivery=a.delivery, student=a.student, status__in=NONTERMINAL).exclude(pk=a.pk).exists():
            return "Another active attempt exists for this student. End it before reopening."
        untimed = params.get("untimed", False)
        if type(untimed) is not bool:
            raise ValidationError("Untimed must be true or false.")
        minutes = params.get("minutes")
        if not untimed and (type(minutes) is not int or not 1 <= minutes <= 1440):
            raise ValidationError("Assign 1 to 1,440 remaining minutes or choose untimed.")
        from .review_views import submission_snapshot
        SubmissionHistory.objects.create(attempt=a, version=a.submission_version, snapshot=submission_snapshot(a))
        a.submission_version += 1
        a.grading_revision += 1
        a.grades = {}
        a.teacher_markings = {}
        a.private_notes = {}
        a.teacher_review_flags = []
        a.results_withheld = True
        a.submitted_at = None
        a.status = "saved"
        a.saved_at = now
        a.saved_from_phase = "running"
        a.saved_remaining = None if untimed else timedelta(minutes=minutes)
        a.timing_mode = "untimed" if untimed else "timed"
        a.deadline = a.paused_at = a.paused_time = a.checkpoint_due_at = None
        a.individually_paused = False
        a.checkpoint_confirmed = True
        a.resume_released = False
        a.resume_available_at = a.resume_expires_at = None
        a.hand_raised_at = None
        a.revision += 1
        issue_code(a)
        RecoveryTicket.objects.filter(attempt=a, consumed_at__isnull=True).update(consumed_at=now)
    elif action == "release_result":
        if not a.grades or any(g.get("score") is None for g in a.grades.values()):
            return "Complete grading before releasing revised results."
        a.results_withheld = False
    elif action == "save_later":
        request_checkpoint(a, now)
    elif action in ("pause", "resume"):
        a.individually_paused = action == "pause"
        proctor.transition(a, a.individually_paused or a.delivery.class_paused_at is not None, now)
    elif action == "unblock":
        a.blocked = False
    elif action in ("add_time", "remove_time"):
        change = timedelta(minutes=minutes * (1 if action == "add_time" else -1))
        if a.status == "saved":
            a.saved_remaining = max(timedelta(), (a.saved_remaining or timedelta()) + change)
        elif action == "add_time":
            proctor.extend(a, minutes, now, individual=True)
        elif proctor.state(a) == "paused":
            a.paused_time = max(timedelta(), a.paused_time + change)
            if not a.paused_time:
                a.deadline = now
                finish(a)
        else:
            a.deadline += change
            proctor.expire(a, now)
    elif action in ("set_untimed", "set_timed"):
        a.timing_mode = "untimed" if action == "set_untimed" else "timed"
        value = timedelta(minutes=minutes) if action == "set_timed" else None
        if a.status in ("saved", "saving", "waiting"):
            a.saved_remaining = value
        elif proctor.state(a) == "paused":
            a.paused_time = value
            a.deadline = a.hard_close_at
        elif a.status == "running":
            a.deadline = proctor.capped(now + value, a.hard_close_at) if value is not None else a.hard_close_at
    elif action == "force_submit":
        a.status = "running"
        a.deadline = now
        a.checkpoint_due_at = None
        finish(a)
    elif action == "release_saved":
        available = params.get("available_at") or now
        a.resume_released = True
        a.resume_available_at = max(now, available)
        a.resume_expires_at = a.resume_available_at + timedelta(minutes=30)
        if not a.resume_digest:
            issue_code(a)
    elif action == "revoke_release":
        a.resume_released = False
        a.resume_digest = ""
        a.resume_available_at = None
        a.resume_expires_at = None
    elif action == "replace_code":
        issue_code(a)
        if a.resume_released:
            a.resume_available_at = max(now, a.resume_available_at or now)
            a.resume_expires_at = a.resume_available_at + timedelta(minutes=30)
    elif action == "retake":
        if a.student_id:
            used = Attempt.objects.filter(delivery=a.delivery, student=a.student).exclude(status="not_started").count()
            allowance, _ = Allowance.objects.get_or_create(delivery=a.delivery, student=a.student, defaults={"max_attempts": a.delivery.max_attempts})
            allowance.max_attempts = max(used + 1, allowance.max_attempts)
            allowance.save()
        else:
            a.retake_credits += 1
    elif action == "trash":
        a.deleted_from_status = a.status
        if a.status in NONTERMINAL:
            if a.status != "saving":
                a.saved_remaining = remaining(a, now)
                a.saved_from_phase = a.status if a.status != "saved" else a.saved_from_phase
            a.status = "saved"
            a.deadline = None
            a.checkpoint_due_at = None
            a.resume_released = False
        a.deleted_at = now
        a.resume_digest = ""
    elif action == "restore":
        if a.student_id and a.status in NONTERMINAL and Attempt.objects.filter(delivery=a.delivery, student=a.student, status__in=NONTERMINAL).exclude(pk=a.pk).exists():
            return "A newer active attempt exists. End it before restoring this attempt."
        a.deleted_at = None
        a.resume_released = False
        if a.status == "saved":
            if not a.saved_at:
                a.saved_at = now
            issue_code(a)
    a.control_revision += 1
    save_control(a)
    return None
