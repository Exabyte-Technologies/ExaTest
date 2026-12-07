"""Static, escaped report surfaces for structured responses (no external fetches)."""

from django.conf import settings
from .models import AuthorAsset, ResponseAsset
from .question_system import response_summary


def structured_surface(data, q):
    from .reporting import esc, image_data, rich, drawings
    import base64

    cfg, key = q.get("config", {}), q.get("key", {})
    answer = data["answers"].get(q["id"], {})
    if not isinstance(answer, dict):
        answer = {}
    kind = q["type"]

    def option(v):
        return (
            '<div class="report-option-content">'
            + (rich(v["document"]) if v.get("document") else esc(v.get("text", "")))
            + (
                f'<img class="option-image" src="{image_data(v["image"])}" alt="{esc(v.get("alt", ""))}">'
                if v.get("image")
                else ""
            )
            + "</div>"
        )

    pool = sum(
        (
            cfg.get(field, [])
            for field in (
                "options",
                "items",
                "left",
                "right",
                "rows",
                "columns",
                "categories",
                "bank",
            )
        ),
        [],
    )
    for value in cfg.get("blanks", []) + cfg.get("cells", []):
        pool.extend(value.get("options", []))
    by_id = {v["id"]: v for v in pool}

    def label(ident):
        return (
            option(by_id[ident])
            if ident in by_id
            else esc("N/A" if ident == "na" else ident)
        )

    def choices(options, selected, correct):
        return (
            '<div class="readonly-options">'
            + "".join(
                f'<div class="readonly-option {"response-selected" if v["id"] in selected else ""} {"response-correct" if v["id"] in correct else ""}"><span class="readonly-letter">{chr(65+i)}</span>{option(v)}<span class="choice-markers">'
                + ("<small>Student selected</small>" if v["id"] in selected else "")
                + ("<small>Correct answer</small>" if v["id"] in correct else "")
                + "</span></div>"
                for i, v in enumerate(options)
            )
            + "</div>"
        )

    def accepted(value):
        if isinstance(value, str):
            return label(value)
        if isinstance(value, dict):
            return (
                esc(" or ".join(value["accepted"]))
                if "accepted" in value
                else esc(f"{value.get('value', '')} ± {value.get('tolerance', 0)}")
            )
        return "Not configured"

    if kind == "dropdown":
        return choices(
            cfg.get("options", []), answer.get("selected", []), key.get("selected", [])
        )
    if kind == "ordering":
        actual = answer.get("order", [])
        return (
            "<h3>Submitted order</h3><ol>"
            + "".join("<li>" + label(v) + "</li>" for v in actual)
            + "</ol><h3>Correct order</h3><ol>"
            + "".join("<li>" + label(v) + "</li>" for v in key.get("order", []))
            + "</ol>"
        )
    if kind == "matching":
        return (
            "<h3>Submitted matches</h3>"
            + "".join(
                '<div class="report-pair">'
                + label(a)
                + "<span>→</span>"
                + label(b)
                + "</div>"
                for a, b in answer.get("links", [])
            )
            + "<h3>Correct matches</h3>"
            + "".join(
                '<div class="report-pair">'
                + label(a)
                + "<span>→</span>"
                + label(b)
                + "</div>"
                for a, b in key.get("links", [])
            )
        )
    if kind == "cloze":
        values = answer.get("values", {})
        body = '<p class="plain-response">' + esc(cfg.get("passage", "")) + "</p>"
        for blank in cfg.get("blanks", []):
            ident, value = blank["id"], values.get(blank["id"], "")
            body += (
                '<section class="report-component"><h3>' + esc(blank["label"]) + "</h3>"
            )
            if cfg.get("mode", "text") == "text":
                body += (
                    "<p>Student: "
                    + esc(value or "No response")
                    + "</p><p>Accepted: "
                    + accepted(key.get("values", {}).get(ident))
                    + "</p>"
                )
            else:
                correct = key.get("values", {}).get(ident)
                body += choices(
                    (
                        cfg.get("bank", [])
                        if cfg["mode"] == "wordbank"
                        else blank.get("options", [])
                    ),
                    [value] if value else [],
                    [correct] if correct else [],
                )
            body += "</section>"
        return body
    if kind in ("likert", "table"):
        values = answer.get("values", {})
        body = (
            '<table class="report-response-table"><thead><tr><th>Statement / row</th>'
            + "".join("<th>" + option(c) + "</th>" for c in cfg.get("columns", []))
            + ("<th>N/A</th>" if kind == "likert" and cfg.get("allow_na") else "")
            + "</tr></thead><tbody>"
        )
        for row in cfg.get("rows", []):
            body += "<tr><th>" + option(row) + "</th>"
            columns = cfg.get("columns", []) + (
                [{"id": "na", "text": "N/A"}]
                if kind == "likert" and cfg.get("allow_na")
                else []
            )
            for column in columns:
                if kind == "likert":
                    ident = row["id"]
                    body += (
                        "<td>"
                        + (
                            "<strong>Selected</strong>"
                            if values.get(ident) == column["id"]
                            else "—"
                        )
                        + (
                            "<small>Correct</small>"
                            if key.get("values", {}).get(ident) == column["id"]
                            else ""
                        )
                        + "</td>"
                    )
                else:
                    cell = next(
                        (
                            c
                            for c in cfg.get("cells", [])
                            if c["row_id"] == row["id"]
                            and c["column_id"] == column["id"]
                        ),
                        None,
                    )
                    if not cell:
                        body += "<td></td>"
                    elif not cell.get("editable", True):
                        body += (
                            "<td>"
                            + (option(cell["content"]) if cell.get("content") else "")
                            + "</td>"
                        )
                    else:
                        value = values.get(cell["id"], "")
                        correct = key.get("values", {}).get(cell["id"])
                        if cell.get("kind") == "dropdown":
                            body += (
                                "<td>"
                                + choices(
                                    cell.get("options", []),
                                    [value] if value else [],
                                    [correct] if isinstance(correct, str) else [],
                                )
                                + "</td>"
                            )
                        else:
                            body += (
                                "<td>"
                                + esc(value or "No response")
                                + (
                                    "<small>Accepted: " + accepted(correct) + "</small>"
                                    if correct is not None
                                    else ""
                                )
                                + "</td>"
                            )
            body += "</tr>"
        return body + "</tbody></table>"
    if kind == "classification":
        return "".join(
            '<section class="report-component">'
            + option(item)
            + "<p>Student categories: "
            + ", ".join(
                label(v) for v in answer.get("assignments", {}).get(item["id"], [])
            )
            + "</p><p>Correct categories: "
            + ", ".join(
                label(v) for v in key.get("assignments", {}).get(item["id"], [])
            )
            + "</p></section>"
            for item in cfg.get("items", [])
        )
    if kind == "hot_text":
        text, offset, body = cfg.get("passage", ""), 0, ""
        for span in sorted(cfg.get("spans", []), key=lambda s: s["start"]):
            selected, correct = span["id"] in answer.get("selected", []), span[
                "id"
            ] in key.get("selected", [])
            body += (
                esc(text[offset : span["start"]])
                + f'<span class="report-hot-text {"response-selected" if selected else ""} {"response-correct" if correct else ""}">'
                + esc(text[span["start"] : span["end"]])
                + (" <small>(selected)</small>" if selected else "")
                + (" <small>(correct)</small>" if correct else "")
                + "</span>"
            )
            offset = span["end"]
        return '<p class="plain-response">' + body + esc(text[offset:]) + "</p>"
    if kind == "drawing":
        background = (
            f'<image href="{image_data(cfg["background"])}" width="1000" height="1000" preserveAspectRatio="none"/>'
            if cfg.get("background")
            else ""
        )
        strokes = [
            {
                **s,
                "tool": "pen" if s["tool"] == "line" else s["tool"],
                "width": s["width"] / 720,
                "points": (
                    [s["points"][0], s["points"][-1]]
                    if s["tool"] == "line"
                    else s["points"]
                ),
            }
            for s in answer.get("strokes", [])
        ]
        ink = drawings({"strokes": strokes})
        grid = ""
        if cfg.get("grid") in ("lined", "square"):
            grid = (
                '<defs><pattern id="grid-'
                + q["id"]
                + '" width="35" height="45" patternUnits="userSpaceOnUse"><path d="M0 0H35'
                + (" M0 0V45" if cfg["grid"] == "square" else "")
                + '" stroke="#d8d0c5" stroke-width="1" fill="none"/></pattern></defs><rect width="1000" height="1000" fill="url(#grid-'
                + q["id"]
                + ')"/>'
            )
        return f'<div class="report-student-drawing" style="aspect-ratio:{cfg.get("width",1000)}/{cfg.get("height",700)}"><svg viewBox="0 0 1000 1000" preserveAspectRatio="none">{grid}{background}</svg>{ink}</div>'
    if kind == "hotspot":
        regions = ""
        for region in key.get("regions", []):
            pts = region["points"]
            if region["shape"] == "polygon":
                regions += (
                    '<polygon points="'
                    + " ".join(f"{x*1000},{y*1000}" for x, y in pts)
                    + '"/>'
                )
            else:
                x1, y1 = pts[0]
                x2, y2 = pts[1]
                if region["shape"] == "rect":
                    regions += f'<rect x="{min(x1,x2)*1000}" y="{min(y1,y2)*1000}" width="{abs(x2-x1)*1000}" height="{abs(y2-y1)*1000}"/>'
                else:
                    regions += f'<ellipse cx="{(x1+x2)*500}" cy="{(y1+y2)*500}" rx="{abs(x2-x1)*500}" ry="{abs(y2-y1)*500}"/>'
        overlay = (
            '<svg class="report-correct-regions" viewBox="0 0 1000 1000" preserveAspectRatio="none"><g fill="#27834a" fill-opacity=".15" stroke="#27834a" stroke-width="3">'
            + regions
            + "</g></svg>"
        )
        markers = "".join(
            f'<span class="report-hotspot-marker" style="left:{p[0]*100}%;top:{p[1]*100}%">{i+1}</span>'
            for i, p in enumerate(answer.get("points", []))
        )
        return f'<div class="report-hotspot"><img src="{image_data(q["image"])}" alt="{esc(cfg.get("alt", ""))}">{overlay}{markers}</div><p>Green areas show correct regions. {esc(response_summary(q, answer))}</p>'
    if kind in ("audio", "video", "file_upload"):
        body = ""
        rows = ResponseAsset.objects.filter(
            pk__in=answer.get("files", []), attempt_id=data["id"], question_id=q["id"]
        )
        for asset in rows:
            link = (
                settings.PUBLIC_ORIGIN + f"/api/v1/response-assets/{asset.pk}/content"
            )
            body += (
                '<section class="report-component"><h3>'
                + esc(asset.name)
                + "</h3><p>"
                + esc(asset.state)
                + (f" · {asset.duration:.1f} seconds" if asset.duration else "")
                + f' · {asset.received:,} bytes</p><p><a href="{esc(link)}">Open protected original (teacher sign-in required)</a></p>'
                + ("<p>" + esc(asset.error) + "</p>" if asset.error else "")
                + "</section>"
            )
        return body or "<p>No attachment submitted</p>"
    if kind == "coding":
        language = cfg.get("language", {})
        return (
            "<p>"
            + esc(language.get("name", ""))
            + " "
            + esc(language.get("version", ""))
            + '</p><pre class="report-code">'
            + esc(answer.get("source", ""))
            + "</pre>"
        )
    if kind == "slider":
        return (
            "<p>Student value: "
            + esc(response_summary(q, answer) if answer else "No response")
            + "</p><p>Accepted: "
            + (
                esc(f"{key['value']} ± {key.get('tolerance',0)}")
                if "value" in key
                else (
                    esc(f"{key['min']} to {key['max']}")
                    if "min" in key
                    else "Ungraded opinion"
                )
            )
            + "</p>"
        )
    return "<p>No response</p>"


def reference_surface(url):
    from .reporting import esc
    import base64

    asset = AuthorAsset.objects.filter(pk=url.rsplit("/", 1)[-1]).first()
    if not asset:
        return ""
    preview = ""
    if asset.preview_files:
        with asset.file.storage.open(asset.preview_files[0]["file"], "rb") as stream:
            preview = (
                '<img class="question-image" alt="Reference PDF first page" src="data:image/jpeg;base64,'
                + base64.b64encode(stream.read()).decode()
                + '">'
            )
    return (
        '<aside class="report-reference"><h3>Essay reference</h3><p>'
        + esc(asset.name)
        + f' · {asset.pages} pages</p>{preview}<p><a href="{esc(settings.PUBLIC_ORIGIN + url)}">Open protected reference PDF</a></p></aside>'
    )
