"""Validated working documents. Never accept or render arbitrary student HTML."""
import json
from rest_framework.exceptions import ValidationError

COLORS = ("yellow", "green", "blue", "pink")
MARKS = ("strong", "em", "underline", "strike")
BLOCKS = ("paragraph", "heading", "bullet_list", "ordered_list", "list_item", "blockquote")


def essay_text(document):
    try:
        encoded_size = len(json.dumps(document, ensure_ascii=False).encode("utf-8"))
    except (UnicodeError, TypeError, ValueError):
        raise ValidationError("Essay formatting contains invalid text.")
    if not isinstance(document, dict) or encoded_size > 250000:
        raise ValidationError("Essay formatting is too large or invalid.")
    count = 0

    def visit(node, depth=0):
        nonlocal count
        count += 1
        if depth > 20 or count > 10000 or not isinstance(node, dict):
            raise ValidationError("Essay formatting is too complex.")
        kind = node.get("type")
        if set(node) - {"type", "text", "content", "marks", "attrs"}:
            raise ValidationError("Unsupported essay formatting.")
        if kind == "text":
            if not isinstance(node.get("text"), str) or not node["text"] or set(node) - {"type", "text", "marks"}:
                raise ValidationError("Invalid essay text.")
            if not isinstance(node.get("marks", []), list):
                raise ValidationError("Invalid essay styles.")
            for mark in node.get("marks", []):
                if not isinstance(mark, dict) or set(mark) != {"type"} or mark["type"] not in MARKS:
                    raise ValidationError("Unsupported essay text style.")
            return node["text"]
        if kind == "hard_break" and set(node) == {"type"}:
            return "\n"
        if kind not in ("doc", *BLOCKS) or (depth == 0) != (kind == "doc"):
            raise ValidationError("Invalid essay structure.")
        attrs = node.get("attrs", {})
        if not isinstance(attrs, dict) or set(attrs) - {"level", "textAlign", "order"}:
            raise ValidationError("Unsupported essay attributes.")
        if "textAlign" in attrs and (kind not in ("paragraph", "heading") or attrs["textAlign"] not in ("left", "center", "right")):
            raise ValidationError("Invalid essay alignment.")
        if "level" in attrs and (kind != "heading" or type(attrs["level"]) is not int or attrs["level"] not in (1, 2, 3)):
            raise ValidationError("Invalid essay heading.")
        if "order" in attrs and (kind != "ordered_list" or type(attrs["order"]) is not int or not 1 <= attrs["order"] <= 10000):
            raise ValidationError("Invalid list numbering.")
        content = node.get("content", [])
        if not isinstance(content, list) or set(node) - {"type", "attrs", "content"}:
            raise ValidationError("Invalid essay content.")
        allowed = ("text", "hard_break") if kind in ("paragraph", "heading") else ("list_item",) if kind in ("bullet_list", "ordered_list") else BLOCKS
        if kind not in ("paragraph", "heading") and not content:
            raise ValidationError("Essay blocks must contain supported content.")
        if kind == "list_item" and (not content or not isinstance(content[0], dict) or content[0].get("type") != "paragraph"):
            raise ValidationError("List items must begin with a paragraph.")
        if any(not isinstance(child, dict) or child.get("type") not in allowed for child in content):
            raise ValidationError("Invalid nested essay content.")
        return ("" if kind in ("paragraph", "heading") else "\n").join(visit(child, depth + 1) for child in content)

    result = visit(document)
    if len(result) > 50000:
        raise ValidationError("Essay text must be at most 50,000 characters.")
    return result


def apply_documents(attempt, data):
    questions = {q["id"]: q for q in attempt.delivery.version.payload["questions"]}
    documents = data.get("essay_documents", attempt.essay_documents)
    if not isinstance(documents, dict):
        raise ValidationError("Invalid essay documents.")
    documents = dict(documents)
    for key, document in list(documents.items()):
        if key not in questions or questions[key]["type"] != "essay":
            raise ValidationError("Unknown essay question.")
        plain = essay_text(document)
        if "essay_documents" not in data and attempt.answers.get(key, "") != plain:
            del documents[key]  # A legacy/plain-text client changed this response.
        else:
            attempt.answers[key] = plain
    attempt.essay_documents = documents
    annotations = data.get("annotations", attempt.annotations)
    if not isinstance(annotations, dict):
        raise ValidationError("Invalid student annotations.")
    for key, entry in annotations.items():
        if key not in questions or not isinstance(entry, dict) or set(entry) - {"note", "highlights", "eliminated"}:
            raise ValidationError("Invalid question annotations.")
        note = entry.get("note", "")
        if not isinstance(note, str) or len(note) > 10000:
            raise ValidationError("Notes must be at most 10,000 characters.")
        options = questions[key].get("options", [])
        eliminated = entry.get("eliminated", [])
        if not isinstance(eliminated, list) or any(type(i) is not int or not 0 <= i < len(options) for i in eliminated) or len(eliminated) != len(set(eliminated)):
            raise ValidationError("Invalid eliminated options.")
        highlights = entry.get("highlights", [])
        if not isinstance(highlights, list) or len(highlights) > 100:
            raise ValidationError("Too many highlights.")
        targets = {"prompt": questions[key]["prompt"], **{f"option:{i}": value for i, value in enumerate(options)}}
        def rich_targets(value):
            if isinstance(value, list):
                for item in value:
                    rich_targets(item)
            elif isinstance(value, dict):
                if isinstance(value.get("id"), str) and isinstance(value.get("text"), str):
                    targets["item:" + value["id"]] = value["text"]
                for item in value.values():
                    if isinstance(item, (list, dict)):
                        rich_targets(item)
        rich_targets(questions[key].get("config", {}))
        ids = set()
        for item in highlights:
            if not isinstance(item, dict) or set(item) - {"id", "target", "start", "end", "color", "note"}:
                raise ValidationError("Invalid highlight.")
            ident = item.get("id")
            if not isinstance(ident, str) or not 1 <= len(ident) <= 64 or ident in ids:
                raise ValidationError("Invalid highlight identity.")
            ids.add(ident)
            target = item.get("target")
            content = targets.get(target) if isinstance(target, str) else None
            start, end = item.get("start"), item.get("end")
            if content is None or type(start) is not int or type(end) is not int or not 0 <= start < end <= len(content) or item.get("color") not in COLORS:
                raise ValidationError("Invalid highlight range or color.")
            if not isinstance(item.get("note", ""), str) or len(item.get("note", "")) > 10000:
                raise ValidationError("Highlight note is too long.")
    attempt.annotations = annotations
