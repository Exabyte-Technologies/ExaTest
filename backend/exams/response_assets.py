"""Private author/reference files and attempt-owned resumable student uploads."""

import hashlib
import io
import json
from pathlib import Path
import re
import zipfile
import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q, Sum
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import access, proctor, seb
from .models import Attempt, AuthorAsset, Delivery, ResponseAsset, ResponsePart
from .question_system import asset_urls, integer, need, text, uid, public_question


def bound_attempt(request, pk, writable=False, lock=False):
    query = Attempt.objects.select_related("delivery__version")
    if lock:
        query = query.select_for_update(of=("self",))
    a = get_object_or_404(query, pk=pk)
    if (
        not request.session.get("exam_attempts", {}).get(str(a.pk))
        or a.session_key != request.session.session_key
    ):
        raise PermissionDenied("Sign in again or recover this attempt.")
    if a.blocked:
        raise PermissionDenied("This attempt is blocked. Ask your teacher.")
    if writable and a.status in ("running", "waiting", "saving", "saved"):
        seb.verify(request, a.delivery)
    if writable:
        now = timezone.now()
        if (
            proctor.state(a) != "running"
            or (a.deadline and now >= a.deadline)
            or (a.hard_close_at and now >= a.hard_close_at)
        ):
            raise PermissionDenied(
                "Answering is currently paused or this attempt has ended."
            )
        revision = request.data.get("control_revision")
        if str(revision) != str(a.control_revision):
            raise ValidationError(
                "Exam controls changed. Refresh the exam status before uploading."
            )
    return a


def question(a, ident):
    identity = uuid.UUID(str(ident))
    return next(
        (
            q
            for q in a.delivery.version.payload["questions"]
            if uuid.UUID(q["id"]) == identity
        ),
        None,
    )


def upload_name(value):
    name = text(value, 200).replace("\\", "/").rsplit("/", 1)[-1]
    need(
        name.strip()
        and all(ord(character) >= 32 and ord(character) != 127 for character in name),
        "Choose a file name without control characters.",
    )
    return name


def can_read_attempt(request, a):
    if request.user.is_authenticated and "view_work" in access.permissions(
        request.user, a.delivery
    ):
        return True
    if (
        not request.session.get("exam_attempts", {}).get(str(a.pk))
        or a.session_key != request.session.session_key
        or a.blocked
        or a.deleted_at
    ):
        return False
    if proctor.state(a) == "running" and (
        a.deadline is None or a.deadline > timezone.now()
    ):
        return True
    return a.status == "submitted" and a.delivery.released and not a.results_withheld


def private_file(request, field, mime, name, attachment=False):
    """Authenticated range support; never expose MEDIA_ROOT directly."""
    stream = field.open("rb")
    size = field.size
    value = request.headers.get("Range")
    if value:
        match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", value)
        if not match or not any(match.groups()):
            stream.close()
            return HttpResponse(
                status=416, headers={"Content-Range": f"bytes */{size}"}
            )
        start = int(match[1]) if match[1] else max(0, size - int(match[2]))
        end = min(size - 1, int(match[2])) if match[1] and match[2] else size - 1
        if start > end or start >= size:
            stream.close()
            return HttpResponse(
                status=416, headers={"Content-Range": f"bytes */{size}"}
            )
        stream.seek(start)

        def chunks():
            remaining = end - start + 1
            try:
                while remaining:
                    chunk = stream.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk
            finally:
                stream.close()

        result = StreamingHttpResponse(chunks(), status=206, content_type=mime)
        result["Content-Range"] = f"bytes {start}-{end}/{size}"
        result["Content-Length"] = str(end - start + 1)
        # FileResponse supplies safe RFC-compliant filenames for both paths.
        disposition = FileResponse(
            io.BytesIO(), filename=name, as_attachment=attachment
        )["Content-Disposition"]
        result["Content-Disposition"] = disposition
    else:
        result = FileResponse(
            stream, content_type=mime, filename=name, as_attachment=attachment
        )
    result["Accept-Ranges"] = "bytes"
    result["Cache-Control"] = "private, no-store"
    result["X-Content-Type-Options"] = "nosniff"
    return result


@api_view(["POST"])
def author_pdf(request, pk):
    from .views import teacher, test_for
    from pypdf import PdfReader

    obj = test_for(teacher(request), pk, edit=True)
    file = request.FILES.get("file")
    need(
        file and 0 < file.size <= settings.AUTHOR_PDF_LIMIT,
        "Choose a PDF of at most 25 MB.",
    )
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(suffix=".pdf") as temporary:
        for chunk in file.chunks():
            temporary.write(chunk)
        temporary.flush()
        inspected = inspect_upload(temporary.name, "reference.pdf", pages=100)
        pages = inspected["pages"]
    file.seek(0)
    asset = AuthorAsset(
        test=obj, name=upload_name(file.name[:200]), size=file.size, pages=pages
    )
    asset.file.save(f"{asset.pk}.pdf", file)
    return Response(
        {
            "id": str(asset.pk),
            "url": f"/api/v1/assets/{asset.pk}",
            "name": asset.name,
            "pages": pages,
        },
        status=201,
    )


def author_asset_for(request, pk):
    asset = get_object_or_404(AuthorAsset.objects.select_related("test"), pk=pk)
    url = f"/api/v1/assets/{asset.pk}"
    allowed = request.user.is_authenticated and "view" in access.permissions(
        request.user, asset.test
    )
    if not allowed and request.user.is_authenticated:
        deliveries = Delivery.objects.filter(
            Q(owner=request.user)
            | Q(pk__in=access.visible_ids(request.user, "deliveries"))
        ).select_related("version")
        allowed = any(
            "view_work" in access.permissions(request.user, d)
            and url in asset_urls(d.version.payload["questions"])
            for d in deliveries
        )
    if not allowed:
        attempts = Attempt.objects.filter(
            pk__in=request.session.get("exam_attempts", {}),
            session_key=request.session.session_key,
        ).select_related("delivery__version")
        allowed = any(
            can_read_attempt(request, a)
            and url
            in asset_urls(
                [public_question(q) for q in a.delivery.version.payload["questions"]]
            )
            for a in attempts
        )
    if not allowed:
        raise PermissionDenied()
    return asset


@api_view(["GET"])
@permission_classes([AllowAny])
def author_asset(request, pk):
    asset = author_asset_for(request, pk)
    return private_file(request, asset.file, "application/pdf", asset.name)


@api_view(["GET"])
@permission_classes([AllowAny])
def author_info(request, pk):
    asset = author_asset_for(request, pk)
    return Response(
        {
            "id": str(asset.pk),
            "pages": asset.pages,
            "name": asset.name,
            "preview_state": asset.preview_state,
            "preview_pages": len(asset.preview_files),
            "preview_error": asset.preview_error,
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def author_page(request, pk, page):
    asset = author_asset_for(request, pk)
    need(1 <= page <= asset.pages, "Unknown PDF page.")
    if page > len(asset.preview_files):
        return Response(
            {
                "state": asset.preview_state,
                "detail": asset.preview_error
                or "The compatible page preview is processing.",
            },
            status=202,
            headers={"Retry-After": "3"},
        )
    data = asset.preview_files[page - 1]
    if request.query_params.get("text") == "1":
        return Response({"text": data.get("text", ""), "page": page})
    from django.db.models.fields.files import FieldFile

    field = FieldFile(asset, asset._meta.get_field("file"), data["file"])
    return private_file(request, field, "image/jpeg", f"reference-page-{page}.jpg")


def asset_data(asset):
    return {
        "id": str(asset.pk),
        "question_id": str(asset.question_id),
        "name": asset.name,
        "kind": asset.kind,
        "state": asset.state,
        "mime": asset.mime,
        "received": asset.received,
        "next_part": asset.next_part,
        "byte_limit": asset.byte_limit,
        "duration": asset.duration,
        "error": asset.error,
        "url": f"/api/v1/response-assets/{asset.pk}/content" if asset.file else None,
        "playback_url": (
            f"/api/v1/response-assets/{asset.pk}/content?playback=1"
            if asset.playback
            else None
        ),
    }


@api_view(["POST"])
@permission_classes([AllowAny])
def start_upload(request, pk):
    with transaction.atomic():
        a = bound_attempt(request, pk, writable=True, lock=True)
        ident = uid(request.data.get("question_id"))
        q = question(a, ident)
        need(
            q and q["type"] in ("file_upload", "audio", "video"),
            "This question does not accept attachments.",
        )
        cfg, kind = q["config"], q["type"]
        source = request.data.get("source", "upload")
        need(source in ("upload", "recording"), "Choose a supported upload source.")
        need(
            kind == "file_upload"
            or source == "recording"
            or cfg.get("allow_upload", False),
            "The teacher requires a recording made in the exam.",
        )
        need(
            kind != "file_upload" or source == "upload",
            "Choose a file for this question.",
        )
        name = upload_name(request.data.get("name", "response"))
        mime = text(request.data.get("mime", ""), 100)
        if kind == "file_upload":
            need(
                Path(name).suffix.lower().lstrip(".")
                in cfg.get("accepted_types", ["pdf", "png", "jpg"]),
                "This file type is not allowed for this question.",
            )
        size = request.data.get("size")
        limit = (
            min(
                cfg.get("max_size_mb", 100 if kind == "video" else 25),
                {
                    "video": settings.VIDEO_RESPONSE_LIMIT_MB,
                    "audio": settings.AUDIO_RESPONSE_LIMIT_MB,
                    "file_upload": settings.FILE_RESPONSE_LIMIT_MB,
                }[kind],
            )
            * 1024
            * 1024
        )
        need(
            source == "recording" or size is not None,
            "Provide the selected file's size.",
        )
        if size is not None:
            integer(size, 1, limit)
        requested_id = request.data.get("upload_id")
        ident_upload = uid(requested_id) if requested_id is not None else uuid.uuid4()
        existing = ResponseAsset.objects.filter(pk=ident_upload).first()
        if existing:
            need(
                existing.attempt_id == a.pk
                and existing.question_id == uuid.UUID(ident)
                and existing.kind == kind
                and existing.source == source
                and existing.name == name
                and existing.metadata.get("expected_size") == size,
                "This upload identifier is already used by another response.",
            )
            return Response(asset_data(existing))
        need(
            a.response_assets.count() < 100,
            "This attempt has reached its attachment limit. Ask the proctor.",
        )
        need(
            a.response_assets.filter(state="uploading").count() < 5,
            "Finish or cancel an existing upload first.",
        )
        used = a.response_assets.aggregate(total=Sum("received"))["total"] or 0
        need(
            used + (size or 1) <= settings.ATTEMPT_ASSET_LIMIT,
            "This attempt has reached its storage allowance.",
        )
        asset = ResponseAsset.objects.create(
            id=ident_upload,
            attempt=a,
            question_id=ident,
            kind=kind,
            source=source,
            name=name or "response",
            mime=mime,
            byte_limit=limit,
            metadata={"expected_size": size},
        )
        return Response(asset_data(asset), status=201)


@api_view(["GET", "POST", "DELETE"])
@permission_classes([AllowAny])
def upload_session(request, pk):
    if request.method == "GET":
        asset = get_object_or_404(
            ResponseAsset.objects.select_related("attempt__delivery__version"), pk=pk
        )
        if not can_read_attempt(request, asset.attempt):
            raise PermissionDenied()
        return Response(asset_data(asset))
    with transaction.atomic():
        # Lock attempt before asset everywhere, including finalization and expiry.
        attempt_id = get_object_or_404(
            ResponseAsset.objects.only("attempt_id"), pk=pk
        ).attempt_id
        a = bound_attempt(request, attempt_id, writable=True, lock=True)
        asset = get_object_or_404(
            ResponseAsset.objects.select_for_update(), pk=pk, attempt=a
        )
        need(asset.state == "uploading", "This upload has already ended.")
        if request.method == "DELETE":
            asset.state = "cancelled"
            asset.save(update_fields=["state", "updated_at"])
            return Response(asset_data(asset))
        action = request.data.get("action", "part")
        if action == "complete":
            need(asset.received > 0, "Upload some content first.")
            expected = asset.metadata.get("expected_size")
            need(
                expected is None or asset.received == expected,
                "The file upload is incomplete. Retry the missing parts.",
            )
            seal(asset, q=question(a, asset.question_id))
            return Response(asset_data(asset))
        need(action == "part", "Unknown upload action.")
        file = request.FILES.get("file")
        need(
            file and 0 < file.size <= settings.UPLOAD_CHUNK_LIMIT,
            "Upload chunks must be at most 1 MB.",
        )
        try:
            part_number = int(request.data.get("part"))
        except (ValueError, TypeError):
            raise ValidationError("Choose a valid upload part.")
        integer(part_number, 0, 10000)
        blob = file.read()
        digest = hashlib.sha256(blob).hexdigest()
        supplied = request.data.get("sha256")
        need(supplied == digest, "Upload checksum mismatch. Retry this part.")
        previous = asset.parts.filter(number=part_number).first()
        if previous:
            need(
                previous.digest == digest,
                "A different part was already saved at this position.",
            )
            return Response(asset_data(asset))
        need(
            part_number == asset.next_part,
            "Upload parts must arrive in order. Resume from the saved position.",
        )
        used = a.response_assets.aggregate(total=Sum("received"))["total"] or 0
        need(
            asset.received + len(blob) <= asset.byte_limit
            and used + len(blob) <= settings.ATTEMPT_ASSET_LIMIT,
            "The upload exceeds its storage limit.",
        )
        expected = asset.metadata.get("expected_size")
        need(
            expected is None or asset.received + len(blob) <= expected,
            "The upload exceeds its declared file size.",
        )
        part = ResponsePart(
            upload=asset, number=part_number, size=len(blob), digest=digest
        )
        part.file.save(f"{asset.pk}-{part_number}.part", ContentFile(blob))
        asset.received += len(blob)
        asset.next_part += 1
        asset.save(update_fields=["received", "next_part", "updated_at"])
        return Response(asset_data(asset))


def inspect_upload(path, name, pages=500):
    """Keep untrusted document parsers out of the web process, with hard limits."""
    import json
    import os
    import subprocess
    import sys

    try:
        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).with_name("asset_probe.py")),
                str(path),
                str(name),
                str(pages),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            env={"PATH": os.defpath},
        )
        data = json.loads(result.stdout[:4096])
        need(
            result.returncode == 0 and "error" not in data,
            data.get(
                "error", "The file could not be inspected within its resource limit."
            ),
        )
        return data
    except (subprocess.TimeoutExpired, ValueError, OSError):
        raise ValidationError(
            "The file could not be inspected within its resource limit. Export a simpler file."
        )


def validate_ordinary(path, name):
    return inspect_upload(path, name)["mime"]


def seal(asset, q=None, interrupted=False):
    """Freeze exactly the acknowledged parts; never accept bytes at finalization."""
    if asset.state != "uploading" or not asset.received:
        return
    from tempfile import TemporaryFile

    with TemporaryFile() as stream:
        for part in asset.parts.order_by("number"):
            with part.file.open("rb") as source:
                while chunk := source.read(65536):
                    stream.write(chunk)
        stream.seek(0)
        asset.file.save(
            f"{asset.pk}{Path(asset.name).suffix.lower()}", stream, save=False
        )
    asset.metadata = {**asset.metadata, "interrupted": interrupted}
    if (
        asset.kind == "file_upload"
        and interrupted
        and asset.received != asset.metadata.get("expected_size")
    ):
        asset.state, asset.error = (
            "failed",
            "Upload was incomplete when the exam stopped.",
        )
    else:
        # Inspection/normalization runs after the short attempt transaction ends.
        asset.state = "processing"
    asset.save()


def seal_attempt(a):
    candidates = {}
    for asset in (
        a.response_assets.select_for_update()
        .filter(state="uploading", received__gt=0)
        .order_by("created_at")
    ):
        seal(asset, question(a, asset.question_id), interrupted=True)
        # Acknowledged recording bytes remain discoverable even if the browser
        # was lost before binding the final response. Processing may still fail.
        if asset.kind in ("audio", "video") and asset.state == "processing":
            q = question(a, asset.question_id)
            if q:
                candidates[q["id"]] = asset
    for ident, asset in candidates.items():
        existing = a.answers.get(ident, {})
        if not isinstance(existing, dict) or not existing.get("files"):
            a.answers[ident] = {"kind": asset.kind, "files": [str(asset.pk)]}


def validate_response_assets(a, answers):
    for ident, answer in answers.items():
        if isinstance(answer, dict) and answer.get("kind") in (
            "file_upload",
            "audio",
            "video",
        ):
            ids = answer["files"]
            existing = a.answers.get(ident, {})
            previous = existing.get("files", []) if isinstance(existing, dict) else []
            rows = a.response_assets.filter(
                pk__in=ids, question_id=ident, kind=answer["kind"]
            )
            found = {
                str(asset.pk)
                for asset in rows
                if asset.state in ("ready", "processing", "validating")
                or asset.state == "failed"
                and str(asset.pk) in previous
            }
            need(
                found == set(ids),
                "Use completed attachments uploaded to this question and attempt.",
            )


@api_view(["GET"])
@permission_classes([AllowAny])
def response_content(request, pk):
    asset = get_object_or_404(
        ResponseAsset.objects.select_related("attempt__delivery__version"), pk=pk
    )
    if not can_read_attempt(request, asset.attempt) or not asset.file:
        raise PermissionDenied()
    is_teacher = request.user.is_authenticated and "view_work" in access.permissions(
        request.user, asset.attempt.delivery
    )
    if asset.state != "ready" and not is_teacher:
        raise PermissionDenied(
            "This attachment is still processing or could not be validated."
        )
    if request.query_params.get("playback") and asset.playback:
        return private_file(
            request,
            asset.playback,
            "video/mp4" if asset.kind == "video" else "audio/mp4",
            "response.mp4" if asset.kind == "video" else "response.m4a",
        )
    preview = asset.state == "ready" and (
        asset.mime.startswith("image/") or asset.mime == "application/pdf"
    )
    return private_file(
        request,
        asset.file,
        asset.mime if asset.state == "ready" else "application/octet-stream",
        asset.name,
        attachment=not preview,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def response_pdf(request, pk, page=None):
    asset = get_object_or_404(
        ResponseAsset.objects.select_related("attempt__delivery__version"),
        pk=pk,
        state="ready",
        mime="application/pdf",
    )
    if not can_read_attempt(request, asset.attempt):
        raise PermissionDenied()
    metadata = asset.metadata
    files = metadata.get("pdf_preview_files", [])
    state = metadata.get("pdf_preview_state", "pending")
    if page is None:
        return Response(
            {
                "pages": metadata.get("pdf_pages", 0),
                "name": asset.name,
                "preview_state": state,
                "preview_pages": len(files),
                "preview_error": metadata.get("pdf_preview_error", ""),
            }
        )
    need(1 <= page <= metadata.get("pdf_pages", 0), "Unknown PDF page.")
    if page > len(files):
        return Response(
            {
                "state": state,
                "detail": metadata.get("pdf_preview_error")
                or "The compatible page preview is processing.",
            },
            status=202,
            headers={"Retry-After": "3"},
        )
    data = files[page - 1]
    if request.query_params.get("text") == "1":
        return Response({"text": data.get("text", ""), "page": page})
    from django.db.models.fields.files import FieldFile

    field = FieldFile(asset, asset._meta.get_field("file"), data["file"])
    return private_file(request, field, "image/jpeg", f"response-page-{page}.jpg")
