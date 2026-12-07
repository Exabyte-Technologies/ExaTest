#!/usr/bin/env python3
"""Render real exports from an isolated demo database copy inside export-worker.
Never point --database at an installation database: temporary export jobs are created.
"""
import argparse
import io
import json
import os
from pathlib import Path
import sys
import zipfile
import unicodedata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    os.environ.setdefault("DEBUG", "1")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    sys.path.insert(0, "/app")
    from django.conf import settings

    settings.DATABASES["default"]["NAME"] = args.database
    import django

    django.setup()
    from django.utils import timezone
    from exams.models import Delivery, ExportJob
    from exams.reporting import process_job, report_html
    from pypdf import PdfReader

    data = json.loads(args.snapshot.read_text())
    delivery = Delivery.objects.get(pk=data["delivery_id"])
    args.destination.mkdir(parents=True, exist_ok=True)
    (args.destination / "report.html").write_text(report_html(data, "reports"))
    job = ExportJob.objects.create(
        owner=delivery.owner,
        delivery=delivery,
        snapshot=[data],
        total=1,
        expires_at=timezone.now() + timezone.timedelta(hours=1),
    )
    for mode in ["combined", "zip", "csv"]:
        job.format = mode
        job.save()
        content, extension = process_job(job)
        (args.destination / ("report." + extension)).write_bytes(content)
        if extension == "pdf":
            reader = PdfReader(io.BytesIO(content))
            text = unicodedata.normalize(
                "NFKC",
                " ".join(
                    " ".join(page.extract_text() for page in reader.pages).split()
                ),
            )
            for question in data["questions"]:
                assert (
                    unicodedata.normalize("NFKC", " ".join(question["prompt"].split()))
                    in text
                ), question["type"]
            assert len(reader.pages) > 0
            print(
                f"Combined PDF: {len(reader.pages)} pages; all {len(data['questions'])} prompts present.",
                flush=True,
            )
        elif extension == "zip":
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                assert len(archive.namelist()) == 1
                assert PdfReader(io.BytesIO(archive.read(archive.namelist()[0]))).pages
            print("ZIP: individual PDF verified.", flush=True)
        else:
            assert len(content.decode("utf-8-sig").splitlines()) == 2
            print("CSV: header and score row verified.", flush=True)
    job.delete()


if __name__ == "__main__":
    main()
