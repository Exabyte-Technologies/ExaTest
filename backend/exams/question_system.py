"""Version 2 question definitions, public projections and structured responses.

Published snapshots are immutable. Legacy questions/answers are handled by domain;
this module never upgrades a snapshot or infers answer keys
from student data.
"""

from django.conf import settings
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import json
import math
import re
import uuid

from rest_framework.exceptions import ValidationError
from .working_tools import essay_text


NAMES = {
    "mcq": "Multiple choice",
    "multiple_select": "Multiple select",
    "true_false": "True or false",
    "blank": "Text answers",
    "short": "Short answer",
    "essay": "Essay",
    "numerical": "Numerical input",
    "cloze": "Fill in the blank",
    "dropdown": "Dropdown",
    "ordering": "Ordered list",
    "hotspot": "Hotspot",
    "matching": "Matching",
    "file_upload": "File upload",
    "likert": "Likert table",
    "table": "Fill in a table",
    "classification": "Classification",
    "hot_text": "Hot text",
    "drawing": "Canvas drawing",
    "coding": "Coding IDE",
    "audio": "Audio recording",
    "video": "Video recording",
    "slider": "Slider",
}
NEW_TYPES = tuple(list(NAMES)[7:])
MANUAL_TYPES = ("short", "essay", "file_upload", "drawing", "coding", "audio", "video")
PUBLIC_CONFIG = {
    "cloze": {"passage", "mode", "blanks", "bank", "reuse"},
    "dropdown": {"options", "multiple", "min_selections", "max_selections"},
    "ordering": {"items", "shuffle"},
    "hotspot": {"alt", "max_selections"},
    "matching": {"left", "right", "mode", "shuffle"},
    "file_upload": {"accepted_types", "max_files", "max_size_mb"},
    "likert": {"rows", "columns", "allow_na"},
    "table": {"rows", "columns", "cells"},
    "classification": {"items", "categories", "multiple"},
    "hot_text": {"passage", "spans", "max_selections"},
    "drawing": {"background", "background_alt", "grid", "width", "height"},
    "coding": {"language", "starter_code", "stdin"},
    "audio": {"max_seconds", "max_size_mb", "allow_upload"},
    "video": {"max_seconds", "max_size_mb", "allow_upload"},
    "slider": {"min", "max", "step", "labels", "display_value"},
}
FILE_TYPES = ("pdf", "png", "jpg", "jpeg", "webp", "txt", "csv", "docx", "xlsx", "pptx")
IMAGE_RE = re.compile(r"/api/v1/media/[0-9a-f-]{36}\Z")
ASSET_RE = re.compile(r"/api/v1/assets/[0-9a-f-]{36}\Z")


def need(condition, message):
    if not condition:
        raise ValidationError(message)


def uid(value):
    try:
        need(isinstance(value, str), "Identifiers must be UUID strings.")
        uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        raise ValidationError("Identifiers must be UUID strings.")
    return value


def text(value, limit=20000):
    need(
        isinstance(value, str) and len(value) <= limit,
        f"Text must be at most {limit:,} characters.",
    )
    return value


def number(value):
    try:
        need(not isinstance(value, bool), "Use a finite number.")
        result = Decimal(str(value))
        need(result.is_finite(), "Use a finite number.")
        return result
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError("Use a finite number.")


def integer(value, low, high):
    need(
        type(value) is int and low <= value <= high,
        f"Use an integer from {low} to {high}.",
    )
    return value


def boolean(value):
    need(type(value) is bool, "Use a boolean setting.")


def identifier_list(value, allowed, maximum=200):
    need(isinstance(value, list) and len(value) <= maximum, "Invalid selection list.")
    need(all(isinstance(v, str) and v in allowed for v in value), "Unknown selection.")
    need(len(set(value)) == len(value), "Selections must be unique.")
    return value


def content(value, publish=False):
    need(
        isinstance(value, dict)
        and not set(value) - {"id", "text", "document", "image", "alt"},
        "Invalid rich content.",
    )
    uid(value.get("id"))
    text(value.get("text", ""), 10000)
    if value.get("document") is not None:
        value["text"] = essay_text(value["document"])
        text(value["text"], 10000)
    if value.get("image"):
        need(
            isinstance(value["image"], str) and IMAGE_RE.fullmatch(value["image"]),
            "Use an uploaded option image.",
        )
        text(value.get("alt", ""), 500)
        need(
            not publish or value.get("alt", "").strip(),
            "Describe option images with alternative text.",
        )
    need(
        not publish or value.get("text", "").strip() or value.get("image"),
        "Every option needs text or an image.",
    )
    return value["id"]


def contents(value, publish=False, minimum=1, maximum=100):
    need(
        isinstance(value, list)
        and (minimum if publish else 0) <= len(value) <= maximum,
        "Invalid number of options.",
    )
    ids = [content(v, publish) for v in value]
    need(len(ids) == len(set(ids)), "Option identifiers must be unique.")
    return set(ids)


def grading_mode(q):
    return q.get(
        "grading_mode",
        (
            "ungraded"
            if q["type"] in ("likert", "slider")
            else "manual" if q["type"] in MANUAL_TYPES else "auto"
        ),
    )


def validate_common(q, publish=False):
    if "rubric" in q:
        text(q["rubric"], 20000)
    mode = grading_mode(q)
    need(
        mode in ("auto", "manual", "ungraded"),
        "Choose automatic, manual or ungraded marking.",
    )
    need(
        q["type"] not in MANUAL_TYPES or mode != "auto",
        "This response type requires teacher marking.",
    )
    boolean(q.get("partial_credit", False))
    if q.get("schema_version") is not None:
        need(
            type(q["schema_version"]) is int and q["schema_version"] in (1, 2),
            "Unsupported question schema.",
        )
    if q.get("option_content") is not None:
        contents(q["option_content"], publish, 2, 20)
        need(
            len(q["option_content"]) == len(q.get("options", [])),
            "Option formatting must match the answer options.",
        )
        need(
            all(
                v.get("text", "") == s
                for v, s in zip(q["option_content"], q["options"])
            ),
            "Option text and formatting must agree.",
        )
    if q.get("reference_pdf"):
        need(
            q["type"] == "essay"
            and isinstance(q["reference_pdf"], str)
            and ASSET_RE.fullmatch(q["reference_pdf"]),
            "Use a PDF uploaded to this essay's test.",
        )


def validate_question(q, publish=False):
    kind = q["type"]
    need(q.get("schema_version") == 2, "New question types require schema version 2.")
    cfg, key = q.get("config", {}), q.get("key", {})
    need(
        isinstance(cfg, dict) and not set(cfg) - PUBLIC_CONFIG[kind],
        "Unsupported question settings.",
    )
    allowed_keys = {
        "dropdown": {"selected"},
        "cloze": {"values"},
        "ordering": {"order"},
        "hotspot": {"regions"},
        "matching": {"links"},
        "likert": {"values"},
        "table": {"values"},
        "classification": {"assignments"},
        "hot_text": {"selected"},
        "slider": {"min", "max", "value", "tolerance"},
    }.get(kind, set())
    need(
        isinstance(key, dict) and not set(key) - allowed_keys,
        "Invalid answer key fields.",
    )
    q["config"], q["key"] = cfg, key
    keyed = publish and grading_mode(q) == "auto"
    if kind == "dropdown":
        ids = contents(cfg.get("options", []), publish, 2)
        boolean(cfg.get("multiple", False))
        maximum = integer(cfg.get("max_selections", max(1, len(ids))), 1, 100)
        minimum = integer(cfg.get("min_selections", 1), 0, maximum)
        correct = identifier_list(key.get("selected", []), ids)
        need(
            not keyed or minimum <= len(correct) <= maximum and bool(correct),
            "Set valid correct dropdown options.",
        )
        need(
            cfg.get("multiple", False) or len(correct) <= 1,
            "Single dropdowns need one correct option.",
        )
    elif kind == "cloze":
        passage = text(cfg.get("passage", ""))
        need(
            cfg.get("mode", "text") in ("text", "dropdown", "wordbank"),
            "Choose a blank response mode.",
        )
        boolean(cfg.get("reuse", False))
        blanks = cfg.get("blanks", [])
        need(
            isinstance(blanks, list) and len(blanks) <= 100 and (not publish or blanks),
            "Add at least one blank.",
        )
        bank = contents(
            cfg.get("bank", []), publish and cfg.get("mode") == "wordbank", 1
        )
        seen, labels, bank_keys = set(), set(), []
        values = key.get("values", {})
        need(isinstance(values, dict), "Invalid blank answer key.")
        for blank in blanks:
            need(
                isinstance(blank, dict) and not set(blank) - {"id", "label", "options"},
                "Invalid blank.",
            )
            ident = uid(blank.get("id"))
            label = text(blank.get("label", ""), 64)
            need(
                re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", label)
                and ident not in seen
                and label not in labels,
                "Use unique blank labels beginning with a letter.",
            )
            seen.add(ident)
            labels.add(label)
            need(
                not publish or passage.count("{{" + label + "}}") == 1,
                "Insert each blank label exactly once in the passage.",
            )
            options = contents(
                blank.get("options", []), publish and cfg.get("mode") == "dropdown", 2
            )
            answer = values.get(ident)
            if answer is not None or keyed:
                if cfg.get("mode", "text") == "text":
                    text_key(answer, keyed)
                else:
                    allowed = bank if cfg.get("mode") == "wordbank" else options
                    need(
                        isinstance(answer, str) and answer in allowed,
                        "Choose a valid answer for each blank.",
                    )
                    bank_keys.append(answer)
        need(set(values).issubset(seen), "Unknown blank in answer key.")
        need(
            not publish or set(re.findall(r"\{\{([^{}]+)\}\}", passage)) == labels,
            "Passage placeholders must match the configured blanks.",
        )
        need(
            cfg.get("mode") != "wordbank"
            or cfg.get("reuse", False)
            or len(set(bank_keys)) == len(bank_keys),
            "Enable bank reuse when blanks share an answer.",
        )
    elif kind == "ordering":
        ids = contents(cfg.get("items", []), publish, 2)
        boolean(cfg.get("shuffle", True))
        order = identifier_list(key.get("order", []), ids)
        need(not keyed or set(order) == ids, "Set the complete correct order.")
    elif kind == "hotspot":
        need(not publish or bool(q.get("image")), "Upload an image for the hotspot.")
        text(cfg.get("alt", ""), 1000)
        need(not publish or cfg.get("alt", "").strip(), "Describe the hotspot image.")
        integer(cfg.get("max_selections", 1), 1, 100)
        regions = key.get("regions", [])
        need(
            isinstance(regions, list)
            and len(regions) <= 100
            and (not keyed or regions),
            "Draw the correct hotspot regions.",
        )
        ids = set()
        for region in regions:
            need(
                isinstance(region, dict)
                and not set(region) - {"id", "shape", "points"},
                "Invalid hotspot region.",
            )
            ident = uid(region.get("id"))
            need(ident not in ids, "Duplicate hotspot region.")
            ids.add(ident)
            shape = region.get("shape")
            need(shape in ("rect", "ellipse", "polygon"), "Invalid hotspot shape.")
            points(
                region.get("points"),
                3 if shape == "polygon" else 2,
                100 if shape == "polygon" else 2,
            )
            if shape == "polygon":
                vertices = region["points"]
                area = abs(
                    sum(
                        a[0] * b[1] - b[0] * a[1]
                        for a, b in zip(vertices, vertices[1:] + vertices[:1])
                    )
                )
                need(area > 1e-8, "Hotspot polygons must enclose an area.")
            if shape != "polygon":
                a, b = region["points"]
                need(
                    a[0] != b[0] and a[1] != b[1], "Hotspot regions must have an area."
                )
        need(
            not keyed or len(regions) <= cfg.get("max_selections", 1),
            "Allow enough markers for all correct regions.",
        )
    elif kind == "matching":
        left = contents(cfg.get("left", []), publish)
        right = contents(cfg.get("right", []), publish)
        need(
            cfg.get("mode", "one_to_one")
            in ("one_to_one", "many_to_one", "many_to_many"),
            "Choose matching cardinality.",
        )
        boolean(cfg.get("shuffle", True))
        links(key.get("links", []), left, right, cfg.get("mode", "one_to_one"))
        need(
            not keyed or {p[0] for p in key.get("links", [])} == left,
            "Set a match for each left option.",
        )
    elif kind in ("file_upload", "audio", "video"):
        cap = {
            "video": settings.VIDEO_RESPONSE_LIMIT_MB,
            "audio": settings.AUDIO_RESPONSE_LIMIT_MB,
            "file_upload": settings.FILE_RESPONSE_LIMIT_MB,
        }[kind]
        integer(cfg.get("max_size_mb", cap), 1, cap)
        if kind == "file_upload":
            integer(cfg.get("max_files", 1), 1, 5)
            accepted = cfg.get("accepted_types", ["pdf", "png", "jpg"])
            need(
                isinstance(accepted, list)
                and accepted
                and all(isinstance(t, str) and t in FILE_TYPES for t in accepted),
                "Choose supported upload types.",
            )
        else:
            integer(cfg.get("max_seconds", 300), 1, settings.RECORDING_LIMIT_SECONDS)
            boolean(cfg.get("allow_upload", False))
    elif kind in ("likert", "table"):
        rows = contents(cfg.get("rows", []), publish, 1, 50)
        columns = contents(
            cfg.get("columns", []), publish, 2 if kind == "likert" else 1, 20
        )
        if kind == "likert":
            boolean(cfg.get("allow_na", False))
            values = key.get("values", {})
            need(
                isinstance(values, dict) and set(values).issubset(rows),
                "Invalid row answer key.",
            )
            need(
                all(
                    isinstance(v, str)
                    and v in columns | ({"na"} if cfg.get("allow_na") else set())
                    for v in values.values()
                ),
                "Unknown scale option.",
            )
            need(not keyed or set(values) == rows, "Set an answer for each graded row.")
        else:
            cells = cfg.get("cells", [])
            need(
                isinstance(cells, list) and len(cells) <= 500,
                "Tables support at most 500 cells.",
            )
            seen, coordinates, editable = set(), set(), set()
            values = key.get("values", {})
            need(isinstance(values, dict), "Invalid table answer key.")
            for cell in cells:
                need(
                    isinstance(cell, dict)
                    and not set(cell)
                    - {
                        "id",
                        "row_id",
                        "column_id",
                        "editable",
                        "kind",
                        "content",
                        "options",
                    },
                    "Invalid table cell.",
                )
                ident = uid(cell.get("id"))
                coordinate = (cell.get("row_id"), cell.get("column_id"))
                need(
                    coordinate[0] in rows
                    and coordinate[1] in columns
                    and ident not in seen
                    and coordinate not in coordinates,
                    "Duplicate or unknown table cell.",
                )
                seen.add(ident)
                coordinates.add(coordinate)
                boolean(cell.get("editable", True))
                if cell.get("content") is not None:
                    content(cell["content"], publish and not cell.get("editable", True))
                cell_kind = cell.get("kind", "text")
                need(
                    cell_kind in ("text", "number", "dropdown"),
                    "Choose a table cell response type.",
                )
                options = contents(
                    cell.get("options", []), publish and cell_kind == "dropdown", 2
                )
                if cell.get("editable", True):
                    editable.add(ident)
                    if ident in values or keyed:
                        value = values.get(ident)
                        if cell_kind == "text":
                            text_key(value, keyed)
                        elif cell_kind == "number":
                            numeric_key(value)
                        else:
                            need(
                                isinstance(value, str) and value in options,
                                "Choose a correct table option.",
                            )
            need(
                set(values).issubset(editable),
                "Only editable cells can have answer keys.",
            )
            need(not publish or editable, "Add at least one editable table cell.")
    elif kind == "classification":
        items = contents(cfg.get("items", []), publish)
        categories = contents(cfg.get("categories", []), publish, 2)
        boolean(cfg.get("multiple", False))
        assignments(
            key.get("assignments", {}), items, categories, cfg.get("multiple", False)
        )
        need(
            not keyed
            or set(key.get("assignments", {})) == items
            and all(key["assignments"].values()),
            "Classify each item in the answer key.",
        )
    elif kind == "hot_text":
        passage = text(cfg.get("passage", ""))
        spans = cfg.get("spans", [])
        need(
            isinstance(spans, list) and len(spans) <= 1000,
            "Too many selectable text spans.",
        )
        ids, intervals = set(), []
        for span in spans:
            need(
                isinstance(span, dict) and set(span) == {"id", "start", "end"},
                "Invalid selectable text span.",
            )
            ident = uid(span["id"])
            need(ident not in ids, "Duplicate text span.")
            ids.add(ident)
            start = integer(span["start"], 0, len(passage))
            end = integer(span["end"], start + 1, len(passage))
            need(passage[start:end].strip(), "Selectable spans need text.")
            intervals.append((start, end))
        intervals.sort()
        need(
            all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:])),
            "Selectable spans must not overlap.",
        )
        maximum = integer(cfg.get("max_selections", max(1, len(ids))), 1, 1000)
        selected = identifier_list(key.get("selected", []), ids, 1000)
        need(
            not keyed or 0 < len(selected) <= maximum,
            "Select correct hot text within the selection limit.",
        )
        need(not publish or ids, "Add selectable words or phrases.")
    elif kind == "drawing":
        need(
            cfg.get("grid", "none") in ("none", "lined", "square"),
            "Choose a canvas background grid.",
        )
        if cfg.get("background"):
            need(
                isinstance(cfg["background"], str)
                and IMAGE_RE.fullmatch(cfg["background"]),
                "Use an uploaded canvas background.",
            )
            text(cfg.get("background_alt", ""), 1000)
            need(
                not publish or cfg.get("background_alt", "").strip(),
                "Describe the canvas background.",
            )
        integer(cfg.get("width", 1000), 200, 3000)
        integer(cfg.get("height", 700), 200, 3000)
    elif kind == "coding":
        language = cfg.get("language", {})
        need(
            isinstance(language, dict)
            and not set(language) - {"id", "name", "version"},
            "Invalid coding language.",
        )
        if language or publish:
            integer(language.get("id"), 1, 100000)
            text(language.get("name", ""), 200)
            text(language.get("version", ""), 200)
        text(cfg.get("starter_code", ""), 100000)
        text(cfg.get("stdin", ""), 16000)
    elif kind == "slider":
        low, high = number(cfg.get("min", 0)), number(cfg.get("max", 100))
        need(
            low < high and abs(low) <= Decimal("1e12") and abs(high) <= Decimal("1e12"),
            "Choose an increasing slider range within ±1 trillion.",
        )
        step = cfg.get("step", "any")
        need(
            step == "any" or 0 < number(step) <= high - low,
            "Choose a positive slider step within the range.",
        )
        boolean(cfg.get("display_value", True))
        labels = cfg.get("labels", [])
        need(
            isinstance(labels, list) and len(labels) <= 20,
            "Use at most 20 slider labels.",
        )
        for label in labels:
            need(
                isinstance(label, dict) and set(label) == {"value", "content"},
                "Invalid slider label.",
            )
            need(
                low <= number(label["value"]) <= high,
                "Slider labels must lie within the range.",
            )
            content(label["content"], publish)
        if key or keyed:
            need(
                set(key) in ({"value", "tolerance"}, {"min", "max"}),
                "Use a value/tolerance or an accepted interval.",
            )
            if "value" in key:
                need(
                    low <= number(key["value"]) <= high
                    and number(key["tolerance"]) >= 0,
                    "Invalid slider answer or tolerance.",
                )
            else:
                need(
                    low <= number(key["min"]) <= number(key["max"]) <= high,
                    "Invalid accepted slider interval.",
                )
    validate_common(q, publish)
    need(
        len(json.dumps(q, ensure_ascii=False).encode()) <= 1500000,
        "Question definition is too large.",
    )


def text_key(value, required=True):
    need(
        isinstance(value, dict) and not set(value) - {"accepted", "case_sensitive"},
        "Set accepted text answers.",
    )
    accepted = value.get("accepted", [])
    need(
        isinstance(accepted, list)
        and len(accepted) <= 100
        and (not required or accepted),
        "Provide accepted text answers.",
    )
    for item in accepted:
        need(text(item, 10000).strip(), "Accepted answers cannot be empty.")
    boolean(value.get("case_sensitive", False))


def numeric_key(value):
    need(
        isinstance(value, dict) and set(value) <= {"value", "tolerance"},
        "Set a numerical answer and tolerance.",
    )
    number(value.get("value"))
    need(number(value.get("tolerance", 0)) >= 0, "Tolerance cannot be negative.")


def points(value, minimum=0, maximum=100):
    need(
        isinstance(value, list) and minimum <= len(value) <= maximum,
        "Invalid number of coordinates.",
    )
    for point in value:
        need(
            isinstance(point, list)
            and len(point) == 2
            and all(
                type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1
                for v in point
            ),
            "Coordinates must be between zero and one.",
        )


def links(value, left, right, mode):
    need(isinstance(value, list) and len(value) <= 10000, "Invalid matching links.")
    seen, used_left, used_right = set(), set(), set()
    for pair in value:
        need(
            isinstance(pair, list)
            and len(pair) == 2
            and all(isinstance(x, str) for x in pair),
            "Invalid matching link.",
        )
        a, b = pair
        need(
            a in left and b in right and (a, b) not in seen,
            "Unknown or duplicate matching link.",
        )
        need(
            mode == "many_to_many" or a not in used_left,
            "Each left option may have only one match.",
        )
        need(
            mode != "one_to_one" or b not in used_right,
            "Each right option may have only one match.",
        )
        used_left.add(a)
        used_right.add(b)
        seen.add((a, b))


def assignments(value, items, categories, multiple):
    need(
        isinstance(value, dict) and set(value).issubset(items),
        "Unknown classification item.",
    )
    for selected in value.values():
        identifier_list(selected, categories)
        need(
            multiple or len(selected) <= 1, "Each item may belong to only one category."
        )


def validate_answer(q, answer):
    kind, cfg = q["type"], q["config"]
    fields = {
        "dropdown": "selected",
        "ordering": "order",
        "cloze": "values",
        "matching": "links",
        "hotspot": "points",
        "file_upload": "files",
        "audio": "files",
        "video": "files",
        "likert": "values",
        "table": "values",
        "classification": "assignments",
        "hot_text": "selected",
        "drawing": "strokes",
        "coding": "source",
        "slider": "value",
    }
    field = fields[kind]
    need(
        isinstance(answer, dict)
        and set(answer) == {"kind", field}
        and answer["kind"] == kind,
        "Invalid structured response.",
    )
    value = answer[field]
    ids = lambda name: {x["id"] for x in cfg.get(name, [])}
    if kind in ("dropdown", "ordering", "hot_text"):
        allowed = ids(
            "options"
            if kind == "dropdown"
            else "items" if kind == "ordering" else "spans"
        )
        identifier_list(value, allowed, 1000)
        maximum = (
            cfg.get("max_selections", len(allowed))
            if kind != "ordering"
            else len(allowed)
        )
        need(
            len(value) <= maximum
            and (kind != "dropdown" or cfg.get("multiple", False) or len(value) <= 1),
            "Too many selections.",
        )
    elif kind == "cloze":
        blanks = {v["id"]: v for v in cfg["blanks"]}
        need(
            isinstance(value, dict) and set(value).issubset(blanks),
            "Unknown blank response.",
        )
        for ident, item in value.items():
            text(item, 10000)
            if cfg.get("mode", "text") != "text" and item:
                allowed = (
                    ids("bank")
                    if cfg["mode"] == "wordbank"
                    else {o["id"] for o in blanks[ident].get("options", [])}
                )
                need(item in allowed, "Unknown blank option.")
        selected = [v for v in value.values() if v]
        need(
            cfg.get("mode") != "wordbank"
            or cfg.get("reuse", False)
            or len(selected) == len(set(selected)),
            "This word bank does not allow reuse.",
        )
    elif kind == "matching":
        links(value, ids("left"), ids("right"), cfg.get("mode", "one_to_one"))
    elif kind == "hotspot":
        points(value, 0, cfg.get("max_selections", 1))
    elif kind in ("file_upload", "audio", "video"):
        need(
            isinstance(value, list)
            and len(value) <= (cfg.get("max_files", 1) if kind == "file_upload" else 1),
            "Too many response attachments.",
        )
        for item in value:
            uid(item)
        need(len(set(value)) == len(value), "Duplicate response attachments.")
    elif kind in ("likert", "table"):
        allowed = (
            ids("rows")
            if kind == "likert"
            else {c["id"] for c in cfg["cells"] if c.get("editable", True)}
        )
        need(
            isinstance(value, dict) and set(value).issubset(allowed),
            "Unknown response row or cell.",
        )
        cells = {c["id"]: c for c in cfg.get("cells", [])}
        for ident, item in value.items():
            text(item, 10000)
            if kind == "likert":
                need(
                    not item
                    or item
                    in ids("columns") | ({"na"} if cfg.get("allow_na") else set()),
                    "Unknown scale response.",
                )
            elif cells[ident].get("kind") == "dropdown":
                need(
                    not item
                    or item in {o["id"] for o in cells[ident].get("options", [])},
                    "Unknown cell option.",
                )
    elif kind == "classification":
        assignments(value, ids("items"), ids("categories"), cfg.get("multiple", False))
    elif kind == "drawing":
        need(
            isinstance(value, list) and len(value) <= 1000, "Too many drawing strokes."
        )
        total, seen = 0, set()
        for stroke in value:
            need(
                isinstance(stroke, dict)
                and set(stroke) == {"id", "tool", "color", "width", "points"},
                "Invalid drawing stroke.",
            )
            ident = uid(stroke["id"])
            need(ident not in seen, "Duplicate drawing stroke.")
            seen.add(ident)
            need(
                stroke["tool"]
                in ("pen", "highlighter", "line", "rectangle", "ellipse"),
                "Unsupported drawing tool.",
            )
            need(
                stroke["color"] in ("black", "red", "yellow", "green", "blue", "pink"),
                "Unsupported drawing color.",
            )
            need(1 <= number(stroke["width"]) <= 30, "Invalid drawing width.")
            points(stroke["points"], 1, 10000)
            total += len(stroke["points"])
        need(total <= 50000, "Drawing contains too many points.")
    elif kind == "coding":
        text(value, 100000)
    elif kind == "slider":
        if value is not None:
            n = number(value)
            need(
                number(cfg.get("min", 0)) <= n <= number(cfg.get("max", 100)),
                "Slider response lies outside the range.",
            )
            need(
                n.as_tuple().exponent >= -6,
                "Slider answers support up to six decimal places.",
            )
            if cfg.get("step", "any") != "any":
                need(
                    (n - number(cfg.get("min", 0))) % number(cfg["step"]) == 0,
                    "Slider response must match its configured step.",
                )
    need(
        len(json.dumps(answer, ensure_ascii=False).encode()) <= 2000000,
        "Response is too large.",
    )
    return answer


def public_question(q):
    keys = (
        "id",
        "type",
        "schema_version",
        "prompt",
        "points",
        "options",
        "option_content",
        "image",
        "reference_pdf",
        "grading_mode",
    )
    result = {key: deepcopy(q[key]) for key in keys if key in q}
    if q["type"] in NEW_TYPES:
        result["config"] = {
            k: deepcopy(v)
            for k, v in q.get("config", {}).items()
            if k in PUBLIC_CONFIG[q["type"]]
        }
        # Authored ordering/matching arrays can coincide with the answer key.
        # Canonicalize them before the client performs its per-attempt shuffle.
        if result["config"].get("shuffle", True):
            for field in (
                ("items",)
                if q["type"] == "ordering"
                else (
                    ("left", "right")
                    if q["type"] == "matching"
                    else ("bank",) if q["type"] == "cloze" else ()
                )
            ):
                if field in result["config"]:
                    result["config"][field].sort(key=lambda v: v["id"])
    return result


def text_matches(value, key):
    if not isinstance(value, str) or not value.strip():
        return False
    normalize = lambda v: (
        " ".join(v.split())
        if key.get("case_sensitive", False)
        else " ".join(v.split()).casefold()
    )
    return normalize(value) in [normalize(v) for v in key.get("accepted", [])]


def numeric_matches(value, key):
    try:
        return abs(number(value) - number(key["value"])) <= number(
            key.get("tolerance", 0)
        )
    except ValidationError:
        return False


def set_fraction(actual, expected):
    actual, expected = set(actual), set(expected)
    return (
        max(0, (len(actual & expected) - len(actual - expected)) / len(expected))
        if expected
        else 0
    )


def inside(point, region):
    x, y = point
    vertices = region["points"]
    if region["shape"] in ("rect", "ellipse"):
        (ax, ay), (bx, by) = vertices
        if region["shape"] == "rect":
            return min(ax, bx) <= x <= max(ax, bx) and min(ay, by) <= y <= max(ay, by)
        cx, cy, rx, ry = (
            (ax + bx) / 2,
            (ay + by) / 2,
            abs(ax - bx) / 2,
            abs(ay - by) / 2,
        )
        return bool(rx and ry and ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1)
    hit = False
    for (ax, ay), (bx, by) in zip(vertices, vertices[1:] + vertices[:1]):
        cross = (x - ax) * (by - ay) - (y - ay) * (bx - ax)
        if (
            abs(cross) < 1e-10
            and min(ax, bx) <= x <= max(ax, bx)
            and min(ay, by) <= y <= max(ay, by)
        ):
            return True
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            hit = not hit
    return hit


def response_fraction(q, answer):
    if not answer:
        return 0
    cfg, key, kind = q["config"], q.get("key", {}), q["type"]
    if kind in ("dropdown", "hot_text"):
        return set_fraction(answer["selected"], key.get("selected", []))
    if kind == "ordering":
        expected, actual = key.get("order", []), answer["order"]
        return (
            sum(i < len(actual) and actual[i] == v for i, v in enumerate(expected))
            / len(expected)
            if expected
            else 0
        )
    if kind == "matching":
        return set_fraction(
            map(tuple, answer["links"]), map(tuple, key.get("links", []))
        )
    if kind in ("cloze", "table", "likert", "classification"):
        expected = key.get("assignments" if kind == "classification" else "values", {})
        actual = answer.get("assignments" if kind == "classification" else "values", {})
        correct = 0
        cells = {c["id"]: c for c in cfg.get("cells", [])}
        for ident, wanted in expected.items():
            value = actual.get(ident)
            if kind == "classification":
                correct += set_fraction(value or [], wanted)
            elif (
                kind == "cloze"
                and cfg.get("mode", "text") == "text"
                or kind == "table"
                and cells[ident].get("kind", "text") == "text"
            ):
                correct += text_matches(value, wanted)
            elif kind == "table" and cells[ident].get("kind") == "number":
                correct += numeric_matches(value, wanted)
            else:
                correct += value == wanted
        return correct / len(expected) if expected else 0
    if kind == "hotspot":
        regions, markers = key.get("regions", []), answer["points"]
        # Maximum bipartite matching: one marker earns credit for one region,
        # even when authored regions overlap. Repeated clicks cannot earn credit.
        owners = {}

        def match(index, seen):
            for r, region in enumerate(regions):
                if r not in seen and inside(markers[index], region):
                    seen.add(r)
                    if r not in owners or match(owners[r], seen):
                        owners[r] = index
                        return True
            return False

        matched = sum(match(i, set()) for i in range(len(markers)))
        return (
            max(0, (matched - (len(markers) - matched)) / len(regions))
            if regions
            else 0
        )
    if kind == "slider":
        if answer["value"] is None:
            return 0
        n = number(answer["value"])
        return (
            float(abs(n - number(key["value"])) <= number(key["tolerance"]))
            if "value" in key
            else float(number(key["min"]) <= n <= number(key["max"]))
        )
    return 0


def grade_question(q, answer):
    mode = grading_mode(q)
    if mode == "ungraded":
        return {"score": 0, "feedback": "", "ungraded": True}
    if mode == "manual":
        return {"score": None, "feedback": ""}
    fraction = response_fraction(q, answer)
    if not q.get("partial_credit", False):
        fraction = float(fraction >= 1)
    return {"score": round(float(q["points"]) * fraction, 6), "feedback": ""}


def completion(q, answer, media_states=None):
    """empty/partial/complete is independent of correctness and grading keys."""
    if q["type"] not in NEW_TYPES:
        return "complete" if answer else "empty"
    if not isinstance(answer, dict):
        return "empty"
    cfg, kind = q["config"], q["type"]
    if kind in ("file_upload", "audio", "video") and media_states is not None:
        files = answer.get("files", [])
        return (
            "empty"
            if not files
            else (
                "complete"
                if all(media_states.get(ident) == "ready" for ident in files)
                else "partial"
            )
        )
    if kind in ("cloze", "likert", "table", "classification"):
        values = answer.get("assignments" if kind == "classification" else "values", {})
        expected = (
            len(cfg.get("blanks", []))
            if kind == "cloze"
            else (
                len(cfg.get("rows", []))
                if kind == "likert"
                else (
                    sum(c.get("editable", True) for c in cfg["cells"])
                    if kind == "table"
                    else len(cfg.get("items", []))
                )
            )
        )
        count = sum(
            bool(v.strip()) if isinstance(v, str) else bool(v) for v in values.values()
        )
    elif kind == "matching":
        count, expected = len({p[0] for p in answer.get("links", [])}), len(
            cfg.get("left", [])
        )
    elif kind == "ordering":
        count, expected = len(answer.get("order", [])), len(cfg.get("items", []))
    else:
        value = next((v for k, v in answer.items() if k != "kind"), None)
        if kind == "slider":
            return "empty" if value is None else "complete"
        count, expected = bool(value), 1
        if kind == "dropdown":
            count, expected = len(answer.get("selected", [])), max(
                1, cfg.get("min_selections", 1)
            )
    return "empty" if not count else "complete" if count >= expected else "partial"


def asset_urls(value):
    """All nested author assets, used for authorization and copy remapping."""
    if isinstance(value, str):
        return (
            {value} if IMAGE_RE.fullmatch(value) or ASSET_RE.fullmatch(value) else set()
        )
    if isinstance(value, list):
        return set().union(*(asset_urls(v) for v in value))
    if isinstance(value, dict):
        return set().union(*(asset_urls(v) for v in value.values()))
    return set()


def remap_assets(value, mapping):
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, list):
        return [remap_assets(v, mapping) for v in value]
    if isinstance(value, dict):
        return {k: remap_assets(v, mapping) for k, v in value.items()}
    return value


def requirements(questions):
    audio = [q for q in questions if q["type"] in ("audio", "video")]
    video = [q for q in questions if q["type"] == "video"]
    return {
        "microphone": bool(audio),
        "camera": bool(video),
        "microphone_required": any(
            not q["config"].get("allow_upload", False) for q in audio
        ),
        "camera_required": any(
            not q["config"].get("allow_upload", False) for q in video
        ),
        "file_upload": any(
            q["type"] == "file_upload"
            or q["type"] in ("audio", "video")
            and q["config"].get("allow_upload", False)
            for q in questions
        ),
        "pdf": any(q.get("reference_pdf") for q in questions),
        "coding": any(q["type"] == "coding" for q in questions),
    }


def annotation_targets(q):
    result = {
        "prompt": q["prompt"],
        **{f"option:{i}": value for i, value in enumerate(q.get("options", []))},
    }

    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            if isinstance(value.get("id"), str) and isinstance(value.get("text"), str):
                result["item:" + value["id"]] = value["text"]
            for item in value.values():
                if isinstance(item, (list, dict)):
                    visit(item)

    visit(q.get("config", {}))
    return result


def response_summary(q, answer):
    if not isinstance(answer, dict):
        return (
            "; ".join(q.get("options", [])[i] for i in answer)
            if isinstance(answer, list)
            else str(answer or "")
        )
    cfg, kind = q.get("config", {}), q["type"]
    pool = []
    for field in (
        "options",
        "items",
        "left",
        "right",
        "rows",
        "columns",
        "categories",
        "bank",
    ):
        pool.extend(cfg.get(field, []))
    for item in cfg.get("blanks", []) + cfg.get("cells", []):
        pool.extend(item.get("options", []))
    options = {v["id"]: v for v in pool}

    def label(ident):
        option = options.get(ident)
        return (
            option.get("text")
            or ("Image: " + option["alt"] if option.get("alt") else "Image option")
            if option
            else "N/A" if ident == "na" else ident
        )

    if kind == "dropdown":
        return "; ".join(label(v) for v in answer["selected"])
    if kind == "hot_text":
        return "; ".join(
            cfg["passage"][s["start"] : s["end"]]
            for s in cfg["spans"]
            if s["id"] in answer["selected"]
        )
    if kind == "ordering":
        return "\n".join(
            f"{i+1}. {label(ident)}" for i, ident in enumerate(answer["order"])
        )
    if kind == "matching":
        return "\n".join(label(a) + " → " + label(b) for a, b in answer["links"])
    if kind == "cloze":
        return "\n".join(
            b["label"]
            + ": "
            + (
                answer["values"].get(b["id"], "")
                if cfg.get("mode", "text") == "text"
                else label(answer["values"].get(b["id"], ""))
            )
            for b in cfg["blanks"]
        )
    if kind == "likert":
        return "\n".join(
            row["text"] + ": " + label(answer["values"].get(row["id"], ""))
            for row in cfg["rows"]
        )
    if kind == "table":
        return "\n".join(
            label(c["row_id"])
            + " / "
            + label(c["column_id"])
            + ": "
            + (
                label(answer["values"].get(c["id"], ""))
                if c.get("kind") == "dropdown"
                else answer["values"].get(c["id"], "")
            )
            for c in cfg["cells"]
            if c.get("editable", True)
        )
    if kind == "classification":
        return "\n".join(
            label(ident) + ": " + ", ".join(label(v) for v in categories)
            for ident, categories in answer["assignments"].items()
        )
    if kind == "coding":
        return answer["source"]
    if kind == "slider":
        if answer["value"] is None:
            return ""
        value = format(number(answer["value"]), "f")
        return value.rstrip("0").rstrip(".") if "." in value else value
    if kind == "hotspot":
        return "\n".join(
            f"Marker {i+1}: {x*100:.1f}%, {y*100:.1f}%"
            for i, (x, y) in enumerate(answer["points"])
        )
    if kind == "drawing":
        return f"{len(answer['strokes'])} drawing strokes"
    if kind in ("file_upload", "audio", "video"):
        return (
            f"{len(answer['files'])} attached {'file(s)' if kind == 'file_upload' else 'recording'}"
            if answer["files"]
            else ""
        )
    return ""
