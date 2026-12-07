from django.http import Http404
from django.core.exceptions import ValidationError as ModelValidationError
from django.core import signing
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from .models import Notification
from . import access
from .views import teacher
from .notifications import visible_rows
from .sharing_views import invite_data


def item(row):
    try:
        obj = access.resource(row.resource_kind, row.resource)
        url = (
            f"/{row.resource_kind}/{row.resource}"
            if access.BASE[row.resource_kind] in access.permissions(row.recipient, obj)
            else None
        )
    except (Http404, ValidationError, ModelValidationError):
        url = None
    return {
        "url": url,
        "id": row.pk,
        "kind": row.kind,
        "title": row.title,
        "body": row.body,
        "read": row.read_at is not None,
        "archived": row.archived_at is not None,
        "updated_at": row.updated_at,
        "resource_kind": row.resource_kind,
        "resource": row.resource,
        "invitation": invite_data(row.invitation) if row.invitation else None,
    }


@api_view(["GET", "POST"])
def inbox(request):
    user = teacher(request)
    if request.method == "POST":
        action = request.data.get("action")
        if action != "read_all":
            raise ValidationError("Choose read_all.")
        ids = [row.pk for row in visible_rows(user)]
        Notification.objects.filter(recipient=user, pk__in=ids).update(
            read_at=timezone.now()
        )
        return Response({"ok": True})
    rows = list(visible_rows(user, request.query_params.get("archived") == "1"))
    unread = sum(row.read_at is None and row.archived_at is None for row in rows)
    if request.query_params.get("summary") == "1":
        return Response({"unread": unread})
    category = request.query_params.get("filter", "all")
    if category not in ("all", "unread", "invitations", "exam"):
        raise ValidationError("Unknown inbox filter.")
    if category == "unread":
        rows = [row for row in rows if row.read_at is None]
    elif category == "invitations":
        rows = [row for row in rows if row.kind == "invitation"]
    elif category == "exam":
        rows = [row for row in rows if row.kind == "exam"]
    if request.query_params.get("cursor"):
        try:
            stamp, pk = signing.loads(
                request.query_params["cursor"], salt="inbox-cursor", max_age=86400
            )
            rows = [
                row
                for row in rows
                if (row.updated_at.isoformat(), row.pk) < (stamp, pk)
            ]
        except (signing.BadSignature, ValueError, TypeError):
            raise ValidationError("Refresh the inbox to restart pagination.")
    page = rows[:50]
    return Response(
        {
            "items": [item(row) for row in page],
            "unread": unread,
            "next": (
                signing.dumps(
                    [page[-1].updated_at.isoformat(), page[-1].pk], salt="inbox-cursor"
                )
                if len(rows) > 50
                else None
            ),
        }
    )


@api_view(["PATCH"])
def detail(request, pk):
    user = teacher(request)
    row = next((row for row in visible_rows(user, True) if row.pk == pk), None)
    if not row:
        from django.http import Http404

        raise Http404()
    action = request.data.get("action")
    if action == "read":
        row.read_at = timezone.now()
    elif action in ("archive", "unarchive"):
        row.archived_at = timezone.now() if action == "archive" else None
    else:
        raise ValidationError("Choose read, archive or unarchive.")
    row.save(update_fields=["read_at", "archived_at"])
    return Response(item(row))
