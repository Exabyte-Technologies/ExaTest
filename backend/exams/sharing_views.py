"""Invitations, delegated resource grants, and self-removal."""

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404
from .models import Teacher, AccessGrant, ShareInvitation, TestShare, RosterShare
from . import access
from .views import teacher, audit


def actor(user):
    return {"name": user.first_name, "email": user.email}


def notify(user, key, title, body, obj, invitation=None):
    from .notifications import put

    put(
        user,
        key,
        "invitation" if invitation else "access",
        title,
        body,
        access.kind_of(obj),
        str(obj.pk),
        invitation=invitation,
    )


def invite_data(invitation):
    return {
        "id": str(invitation.pk),
        "revision": invitation.revision,
        "status": invitation.status,
        "permissions": invitation.permissions,
        "shared_by": actor(invitation.grantor),
    }


def grant_data(grant, obj, user):
    pending = (
        grant.invitations.filter(status="pending").select_related("grantor").first()
    )
    return {
        "id": str(grant.pk),
        "teacher__email": grant.recipient.email,
        "name": grant.recipient.first_name,
        "shared_by": actor(grant.grantor),
        "permissions": sorted(access.effective(grant, obj)),
        "active": bool(access.effective(grant, obj)),
        "revision": grant.revision,
        "invitation": invite_data(pending) if pending else None,
        "can_manage": user.pk == obj.owner_id or grant.grantor_id == user.pk,
        "can_leave": grant.recipient_id == user.pk,
    }


def cascade(grant, seen=None):
    """Keep tombstones so legacy grants can never silently reactivate access."""
    seen = set() if seen is None else seen
    if grant.pk in seen:
        return []
    seen.add(grant.pk)
    changed = [grant]
    grant.active = False
    grant.revision += 1
    grant.save(update_fields=["active", "revision", "updated_at"])
    ShareInvitation.objects.filter(grant=grant, status="pending").update(
        status="cancelled", decided_at=timezone.now()
    )
    ShareInvitation.objects.filter(parent=grant, status="pending").update(
        status="cancelled", decided_at=timezone.now()
    )
    for child in grant.children.all():
        changed.extend(cascade(child, seen))
    return changed


def constrain_dependents(grant, obj):
    """Persist reductions so later parent upgrades cannot restore unaccepted rights."""
    for child in grant.children.select_related("recipient", "grantor"):
        effective = access.effective(child, obj)
        if child.active and not effective:
            removed = cascade(child)
            for row in removed:
                notify(
                    row.recipient,
                    f"access:{row.pk}",
                    "Delegated access removed",
                    f"Your dependent access to {obj.title} ended.",
                    obj,
                )
        elif child.active:
            if effective != set(child.permissions):
                child.permissions = sorted(effective)
                child.revision += 1
                child.save(update_fields=["permissions", "revision", "updated_at"])
                notify(
                    child.recipient,
                    f"access:{child.pk}",
                    "Delegated permissions reduced",
                    f"Your dependent access to {obj.title} changed.",
                    obj,
                )
            constrain_dependents(child, obj)
    for offer in ShareInvitation.objects.filter(
        grant__kind=access.kind_of(obj), grant__resource=str(obj.pk), status="pending"
    ).select_related("grant__recipient", "grantor"):
        authority = access.permissions(offer.grantor, obj)
        if "manage_sharing" not in authority or not set(offer.permissions).issubset(
            authority
        ):
            offer.status, offer.decided_at = "cancelled", timezone.now()
            offer.save(update_fields=["status", "decided_at"])
            notify(
                offer.grant.recipient,
                f"offer-cancelled:{offer.pk}",
                "Sharing invitation cancelled",
                f"The offered permissions for {obj.title} are no longer available.",
                obj,
            )


@api_view(["GET", "POST", "PATCH", "DELETE"])
@transaction.atomic
def shares(request, kind, pk):
    user = teacher(request)
    obj = access.resource(kind, pk)
    # Resource locks serialize invitation decisions and delegated changes.
    obj = type(obj).objects.select_for_update().select_related("owner").get(pk=obj.pk)
    access.require(user, obj, access.BASE[kind])
    own = obj.owner_id == user.pk
    values = access.permissions(user, obj)
    if request.method == "GET":
        rows = AccessGrant.objects.filter(
            kind=kind, resource=str(obj.pk)
        ).select_related("recipient", "grantor")
        if not own:
            from django.db.models import Q

            rows = (
                rows.filter(Q(recipient=user) | Q(grantor=user, active=True))
                if "manage_sharing" in values
                else rows.filter(recipient=user)
            )
        return Response(
            {
                "catalog": access.CATALOG[kind],
                "presets": access.PRESETS[kind],
                "prerequisites": access.PREREQUISITES,
                "permissions": sorted(values),
                "owner": actor(obj.owner),
                "shares": [grant_data(row, obj, user) for row in rows],
            }
        )
    leaving = request.method == "DELETE" and request.data.get("leave") is True
    if leaving:
        if own:
            raise ValidationError("Owners cannot leave their own resource.")
        target = user
    else:
        access.require(user, obj, "manage_sharing")
        target = Teacher.objects.filter(
            email=str(request.data.get("email", "")).strip().lower(), verified=True
        ).first()
        if not target or target.pk == user.pk or target.pk == obj.owner_id:
            raise ValidationError("Choose another registered, verified teacher.")
    grant = (
        AccessGrant.objects.select_for_update()
        .filter(kind=kind, resource=str(obj.pk), recipient=target)
        .first()
    )
    if grant and not own and not leaving and grant.grantor_id != user.pk:
        raise PermissionDenied("You can manage only invitations and access you issued.")
    if request.method == "DELETE":
        if grant:
            removed = cascade(grant)
            for dependent in removed[1:]:
                notify(
                    dependent.recipient,
                    f"access:{dependent.pk}",
                    "Delegated access removed",
                    f"Your dependent access to {obj.title} ended.",
                    obj,
                )
            for child in AccessGrant.objects.filter(
                kind=kind, resource=str(obj.pk), active=True
            ):
                # Lost sharing authority must also invalidate dependent offers/access.
                if not access.effective(child, obj):
                    cascade(child)
                    notify(
                        child.recipient,
                        f"access:{child.pk}",
                        "Shared access removed",
                        f"Your delegated access to {obj.title} ended.",
                        obj,
                    )
        legacy = {"tests": TestShare, "rosters": RosterShare}.get(kind)
        if legacy:
            legacy.objects.filter(
                **{"test" if kind == "tests" else "roster": obj, "teacher": target}
            ).delete()
        notify(
            target,
            f"access:{kind}:{obj.pk}",
            "Shared access removed",
            (
                f"{user.first_name} removed access to {obj.title}."
                if not leaving
                else f"You left shared access to {obj.title}."
            ),
            obj,
        )
        if leaving:
            notify(
                obj.owner,
                f"left:{kind}:{obj.pk}:{target.pk}",
                "A teacher left shared access",
                f"{target.first_name} left {obj.title}.",
                obj,
            )
        audit(user, f"{kind}.share.remove", obj.pk)
        return Response({"ok": True})
    if request.data.get("action") == "cancel_invitation":
        if grant:
            grant.invitations.filter(status="pending").update(
                status="cancelled", decided_at=timezone.now()
            )
            grant.revision += 1
            grant.save(update_fields=["revision", "updated_at"])
        return Response({"ok": True, "status": "cancelled"})
    proposed = request.data.get("permissions")
    if proposed is None:
        selected = request.data.get(
            "preset",
            request.data.get("role", "observer" if kind == "deliveries" else "view"),
        )
        if selected not in access.PRESETS[kind]:
            raise ValidationError("Choose a supported sharing preset.")
        proposed = access.PRESETS[kind][selected]
    proposed = access.normalize(kind, proposed)
    if not set(proposed).issubset(values):
        raise PermissionDenied("You cannot grant permissions you do not have.")
    parent = None if own else access.grant_for(user, obj)
    if not own and parent is None:
        # Materialize legacy sharing authority only when actually delegating.
        raise PermissionDenied(
            "Refresh this resource's sharing access before delegating."
        )
    cursor, seen = parent, set()
    while cursor:
        if cursor.recipient_id == target.pk or cursor.pk in seen:
            raise ValidationError("Sharing cannot create a delegation cycle.")
        seen.add(cursor.pk)
        cursor = cursor.parent
    if grant:
        pending = grant.invitations.filter(
            status="pending", grantor=user, permissions=proposed, parent=parent
        ).first()
        if pending:
            return Response(
                {"ok": True, "status": "pending", "invitation": invite_data(pending)},
                status=202,
            )
    if grant is None:
        grant = AccessGrant.objects.create(
            kind=kind,
            resource=str(obj.pk),
            recipient=target,
            grantor=user,
            parent=parent,
        )
    current = access.effective(grant, obj)
    if grant.active and current == set(proposed) and grant.grantor_id == user.pk:
        pending = grant.invitations.filter(status="pending").first()
        if not pending:
            return Response({"ok": True, "status": "accepted"})
    # Permission removal is immediate, but new permissions need a separate decision.
    reduced = set(grant.permissions) & set(proposed)
    if grant.active and reduced != set(grant.permissions):
        grant.permissions = sorted(reduced)
        grant.revision += 1
        grant.save(update_fields=["permissions", "revision", "updated_at"])
        constrain_dependents(grant, obj)
        notify(
            target,
            f"access:{grant.pk}",
            "Shared permissions reduced",
            f"{user.first_name} changed your access to {obj.title}.",
            obj,
        )
    if (
        grant.active
        and set(proposed).issubset(access.effective(grant, obj))
        and grant.grantor_id == user.pk
    ):
        grant.invitations.filter(status="pending").update(
            status="cancelled", decided_at=timezone.now()
        )
        audit(user, f"{kind}.share.reduce", obj.pk)
        return Response({"ok": True, "status": "accepted"})
    grant.revision += 1
    grant.save(update_fields=["revision", "updated_at"])
    grant.invitations.filter(status="pending").update(
        status="cancelled", decided_at=timezone.now()
    )
    invitation = ShareInvitation.objects.create(
        grant=grant,
        grantor=user,
        parent=parent,
        permissions=proposed,
        revision=grant.revision,
    )
    notify(
        target,
        f"invitation:{invitation.pk}",
        "Sharing invitation",
        f"{user.first_name} invited you to {obj.title}.",
        obj,
        invitation,
    )
    audit(user, f"{kind}.share.invite", obj.pk)
    return Response(
        {"ok": True, "status": "pending", "invitation": invite_data(invitation)},
        status=202,
    )


@api_view(["POST"])
@transaction.atomic
def decide(request, pk):
    user = teacher(request)
    invitation = get_object_or_404(
        ShareInvitation.objects.select_related("grant", "grantor", "parent__grantor"),
        pk=pk,
        grant__recipient=user,
    )
    grant = invitation.grant
    obj = access.resource(grant.kind, grant.resource)
    type(obj).objects.select_for_update().get(pk=obj.pk)
    invitation.refresh_from_db()
    grant.refresh_from_db()
    if (
        invitation.status != "pending"
        or invitation.revision != grant.revision
        or request.data.get("revision") != invitation.revision
    ):
        return Response(
            {
                "detail": "This invitation changed or is no longer pending. Refresh your inbox."
            },
            status=409,
        )
    action = request.data.get("action")
    if action not in ("accept", "decline"):
        raise ValidationError("Accept or decline this invitation.")
    current = access.permissions(invitation.grantor, obj)
    if action == "accept" and (
        "manage_sharing" not in current
        or not set(invitation.permissions).issubset(current)
    ):
        raise PermissionDenied("The sharing teacher no longer has the offered access.")
    if (
        action == "accept"
        and invitation.parent_id
        and not access.effective(invitation.parent, obj)
    ):
        raise PermissionDenied("The parent access has ended.")
    cursor, seen = invitation.parent if action == "accept" else None, set()
    while cursor:
        if cursor.pk == grant.pk or cursor.pk in seen:
            raise ValidationError("Sharing cannot create a delegation cycle.")
        seen.add(cursor.pk)
        cursor = cursor.parent
    if action == "accept":
        grant.permissions = invitation.permissions
        grant.grantor = invitation.grantor
        grant.parent = invitation.parent
        grant.active = True
        grant.save()
    invitation.status = "accepted" if action == "accept" else "declined"
    invitation.decided_at = timezone.now()
    invitation.save(update_fields=["status", "decided_at"])
    invitation.grant.invitations.exclude(pk=invitation.pk).filter(
        status="pending"
    ).update(status="cancelled")
    invitation.notification_set.update(read_at=timezone.now())
    notify(
        invitation.grantor,
        f"decision:{invitation.pk}",
        f"Sharing invitation {invitation.status}",
        f"{user.first_name} {invitation.status} access to {obj.title}.",
        obj,
    )
    audit(user, f"share.{action}", obj.pk)
    return Response({"ok": True, "status": invitation.status})
