"""Validate and normalize accepted recordings outside web request workers."""

import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import tempfile
import time

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from exams.models import AuthorAsset, ResponseAsset
from exams.question_system import need
from exams.response_assets import question, inspect_upload


def limits():
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (120, 120))
    resource.setrlimit(resource.RLIMIT_FSIZE, (120 * 1024 * 1024, 120 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))


def execute(args, timeout=150):
    args = [shutil.which(args[0]) or args[0], *args[1:]]
    return subprocess.run(
        args,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        env={"PATH": os.defpath},
        preexec_fn=limits,
    )


def process(asset):
    if asset.kind == "file_upload":
        inspected = inspect_upload(asset.file.path, asset.name)
        asset.mime = inspected["mime"]
        if asset.mime == "application/pdf":
            asset.metadata = {
                **asset.metadata,
                "pdf_pages": inspected["pages"],
                "pdf_preview_state": "pending",
                "pdf_preview_files": [],
            }
        asset.state, asset.error = "ready", ""
        asset.save(update_fields=["mime", "metadata", "state", "error", "updated_at"])
        return
    q = question(asset.attempt, asset.question_id)
    need(q, "The recording question is unavailable.")
    maximum = min(q["config"].get("max_seconds", 300), settings.RECORDING_LIMIT_SECONDS)
    with asset.file.open("rb") as stream:
        header = stream.read(16)
    fmt = (
        "mov"
        if header[4:8] == b"ftyp"
        else (
            "matroska"
            if header.startswith(b"\x1aE\xdf\xa3")
            else (
                "wav"
                if header.startswith(b"RIFF") and header[8:12] == b"WAVE"
                else (
                    "ogg"
                    if header.startswith(b"OggS")
                    else (
                        "mp3"
                        if header.startswith(b"ID3") or header[:1] == b"\xff"
                        else None
                    )
                )
            )
        )
    )
    need(fmt, "The recording has an unsupported or incomplete media header.")
    probe_args = [
        "ffprobe",
        "-v",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        fmt,
        "-show_entries",
        "format=duration:stream=codec_type,width,height",
        "-of",
        "json",
        asset.file.path,
    ]
    metadata = json.loads(execute(probe_args, timeout=30).stdout)
    streams = metadata.get("streams", [])
    need(
        any(
            s.get("codec_type") == ("video" if asset.kind == "video" else "audio")
            for s in streams
        ),
        "The file does not contain the required recording track.",
    )
    need(
        all(s.get("width", 0) * s.get("height", 0) <= 25000000 for s in streams),
        "Recording resolution is too high.",
    )
    duration = metadata.get("format", {}).get("duration")
    need(
        duration is None or 0 < float(duration) <= maximum + 0.25,
        "The recording exceeds the question's time limit.",
    )
    suffix = ".mp4" if asset.kind == "video" else ".m4a"
    with tempfile.TemporaryDirectory(prefix="exatest-media-") as temp:
        output = Path(temp) / ("playback" + suffix)
        args = [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-threads",
            "1",
            "-protocol_whitelist",
            "file,pipe",
            "-f",
            fmt,
            "-i",
            asset.file.path,
            "-t",
            str(maximum + 1),
            "-map_metadata",
            "-1",
        ]
        if asset.kind == "video":
            args += [
                "-map",
                "0:v:0",
                "-map",
                "0:a:0?",
                "-vf",
                "scale=w='min(640,iw)':h=-2",
                "-r",
                "24",
                "-c:v",
                "libx264",
                "-threads",
                "1",
                "-preset",
                "veryfast",
                "-crf",
                "28",
                "-pix_fmt",
                "yuv420p",
            ]
        else:
            args += ["-vn", "-map", "0:a:0"]
        args += [
            "-c:a",
            "aac",
            "-ac",
            "1",
            "-b:a",
            "96k",
            "-movflags",
            "+faststart",
            str(output),
        ]
        execute(args)
        verified = json.loads(
            execute(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "json",
                    str(output),
                ],
                timeout=15,
            ).stdout
        )
        length = float(verified["format"]["duration"])
        need(
            0 < length <= maximum + 0.25,
            "The recording exceeds the question's time limit.",
        )
        with output.open("rb") as stream:
            asset.playback.save(f"{asset.pk}{suffix}", File(stream), save=False)
        asset.duration = length
        asset.mime = (
            "video/" + ("webm" if fmt == "matroska" else "mp4")
            if asset.kind == "video"
            else {
                "mov": "audio/mp4",
                "matroska": "audio/webm",
                "wav": "audio/wav",
                "ogg": "audio/ogg",
                "mp3": "audio/mpeg",
            }[fmt]
        )
        asset.state, asset.error = "ready", ""
        asset.save(
            update_fields=[
                "playback",
                "duration",
                "mime",
                "state",
                "error",
                "updated_at",
            ]
        )


def process_reference(asset):
    from django.core.files.storage import default_storage

    response = isinstance(asset, ResponseAsset)
    files = (
        asset.metadata.get("pdf_preview_files", []) if response else asset.preview_files
    )
    pages = asset.metadata.get("pdf_pages", 0) if response else asset.pages
    with tempfile.TemporaryDirectory(prefix="exatest-pdf-") as temp:
        for page in range(len(files) + 1, pages + 1):
            output = Path(temp) / "page"
            execute(
                [
                    "pdftoppm",
                    "-f",
                    str(page),
                    "-singlefile",
                    "-jpeg",
                    "-jpegopt",
                    "quality=80",
                    "-scale-to",
                    "1600",
                    asset.file.path,
                    str(output),
                ],
                timeout=45,
            )
            with output.with_suffix(".jpg").open("rb") as stream:
                name = default_storage.save(
                    f"references/previews/{asset.pk}/{page}.jpg", File(stream)
                )
            try:
                text = (
                    execute(
                        [
                            "pdftotext",
                            "-f",
                            str(page),
                            "-l",
                            str(page),
                            asset.file.path,
                            "-",
                        ],
                        timeout=15,
                    )
                    .stdout[:40000]
                    .decode("utf-8", errors="replace")[:10000]
                )
            except Exception:
                text = ""
            files = [*files, {"file": name, "text": text}]
            if response:
                asset.metadata = {**asset.metadata, "pdf_preview_files": files}
                asset.save(update_fields=["metadata", "updated_at"])
            else:
                asset.preview_files = files
                asset.save(update_fields=["preview_files", "updated_at"])
    if response:
        asset.metadata = {**asset.metadata, "pdf_preview_state": "ready"}
        asset.save(update_fields=["metadata", "updated_at"])
    else:
        asset.preview_state = "ready"
        asset.save(update_fields=["preview_state", "updated_at"])


class Command(BaseCommand):
    help = (
        "Validate accepted recordings and generate compatible private playback files."
    )

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")

    def handle(self, *args, **options):
        running = True

        def stop(*args):
            nonlocal running
            running = False

        signal.signal(signal.SIGTERM, stop)
        while running:
            close_old_connections()
            ResponseAsset.objects.filter(
                state="validating",
                updated_at__lt=timezone.now() - timezone.timedelta(minutes=10),
            ).update(state="processing")
            AuthorAsset.objects.filter(
                preview_state="processing",
                updated_at__lt=timezone.now() - timezone.timedelta(minutes=10),
            ).update(preview_state="pending")
            for stale in ResponseAsset.objects.filter(
                state="ready",
                mime="application/pdf",
                metadata__pdf_preview_state="processing",
                updated_at__lt=timezone.now() - timezone.timedelta(minutes=10),
            ):
                stale.metadata = {**stale.metadata, "pdf_preview_state": "pending"}
                stale.save(update_fields=["metadata", "updated_at"])
            with transaction.atomic():
                query = ResponseAsset.objects.filter(state="processing").order_by(
                    "created_at"
                )
                query = (
                    query.select_for_update(skip_locked=True)
                    if connection.features.has_select_for_update_skip_locked
                    else query.select_for_update()
                )
                asset = query.first()
                if asset:
                    asset.state = "validating"
                    asset.save(update_fields=["state", "updated_at"])
            if asset:
                try:
                    process(asset)
                except Exception as error:
                    message = (
                        str(error.detail)
                        if isinstance(error, ValidationError)
                        else "The recording could not be decoded. Its accepted original remains available to the teacher."
                    )
                    ResponseAsset.objects.filter(pk=asset.pk).update(
                        state="failed", error=message[:400]
                    )
                continue
            with transaction.atomic():
                references = AuthorAsset.objects.filter(
                    preview_state="pending"
                ).order_by("created_at")
                references = (
                    references.select_for_update(skip_locked=True)
                    if connection.features.has_select_for_update_skip_locked
                    else references.select_for_update()
                )
                reference = references.first()
                if reference:
                    reference.preview_state = "processing"
                    reference.save(update_fields=["preview_state", "updated_at"])
            if reference:
                try:
                    process_reference(reference)
                except Exception:
                    AuthorAsset.objects.filter(pk=reference.pk).update(
                        preview_state="failed",
                        preview_error="Compatible PDF previews could not be generated. Check the media worker and uploaded PDF.",
                    )
                continue
            with transaction.atomic():
                pdfs = ResponseAsset.objects.filter(
                    state="ready",
                    mime="application/pdf",
                    metadata__pdf_preview_state="pending",
                ).order_by("created_at")
                pdfs = (
                    pdfs.select_for_update(skip_locked=True)
                    if connection.features.has_select_for_update_skip_locked
                    else pdfs.select_for_update()
                )
                pdf = pdfs.first()
                if pdf:
                    pdf.metadata = {**pdf.metadata, "pdf_preview_state": "processing"}
                    pdf.save(update_fields=["metadata", "updated_at"])
            if pdf:
                try:
                    process_reference(pdf)
                except Exception:
                    pdf.metadata = {
                        **pdf.metadata,
                        "pdf_preview_state": "failed",
                        "pdf_preview_error": "Compatible PDF previews could not be generated. Ask your proctor.",
                    }
                    pdf.save(update_fields=["metadata", "updated_at"])
                continue
            if not options["loop"]:
                break
            time.sleep(2)
