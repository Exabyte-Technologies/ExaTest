"""Concrete local practice definitions shared by demo seeding and contract tests."""

from uuid import uuid4


def option(label):
    return {"id": str(uuid4()), "text": label}


def examples():
    """Concrete authored work and expected submissions, independent of UI defaults."""
    a, b, c = [option(t) for t in ("Mercury", "Venus", "Earth")]
    left, right = [option(t) for t in ("France", "Paris")]
    row, col1, col2 = [
        option(t) for t in ("The instructions were clear", "Agree", "Disagree")
    ]
    blank = {"id": str(uuid4()), "label": "planet", "options": [a, b]}
    cells = [
        {
            "id": str(uuid4()),
            "row_id": row["id"],
            "column_id": col1["id"],
            "kind": "text",
            "editable": True,
        },
        {
            "id": str(uuid4()),
            "row_id": row["id"],
            "column_id": col2["id"],
            "kind": "number",
            "editable": True,
        },
    ]
    span1, span2 = {"id": str(uuid4()), "start": 0, "end": 3}, {
        "id": str(uuid4()),
        "start": 4,
        "end": 8,
    }
    region = {"id": str(uuid4()), "shape": "rect", "points": [[0.2, 0.2], [0.4, 0.4]]}
    configs = {
        "cloze": (
            {
                "passage": "The closest planet is {{planet}}.",
                "mode": "text",
                "blanks": [blank],
            },
            {"values": {blank["id"]: {"accepted": ["Mercury"]}}},
            {"values": {blank["id"]: " mercury "}},
        ),
        "dropdown": (
            {"options": [a, b], "multiple": False},
            {"selected": [a["id"]]},
            {"selected": [a["id"]]},
        ),
        "ordering": (
            {"items": [a, b, c]},
            {"order": [a["id"], b["id"], c["id"]]},
            {"order": [a["id"], b["id"], c["id"]]},
        ),
        "hotspot": (
            {"alt": "A square grid", "max_selections": 1},
            {"regions": [region]},
            {"points": [[0.3, 0.3]]},
        ),
        "matching": (
            {"left": [left], "right": [right], "mode": "one_to_one"},
            {"links": [[left["id"], right["id"]]]},
            {"links": [[left["id"], right["id"]]]},
        ),
        "file_upload": (
            {"accepted_types": ["pdf"], "max_files": 1},
            {},
            {"files": [str(uuid4())]},
        ),
        "likert": (
            {"rows": [row], "columns": [col1, col2]},
            {},
            {"values": {row["id"]: col1["id"]}},
        ),
        "table": (
            {"rows": [row], "columns": [col1, col2], "cells": cells},
            {
                "values": {
                    cells[0]["id"]: {"accepted": ["Mercury"]},
                    cells[1]["id"]: {"value": "12", "tolerance": "0.1"},
                }
            },
            {"values": {cells[0]["id"]: "Mercury", cells[1]["id"]: "12.05"}},
        ),
        "classification": (
            {"items": [a, b], "categories": [col1, col2]},
            {"assignments": {a["id"]: [col1["id"]], b["id"]: [col2["id"]]}},
            {"assignments": {a["id"]: [col1["id"]], b["id"]: [col2["id"]]}},
        ),
        "hot_text": (
            {"passage": "red blue", "spans": [span1, span2]},
            {"selected": [span1["id"]]},
            {"selected": [span1["id"]]},
        ),
        "drawing": (
            {"grid": "square", "width": 1000, "height": 700},
            {},
            {
                "strokes": [
                    {
                        "id": str(uuid4()),
                        "tool": "pen",
                        "color": "blue",
                        "width": 3,
                        "points": [[0.1, 0.1], [0.5, 0.5]],
                    }
                ]
            },
        ),
        "coding": (
            {
                "language": {"id": 71, "name": "Python", "version": "3.8.1"},
                "starter_code": "print('Hello')",
            },
            {},
            {"source": "print(42)"},
        ),
        "audio": (
            {"max_seconds": 300, "max_size_mb": 25, "allow_upload": False},
            {},
            {"files": [str(uuid4())]},
        ),
        "video": (
            {"max_seconds": 300, "max_size_mb": 100, "allow_upload": True},
            {},
            {"files": [str(uuid4())]},
        ),
        "slider": ({"min": 0, "max": 100, "step": "any"}, {}, {"value": 0}),
    }
    result = {}
    for kind, (config, key, answer) in configs.items():
        q = {
            "id": str(uuid4()),
            "type": kind,
            "schema_version": 2,
            "prompt": "Answer this question",
            "points": 6,
            "config": config,
            "key": key,
        }
        if kind == "hotspot":
            q["image"] = "/api/v1/media/" + str(uuid4())
        result[kind] = (q, {"kind": kind, **answer})
    return result
