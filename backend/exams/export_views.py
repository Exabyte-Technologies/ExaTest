"""Private, expiring asynchronous report exports."""

from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.response import Response
from .models import Attempt, Delivery, ExportJob, RecoveryTicket
from .views import teacher, identifier, audit
from .review_views import review_data, session_for
from . import lifecycle, recovery, access


def job_data(job):
    return {
        "id": job.pk,
        "status": job.status,
        "processed": job.processed,
        "total": job.total,
        "error": job.error,
        "expires_at": job.expires_at,
        "created_at": job.created_at,
        "format": job.format,
        "kind": job.kind,
        "download_url": (
            f"/api/v1/exports/{job.pk}/download" if job.status == "ready" else None
        ),
    }


@api_view(["GET", "POST"])
def create(request, code):
    delivery = access.delivery_for(teacher(request), code)
    if request.method == "GET":
        context = session_for(request, delivery) if request.query_params.get("session") else None
        jobs = ExportJob.objects.filter(
            delivery=delivery, owner=request.user, expires_at__gt=timezone.now()
        )
        if context and context.anonymous:
            jobs = jobs.filter(kind="reports", snapshot__0__anonymous=True)
        return Response([job_data(job) for job in jobs.defer("snapshot").select_related("delivery", "owner").order_by("-created_at")[:20] if access.export_allowed(job)])
    kind, output = request.data.get("kind", "reports"), request.data.get(
        "format", "combined"
    )
    access.require(request.user, delivery, "export_recovery" if kind == "recovery" else "export_reports")
    zone = request.data.get("timezone", "UTC")
    try:
        if not isinstance(zone, str) or len(zone) > 100:
            raise ValueError()
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValidationError("Choose a valid report timezone.")
    if kind not in ("reports", "recovery") or output not in (
        "individual",
        "combined",
        "zip",
        "csv",
    ):
        raise ValidationError(
            "Choose a report/recovery export and PDF, ZIP, or CSV format."
        )
    ids = request.data.get("attempt_ids")
    rows = (
        Attempt.objects.filter(delivery=delivery)
        .select_related("delivery__version", "student")
        .order_by("last_name", "first_name", "started_at")
    )
    if ids is not None:
        if not isinstance(ids, list) or not ids or len(ids) > 200:
            raise ValidationError("Select 1 to 200 attempts, or export all.")
        ids = set(identifier(value) for value in ids)
        rows = rows.filter(pk__in=ids)
    rows = list(rows)
    if not rows or (ids is not None and len(rows) != len(ids)):
        raise PermissionDenied("Select available attempts belonging to this delivery.")
    if output == "individual" and len(rows) != 1:
        raise ValidationError("Individual PDF requires one attempt.")
    session = session_for(request, delivery) if request.data.get("session") else None
    if kind == "recovery" and session and session.anonymous:
        raise ValidationError(
            "Leave anonymous grading before exporting identifying recovery credentials."
        )
    snapshots = []
    for a in rows:
        version = request.data.get("version")
        if version is not None and (len(rows) != 1 or type(version) is not int):
            raise ValidationError(
                "Choose one attempt to export an archived submission."
            )
        data = {} if kind == "recovery" else review_data(a, session, version)
        if kind == "recovery":
            data = {
                "id": str(a.pk),
                "first_name": a.first_name,
                "last_name": a.last_name,
                "username": a.student.username if a.student else "Name entry",
                "title": delivery.title,
                "recovery_code": recovery.code(a),
                "resume_code": (
                    lifecycle.numeric_code(a) if a.status == "saved" else None
                ),
                "resume_expires_at": (
                    a.resume_expires_at.isoformat() if a.resume_expires_at else None
                ),
            }
            if request.data.get("include_qr") is True:
                import base64, hashlib, io, secrets
                import qrcode
                import qrcode.image.svg
                from django.conf import settings

                ticket = secrets.token_urlsafe(32)
                expiry = timezone.now() + timedelta(minutes=10)
                RecoveryTicket.objects.create(
                    attempt=a,
                    digest=hashlib.sha256(ticket.encode()).hexdigest(),
                    expires_at=expiry,
                )
                image = qrcode.make(
                    f"{settings.PUBLIC_ORIGIN}/join/{delivery.pk}#recovery_ticket={ticket}",
                    image_factory=qrcode.image.svg.SvgPathImage,
                )
                stream = io.BytesIO()
                image.save(stream)
                data.update(
                    qr_image="data:image/svg+xml;base64,"
                    + base64.b64encode(stream.getvalue()).decode(),
                    qr_expires_at=expiry.isoformat(),
                )
                audit(request.user, "recovery.qr", a.pk)
        else:
            data.pop("private_notes", None)
        data["report_timezone"] = zone
        snapshots.append(data)
    if session and session.anonymous:
        snapshots.sort(key=lambda a: session.attempt_order.index(str(a["id"])))
    job = ExportJob.objects.create(
        owner=request.user,
        delivery=delivery,
        kind=kind,
        format=output,
        snapshot=snapshots,
        total=len(snapshots),
        expires_at=timezone.now() + timedelta(hours=1),
    )
    audit(request.user, "export.create." + kind, delivery.pk)
    return Response(job_data(job), status=202)


@api_view(["GET", "POST"])
def detail(request, pk):
    with transaction.atomic():
        job = get_object_or_404(
            ExportJob.objects.select_for_update(), pk=pk, owner=teacher(request)
        )
        if not access.export_allowed(job):
            raise PermissionDenied("Your export permission has ended.")
        if timezone.now() >= job.expires_at:
            return Response(
                {"detail": "This export expired. Generate a fresh copy."}, status=410
            )
        if request.method == "POST":
            action = request.data.get("action")
            if action == "cancel":
                job.cancel_requested = True
                if job.status in ("queued", "failed"):
                    job.status = "cancelled"
            elif action == "retry" and job.status in ("failed", "cancelled"):
                job.cancel_requested = False
                job.status = "queued"
                job.error = ""
                job.processed = 0
            else:
                raise ValidationError("This export cannot perform that action.")
            job.save()
    return Response(job_data(job))


@api_view(["GET"])
def download(request, pk):
    job = get_object_or_404(ExportJob, pk=pk, owner=teacher(request))
    if not access.export_allowed(job):
        raise PermissionDenied("Your export permission has ended.")
    if timezone.now() >= job.expires_at or job.status != "ready" or not job.file:
        raise PermissionDenied("This export is unavailable or expired.")
    audit(request.user, "export.download." + job.kind, job.delivery_id)
    response = FileResponse(
        job.file.open("rb"),
        as_attachment=True,
        filename=f"exatest-{job.kind}-{str(job.pk)[:8]}.{job.file.name.rsplit('.', 1)[-1]}",
    )
    response["Cache-Control"] = "no-store"
    return response
