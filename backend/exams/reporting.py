"""Trusted HTML-to-PDF rendering and private export job processing."""

import base64
import csv
import html
import io
import json
import math
import mimetypes
import re
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo
from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from .models import ExportJob, Media

COLORS = {
    "red": "#c62b3a",
    "yellow": "#e9b51c",
    "green": "#27834a",
    "blue": "#2460ac",
    "pink": "#d9559a",
    "black": "#211d19",
}
from .question_system import NAMES as QUESTION_NAMES
from .question_system import NEW_TYPES, annotation_targets, grading_mode, response_summary
CSS = """
.report-question{break-inside:avoid}.response-paper.compact{min-height:0}
*{box-sizing:border-box}body{font-family:'Exa Sans',sans-serif;color:#211d19;font-size:14px;line-height:1.6;margin:0}h1{font-size:26px;line-height:1.2}h2{font-size:19px;line-height:1.4}h3{font-size:16px}p{margin:4px 0 16px;line-height:1.6}.student{break-before:page}.student:first-child{break-before:auto}.report-header{border-bottom:2px solid #211d19;padding-bottom:16px;margin-bottom:20px}.report-meta{display:flex;gap:24px;flex-wrap:wrap;color:#655e56}.report-question{padding:0 0 20px;margin-bottom:24px;border-bottom:1px solid #ccc}.report-question h2{break-after:avoid}.response-paper{position:relative;width:720px;min-height:240px;padding:16px;background:white;font-family:'Exa Sans',sans-serif;font-size:14px;line-height:1.6}.response-paper p{margin:4px 0 16px;line-height:1.6}.written-response{overflow-wrap:anywhere}.plain-response{white-space:pre-wrap}.question-image{max-width:100%;max-height:380px;object-fit:contain;display:block;margin:0 auto 16px}.readonly-options{display:grid;gap:10px}.readonly-option{display:flex;gap:12px;align-items:center;border:1px solid #cfc9c1;border-radius:8px;padding:12px;min-height:62px;background:white;break-inside:avoid}.readonly-option>span:nth-child(2){flex:1}.readonly-letter{display:inline-flex;align-items:center;justify-content:center;border:1px solid #9b958e;border-radius:50%;width:28px;height:28px;flex-shrink:0;font-weight:600}.response-selected{background:#f0e9df;border:2px solid #5f5145;padding:11px}.response-correct{box-shadow:inset 4px 0 #27834a;border-color:#27834a}.choice-markers{display:grid;gap:2px;text-align:right;width:110px;min-height:34px;align-content:center}.choice-markers small{font-size:11px;color:#514b44}.teacher-ink{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}.feedback{border-left:4px solid #27834a;background:#f2f5ee;padding:12px;margin-top:12px;white-space:pre-wrap}.answer-key,.student-notes{padding:10px;background:#f4f0ea;white-space:pre-wrap}.highlight-note{border-left:3px solid #aaa;padding-left:12px;margin-top:8px}.provisional{background:#fff1cf;padding:12px;border:1px solid #a87c18}.credential{border:1px dashed #aaa;border-radius:12px;padding:20px;margin:16px 0;break-inside:avoid}.credential code{display:block;overflow-wrap:anywhere;font-size:13px}.credential img{width:180px}.essay-align-left{text-align:left}.essay-align-center{text-align:center}.essay-align-right{text-align:right}mark{background:#ffe996}.highlight-green{background:#c8eacb}.highlight-blue{background:#cae3ff}.highlight-pink{background:#f6d0e6}
"""
CSS += """
.report-option-content{flex:1;overflow-wrap:anywhere}.option-image{display:block;max-width:220px;max-height:150px;object-fit:contain;margin:8px 0}
.report-component{padding:12px;margin:12px 0;border:1px solid #d7cfc5;border-radius:8px}.report-pair{display:flex;gap:16px;align-items:center;padding:10px;border-bottom:1px solid #d7cfc5}.report-pair>div{flex:1}
.report-response-table{border-collapse:collapse;width:100%;margin:14px 0}.report-response-table th,.report-response-table td{border:1px solid #c9bfb2;padding:9px;text-align:left}.report-response-table th{background:#f6f1e9}.report-response-table small{display:block;color:#3e6849}
.report-hot-text{border-radius:3px;padding:2px}.report-hot-text.response-selected{background:#f1d49a}.report-hot-text.response-correct{outline:1px solid #27834a}.report-code{white-space:pre-wrap;overflow-wrap:anywhere;font-family:monospace;padding:12px;background:#f6f1e9}
.report-student-drawing{position:relative;width:100%;background:#fff;border:1px solid #c9bfb2}.report-student-drawing>svg{position:absolute;inset:0;width:100%;height:100%}.report-correct-regions{position:absolute;inset:0;width:100%;height:100%}.report-hotspot{position:relative;display:inline-block;max-width:100%}.report-hotspot>img{display:block;max-width:100%;max-height:420px}.report-hotspot>svg{position:absolute;inset:0;width:100%;height:100%}.report-hotspot-marker{position:absolute;transform:translate(-50%,-50%);width:24px;height:24px;border-radius:50%;background:#211d19;color:white;text-align:center;line-height:24px;border:2px solid white}.report-reference{border:1px solid #c9bfb2;padding:12px;margin-bottom:16px;background:#faf7f2}
"""


def esc(value):
    return html.escape(str(value if value is not None else ""))


def stamp(value, data):
    if not value:
        return "Not submitted"
    name = data.get("report_timezone", "UTC")
    return (
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        .astimezone(ZoneInfo(name))
        .strftime("%Y-%m-%d %H:%M")
        + " ("
        + name
        + ")"
    )


def rich(node):
    if not isinstance(node, dict):
        return ""
    if node.get("type") == "text":
        result = esc(node.get("text", ""))
        for mark in node.get("marks", []):
            tag = {"strong": "strong", "em": "em", "underline": "u", "strike": "s"}.get(
                mark.get("type")
            )
            if tag:
                result = f"<{tag}>{result}</{tag}>"
        return result
    if node.get("type") == "hard_break":
        return "<br>"
    attrs = node.get("attrs", {})
    tag = {
        "doc": "div",
        "paragraph": "p",
        "heading": "h" + str(max(1, min(3, attrs.get("level", 2)))),
        "bullet_list": "ul",
        "ordered_list": "ol",
        "list_item": "li",
        "blockquote": "blockquote",
    }.get(node.get("type"), "div")
    align = attrs.get("textAlign", "left")
    extra = (
        f' class="essay-align-{align}"' if align in ("left", "center", "right") else ""
    )
    if tag == "ol":
        extra += f' start="{int(attrs.get("order", 1))}"'
    return (
        f"<{tag}{extra}>"
        + "".join(rich(child) for child in node.get("content", []))
        + f"</{tag}>"
    )


def drawings(marking):
    paths = []
    for s in marking.get("strokes", []):
        a, b = s["points"][0], s["points"][-1]
        attrs = f'stroke="{COLORS[s["color"]]}" stroke-width="{s["width"] * 720}" vector-effect="non-scaling-stroke" fill="none" opacity="{.35 if s["tool"] == "highlighter" else 1}" stroke-linecap="round" stroke-linejoin="round"'
        if s["tool"] == "rectangle":
            paths.append(
                f'<rect x="{min(a[0],b[0])*1000}" y="{min(a[1],b[1])*1000}" width="{abs(a[0]-b[0])*1000}" height="{abs(a[1]-b[1])*1000}" {attrs}/>'
            )
        elif s["tool"] == "ellipse":
            paths.append(
                f'<ellipse cx="{(a[0]+b[0])*500}" cy="{(a[1]+b[1])*500}" rx="{abs(a[0]-b[0])*500}" ry="{abs(a[1]-b[1])*500}" {attrs}/>'
            )
        else:
            path = " ".join(
                f'{"M" if i == 0 else "L"}{p[0]*1000},{p[1]*1000}'
                for i, p in enumerate(s["points"])
            )
            if s["tool"] == "arrow":
                angle = math.atan2(b[1] - a[1], b[0] - a[0])
                length = 0.025
                path += f" M{(b[0]-length*math.cos(angle-.5))*1000},{(b[1]-length*math.sin(angle-.5))*1000} L{b[0]*1000},{b[1]*1000} L{(b[0]-length*math.cos(angle+.5))*1000},{(b[1]-length*math.sin(angle+.5))*1000}"
            paths.append(f'<path d="{path}" {attrs}/>')
    return (
        '<svg class="teacher-ink" viewBox="0 0 1000 1000" preserveAspectRatio="none">'
        + "".join(paths)
        + "</svg>"
    )


def image_data(path):
    if not isinstance(path, str) or not re.fullmatch(
        r"/api/v1/media/[0-9a-f-]{36}", path
    ):
        return ""
    media = Media.objects.filter(pk=path.rsplit("/", 1)[-1]).first()
    if not media:
        return ""
    with media.file.open("rb") as stream:
        value = base64.b64encode(stream.read()).decode()
    kind = mimetypes.guess_type(media.file.name)[0] or "image/png"
    return f"data:{kind};base64,{value}"


def answer_surface(data, q):
    answer = data["answers"].get(q["id"], "")
    content = ""
    if q.get("image") and q["type"] != "hotspot" and not (q["type"] == "drawing" and q.get("config", {}).get("background") == q["image"]):
        content += f'<img class="question-image" src="{image_data(q["image"])}" alt="Question illustration">'
    if q["type"] in NEW_TYPES:
        from .report_questions import structured_surface
        content += structured_surface(data, q)
    elif q.get("options"):
        content += '<div class="readonly-options">'
        for i, option in enumerate(q["options"]):
            selected = isinstance(answer, list) and i in answer
            correct = i in q.get("correct", [])
            formatted = q.get("option_content", [])
            body = rich(formatted[i]["document"]) if i < len(formatted) and formatted[i].get("document") else esc(option)
            if i < len(formatted) and formatted[i].get("image"):
                body += f'<img class="option-image" src="{image_data(formatted[i]["image"])}" alt="{esc(formatted[i].get("alt", ""))}">'
            content += (
                f'<div class="readonly-option {"response-selected" if selected else ""} {"response-correct" if correct else ""}"><span class="readonly-letter">{chr(65+i)}</span><span>{body}</span><span class="choice-markers">'
                + ("<small>Student selected</small>" if selected else "")
                + ("<small>Correct answer</small>" if correct else "")
                + "</span></div>"
            )
        content += "</div>"
    else:
        if q.get("reference_pdf"):
            from .report_questions import reference_surface
            content += reference_surface(q["reference_pdf"])
        document = data.get("essay_documents", {}).get(q["id"])
        content += (
            '<div class="written-response"><div class="rich-content">'
            + (
                rich(document)
                if document
                else f'<p class="plain-response">{esc(answer) or "No response"}</p>'
            )
            + "</div></div>"
        )
    marking = data.get("teacher_markings", {}).get(q["id"], {})
    return (
        '<div class="response-paper '
        + ("with-ink" if marking.get("strokes") else "compact")
        + '">'
        + content
        + drawings(marking)
        + "</div>"
    )


def report_body(data, kind):
    identity = esc(data["first_name"] + " " + data["last_name"])
    if kind == "recovery":
        body = f'<section class="credential"><h2>{identity}</h2><p>{esc(data["title"])}</p><p>Username: {esc(data.get("username"))}</p><h3>Long recovery code</h3><code>{esc(data["recovery_code"])}</code>'
        if data.get("resume_code"):
            body += f'<h3>Six-digit resume code</h3><code>{esc(data["resume_code"])}</code><p>After teacher release only. Expires: {esc(stamp(data["resume_expires_at"], data) if data.get("resume_expires_at") else "30 minutes after release")}</p>'
        if data.get("qr_image"):
            body += f'<img src="{data["qr_image"]}" alt="Recovery QR"><p>One use. QR expires: {esc(stamp(data["qr_expires_at"], data))}</p>'
        return body + "</section>"
    grades = data.get("grades", {})
    complete = (
        data["status"] == "submitted"
        and bool(grades)
        and all(g.get("score") is not None for g in grades.values())
    )
    score = sum(g.get("score") or 0 for g in grades.values())
    result = f'<section class="student"><header class="report-header"><p>ExaTest · Student report</p><h1>{identity}</h1><h2>{esc(data["title"])}</h2><div class="report-meta"><span>Submission {data["submission_version"]}</span><span>{esc(data["status"])}</span><span>{score:g} / {data["total"]:g} points</span><span>{esc(stamp(data.get("submitted_at"), data))}</span></div></header>'
    if not complete:
        result += '<p class="provisional">Provisional: this work is not submitted or grading is incomplete.</p>'
    for i, q in enumerate(data["questions"]):
        grade = grades.get(q["id"], {})
        mark = grade.get("score")
        result += (
            f'<article class="report-question"><h2>{i+1}. {esc(q["prompt"])}</h2><p>{QUESTION_NAMES[q["type"]]} · {"Ungraded response (excluded from totals)" if grading_mode(q) == "ungraded" else ("Awaiting grading" if mark is None else format(mark, "g")) + " / " + format(q["points"], "g") + " points"}</p>'
            + answer_surface(data, q)
        )
        key = q.get("accepted") or ([q["answer"]] if "answer" in q else [])
        if key:
            result += (
                '<p class="answer-key">Correct / accepted: '
                + esc("; ".join(str(v) for v in key))
                + "</p>"
            )
        if grade.get("feedback"):
            result += (
                '<div class="feedback"><strong>Teacher feedback</strong><br>'
                + esc(grade["feedback"])
                + "</div>"
            )
        note = data.get("annotations", {}).get(q["id"], {})
        if note.get("note"):
            result += (
                '<p class="student-notes"><strong>Student note:</strong> '
                + esc(note["note"])
                + "</p>"
            )
        for h in note.get("highlights", []):
            text = annotation_targets(q).get(h["target"], "")
            result += f'<div class="highlight-note"><strong>Student highlight</strong> <mark class="highlight-{esc(h["color"])}">{esc(text[h["start"]:h["end"]])}</mark> {esc(h.get("note", ""))}</div>'
        answer = data["answers"].get(q["id"], "")
        text = response_summary(q, answer)
        for h in (
            data.get("teacher_markings", {}).get(q["id"], {}).get("highlights", [])
        ):
            result += f'<div class="highlight-note"><strong>Teacher highlight</strong> <mark class="highlight-{esc(h["color"])}">{esc(text[h["start"]:h["end"]])}</mark> {esc(h.get("note", ""))}</div>'
        result += "</article>"
    return result + "</section>"


def report_html(data, kind):
    fonts = ""
    for weight in (400, 500, 600):
        paths = [
            settings.BASE_DIR / "export_assets" / f"general-sans-{weight}.woff2",
            settings.BASE_DIR.parent
            / f"frontend/src/assets/general-sans-{weight}.woff2",
        ]
        for path in paths:
            if path.exists():
                encoded = base64.b64encode(path.read_bytes()).decode()
                fonts += (
                    "@font-face{font-family:'Exa Sans';src:url(data:font/woff2;base64,"
                    + encoded
                    + ") format('woff2');font-weight:"
                    + str(weight)
                    + "}"
                )
                break
    return (
        '<!doctype html><html><head><meta charset="utf-8"><title>ExaTest report</title><style>'
        + fonts
        + CSS
        + "</style></head><body>"
        + report_body(data, kind)
        + "</body></html>"
    )


def csv_bytes(rows, kind):
    stream = io.StringIO()
    writer = csv.writer(stream)

    def safe(v):
        v = str(v if v is not None else "")
        return "'" + v if v.startswith(("=", "+", "-", "@", "\t", "\r")) else v

    writer.writerow(
        [
            "First name",
            "Last name",
            "Username",
            "Long recovery code",
            "Resume code",
            "Resume expiry",
        ]
        if kind == "recovery"
        else [
            "Student",
            "Attempt",
            "Submission",
            "Status",
            "Score",
            "Total",
            "Grading complete",
        ]
    )
    for d in rows:
        grades = d.get("grades", {})
        values = (
            [
                d["first_name"],
                d["last_name"],
                d.get("username"),
                d["recovery_code"],
                d.get("resume_code"),
                d.get("resume_expires_at"),
            ]
            if kind == "recovery"
            else [
                d["first_name"] + " " + d["last_name"],
                d["id"],
                d["submission_version"],
                d["status"],
                sum(g.get("score") or 0 for g in grades.values()),
                d["total"],
                d["status"] == "submitted"
                and bool(grades)
                and all(g.get("score") is not None for g in grades.values()),
            ]
        )
        writer.writerow([safe(v) for v in values])
    return stream.getvalue().encode("utf-8-sig")


class Cancelled(Exception):
    pass


def process_job(job):
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from queue import Queue
    from pypdf import PdfWriter

    from .access import export_allowed

    def progress(i):
        if not export_allowed(job):
            raise Cancelled()
        if ExportJob.objects.filter(pk=job.pk, cancel_requested=True).exists():
            raise Cancelled()
        ExportJob.objects.filter(pk=job.pk).update(
            processed=i, updated_at=timezone.now()
        )

    if job.format == "csv":
        progress(job.total)
        return csv_bytes(job.snapshot, job.kind), "csv"
    # Playwright's sync facade runs an event loop. Keep it off the Django ORM thread.
    inputs, outputs = Queue(), Queue()

    def renderer():
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    context = browser.new_context(java_script_enabled=False)
                    context.route(
                        "**/*",
                        lambda route: (
                            route.abort()
                            if not route.request.url.startswith("data:")
                            else route.continue_()
                        ),
                    )
                    while True:
                        item = inputs.get()
                        if item is None:
                            return
                        content, path, footer = item
                        page = context.new_page()
                        try:
                            page.set_content(content, wait_until="load", timeout=30000)
                            page.evaluate("""async () => {
                                await Promise.race([
                                    document.fonts.ready,
                                    new Promise((_, reject) => setTimeout(() => reject(new Error('Font loading timed out')), 15000))
                                ]);
                            }""")
                            page.pdf(
                                path=str(path),
                                format="A4",
                                print_background=True,
                                margin={
                                    "top": "10mm",
                                    "bottom": "14mm",
                                    "left": "9mm",
                                    "right": "9mm",
                                },
                                display_header_footer=True,
                                header_template="<span></span>",
                                footer_template=footer,
                            )
                            outputs.put(None)
                        except Exception as error:
                            outputs.put(error)
                        finally:
                            page.close()
                finally:
                    browser.close()
        except Exception as error:
            outputs.put(error)

    with tempfile.TemporaryDirectory(
        prefix="exatest-export-"
    ) as directory, ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(renderer)
        try:
            files = []
            for i, data in enumerate(job.snapshot):
                progress(i)
                content = report_html(data, job.kind)
                name = re.sub(r"[^\w.-]+", "-", data["first_name"] + "-" + data["last_name"]).strip("-._")[:80] or "student"
                path = (
                    Path(directory)
                    / f"{i+1:03d}-{name}-submission-{data.get('submission_version', 1)}.pdf"
                )
                label = esc((data["first_name"] + " " + data["last_name"])[:80])
                version = "Recovery card" if job.kind == "recovery" else f"Submission {data['submission_version']}"
                footer = f'<div style="font-size:9px;width:100%;text-align:center;color:#777;white-space:nowrap;overflow:hidden;padding:0 10mm">{label} · {version} · <span class="pageNumber"></span> / <span class="totalPages"></span></div>'
                inputs.put((content, path, footer))
                error = outputs.get(timeout=90)
                if error:
                    raise error
                files.append(path)
                progress(i + 1)
            if job.format == "zip":
                result = io.BytesIO()
                with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
                    for path in files:
                        archive.write(path, path.name)
                return result.getvalue(), "zip"
            writer = PdfWriter()
            for path in files:
                writer.append(str(path))
            result = io.BytesIO()
            writer.write(result)
            writer.close()
            return result.getvalue(), "pdf"
        finally:
            inputs.put(None)
            future.result(timeout=100)


def run_next():
    now = timezone.now()
    for expired in ExportJob.objects.filter(expires_at__lte=now).exclude(
        status="expired"
    ):
        if expired.file:
            expired.file.delete(save=False)
        expired.snapshot = []
        expired.status = "expired"
        expired.save(update_fields=["snapshot", "status", "file", "updated_at"])
    ExportJob.objects.filter(
        status="rendering",
        updated_at__lt=now - timedelta(minutes=5),
        expires_at__gt=now,
    ).update(status="queued")
    with transaction.atomic():
        query = (
            ExportJob.objects.filter(status="queued", expires_at__gt=now)
            .order_by("created_at")
            .select_for_update(skip_locked=True)
        )
        job = query.first()
        if not job:
            return False
        if job.cancel_requested:
            job.status = "cancelled"
            job.save()
            return True
        job.status = "rendering"
        job.save(update_fields=["status", "updated_at"])
    try:
        result, extension = process_job(job)
        with transaction.atomic():
            current = ExportJob.objects.select_for_update().get(pk=job.pk)
            if current.cancel_requested or timezone.now() >= current.expires_at:
                raise Cancelled()
            from .access import export_allowed
            if not export_allowed(current):
                raise Cancelled()
            current.file.save(f"{job.pk}.{extension}", ContentFile(result), save=False)
            current.status = "ready"
            current.processed = current.total
            current.save()
            from .notifications import put
            put(current.owner, f"export:{current.pk}", "export", "Export ready", f"Your {current.kind} export for {current.delivery.title} is ready.", "deliveries", str(current.delivery_id), required_permission="export_recovery" if current.kind == "recovery" else "export_reports")
    except Cancelled:
        ExportJob.objects.filter(pk=job.pk).update(
            status="cancelled", updated_at=timezone.now()
        )
    except Exception:
        from .notifications import put
        put(job.owner, f"export:{job.pk}", "export", "Export failed", f"Your {job.kind} export could not be prepared. Open exports to retry.", "deliveries", str(job.delivery_id), required_permission="export_recovery" if job.kind == "recovery" else "export_reports")
        # Exception text can contain filesystem paths or credentials. Keep failures generic.
        ExportJob.objects.filter(pk=job.pk).update(
            status="failed",
            error="Report rendering failed. Retry the export or check the export worker installation.",
            updated_at=timezone.now(),
        )
    return True
