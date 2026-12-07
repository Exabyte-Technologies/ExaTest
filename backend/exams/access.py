"""Central resource permissions. Never infer delivery access from test/roster access."""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError
from .models import AccessGrant, Test, Roster, Delivery, TestShare, RosterShare

CATALOG = {
    "tests": {
        "view": "View test",
        "edit": "Edit questions and details",
        "copy": "Make an independent copy",
        "archive": "Archive or restore test",
        "publish": "Publish deliveries",
        "manage_sharing": "Manage sharing",
    },
    "rosters": {
        "view": "View student accounts",
        "use": "Use accounts in deliveries",
        "add_students": "Create or attach students",
        "reset_passwords": "Reset passwords and issue login cards",
        "manage_sharing": "Manage sharing",
    },
    "deliveries": {
        "view_progress": "View student progress",
        "view_work": "View responses, answer keys and marks",
        "grade_work": "Grade work and private grading notes",
        "open_entry": "Open entry",
        "close_entry": "Close entry",
        "start_exam": "Start unified exam",
        "pause_class": "Pause or resume class",
        "pause_student": "Pause or resume students",
        "add_time": "Add time",
        "remove_time": "Remove time",
        "set_timing": "Change timed/untimed mode",
        "accommodations": "Set accommodations",
        "force_submit": "Force submit",
        "save_later": "Save work for later",
        "release_saved": "Release or schedule saved work",
        "revoke_release": "Relock saved work",
        "replace_code": "Replace resume codes",
        "unblock": "Unblock students",
        "retake": "Grant retakes",
        "trash": "Move responses to Trash",
        "restore": "Restore responses",
        "reopen": "Reopen submissions",
        "release_result": "Release revised results",
        "announce": "Send announcements",
        "delete_announcement": "Delete announcements",
        "assist_students": "Private student assistance",
        "recovery": "View recovery codes and issue QR tickets",
        "release_results": "Release or hide class results",
        "show_answers": "Configure released answer visibility",
        "export_reports": "Export reports and score summaries",
        "export_recovery": "Export recovery credentials",
        "edit_settings": "Edit delivery schedule and settings",
        "submission_policy": "Change early-submission policy",
        "configure_seb": "Configure SEB and supervisor credentials",
        "receive_alerts": "Receive exam alerts",
        "manage_sharing": "Manage sharing",
    },
}
BASE = {"tests": "view", "rosters": "view", "deliveries": "view_progress"}
PRESETS = {
    "tests": {
        "view": ["view", "copy"],
        "edit": ["view", "copy", "edit", "archive"],
        "manager": list(CATALOG["tests"]),
    },
    "rosters": {
        "view": ["view", "use"],
        "manage": ["view", "use", "add_students", "reset_passwords"],
        "manager": list(CATALOG["rosters"]),
    },
    "deliveries": {
        "observer": ["view_progress"],
        "proctor": [
            "view_progress",
            "open_entry",
            "close_entry",
            "start_exam",
            "pause_class",
            "pause_student",
            "add_time",
            "remove_time",
            "assist_students",
            "announce",
            "receive_alerts",
        ],
        "grader": ["view_progress", "view_work", "grade_work", "export_reports"],
        "manager": list(CATALOG["deliveries"]),
    },
}
PREREQUISITES = {
    "grade_work": ["view_work"],
    "export_reports": ["view_work"],
    "export_recovery": ["recovery"],
    "start_exam": ["close_entry"],
}
COMMANDS = {
    key: key
    for key in (
        "add_time",
        "remove_time",
        "force_submit",
        "save_later",
        "release_saved",
        "revoke_release",
        "replace_code",
        "unblock",
        "retake",
        "trash",
        "restore",
        "reopen",
        "release_result",
    )
}
COMMANDS.update(
    pause="pause_student",
    resume="pause_student",
    set_untimed="set_timing",
    set_timed="set_timing",
)
PROCTOR = {
    "start": "start_exam",
    "resume_class": "pause_class",
    "extend_class": "add_time",
    "resume_student": "pause_student",
    "resolve_hand": "assist_students",
    "teacher_message": "assist_students",
}
PROCTOR.update(
    {
        key: key
        for key in (
            "close_entry",
            "open_entry",
            "pause_class",
            "pause_student",
            "announce",
            "delete_announcement",
            "submission_policy",
        )
    }
)


def resource(kind, pk):
    model = {"tests": Test, "rosters": Roster, "deliveries": Delivery}.get(kind)
    if not model:
        raise ValidationError("Unknown shared resource.")
    try:
        return get_object_or_404(model.objects.select_related("owner"), pk=pk)
    except (ValueError, TypeError):
        raise ValidationError("Invalid resource identifier.")


def kind_of(obj):
    return {Test: "tests", Roster: "rosters", Delivery: "deliveries"}[type(obj)]


def normalize(kind, values):
    if not isinstance(values, list) or any(
        not isinstance(v, str) or v not in CATALOG[kind] for v in values
    ):
        raise ValidationError("Choose supported permissions.")
    result = set(values) | {BASE[kind]}
    for key in list(result):
        result.update(PREREQUISITES.get(key, []))
    return sorted(result)


def effective(grant, obj, seen=None):
    seen = set() if seen is None else set(seen)
    if (
        not grant.active
        or grant.pk in seen
        or len(seen) >= 32
        or grant.kind != kind_of(obj)
        or grant.resource != str(obj.pk)
        or not grant.grantor.verified
    ):
        return set()
    seen.add(grant.pk)
    values = set(grant.permissions)
    if grant.parent_id:
        parent = grant.parent
        if parent.recipient_id != grant.grantor_id:
            return set()
        parent_values = effective(parent, obj, seen)
        if "manage_sharing" not in parent_values:
            return set()
        return values & parent_values
    return values if grant.grantor_id == obj.owner_id else set()


def grant_for(user, obj):
    if not getattr(user, "is_authenticated", False):
        return None
    return (
        AccessGrant.objects.select_related("grantor", "parent__grantor")
        .filter(kind=kind_of(obj), resource=str(obj.pk), recipient=user)
        .first()
    )


def permissions(user, obj):
    if not getattr(user, "is_authenticated", False) or not user.verified:
        return set()
    kind = kind_of(obj)
    if user.pk == obj.owner_id:
        return set(CATALOG[kind])
    grant = grant_for(user, obj)
    if grant:
        return effective(grant, obj)
    # Compatibility for pre-service integrations creating legacy rows directly.
    model = {"tests": TestShare, "rosters": RosterShare}.get(kind)
    if model:
        row = model.objects.filter(
            **{"test" if kind == "tests" else "roster": obj, "teacher": user}
        ).first()
        if row:
            return set(PRESETS[kind][row.role])
    return set()


def require(user, obj, *needed):
    if not set(needed).issubset(permissions(user, obj)):
        raise PermissionDenied("You do not have permission for this action.")
    return obj


def delivery_for(user, pk, permission="view_progress", lock=False):
    query = Delivery.objects.select_related("version", "owner")
    if lock:
        query = query.select_for_update(of=("self",), no_key=True)
    obj = get_object_or_404(query, pk=pk)
    if "view_progress" not in permissions(user, obj):
        from django.http import Http404

        raise Http404()
    return require(user, obj, permission)


def visible_ids(user, kind):
    ids = set()
    for grant in AccessGrant.objects.filter(
        kind=kind, recipient=user, active=True
    ).select_related("grantor", "parent__grantor"):
        try:
            obj = resource(kind, grant.resource)
            if BASE[kind] in effective(grant, obj):
                ids.add(obj.pk)
        except Exception as error:
            from django.http import Http404

            if not isinstance(error, Http404):
                raise
    model = {"tests": TestShare, "rosters": RosterShare}.get(kind)
    if model:
        field = "test" if kind == "tests" else "roster"
        for row in model.objects.filter(teacher=user).select_related(field):
            obj = getattr(row, field)
            if BASE[kind] in permissions(user, obj):
                ids.add(obj.pk)
    return ids


def metadata(user, obj):
    values = permissions(user, obj)
    grant = grant_for(user, obj)
    actor = grant.grantor if grant else obj.owner
    return {
        "permissions": sorted(values),
        "owner_name": obj.owner.first_name,
        "owner_email": obj.owner.email,
        "shared_by": (
            {"name": actor.first_name, "email": actor.email}
            if user.pk != obj.owner_id
            else None
        ),
        "share_id": str(grant.pk) if grant else None,
        "can_leave": user.pk != obj.owner_id,
    }


def attempt_data(user, attempt, data):
    from .question_system import completion
    values = permissions(user, attempt.delivery)
    states = {asset["id"]: asset["state"] for asset in data.get("response_assets", [])}
    data["answered_count"] = sum(completion(q, attempt.answers.get(q["id"]), states) == "complete" for q in attempt.delivery.version.payload["questions"])
    data["question_count"] = len(attempt.delivery.version.payload["questions"])
    data["permissions"] = sorted(values)
    if "view_work" not in values:
        for field in (
            "grades",
            "score",
            "grading_complete",
            "teacher_markings",
            "response_anchors",
            "history_versions",
            "teacher_review_flags",
        ):
            data.pop(field, None)
        data.update(
            answers={},
            response_assets=[],
            questions=[],
            essay_documents={},
            annotations={},
            flags=[],
            information={},
            total=0,
        )
    if "grade_work" not in values:
        data.pop("private_notes", None)
    data["eligible_actions"] = {
        action: (
            reason
            if permission in values
            else "You do not have permission for this action."
        )
        for action, permission in COMMANDS.items()
        for reason in [data.get("eligible_actions", {}).get(action)]
    }
    return data


def export_allowed(job):
    values = permissions(job.owner, job.delivery)
    return ("export_recovery" if job.kind == "recovery" else "export_reports") in values
