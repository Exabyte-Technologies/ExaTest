#!/usr/bin/env python3
"""Regenerate public registry references from application definitions, without DB writes."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DEBUG", "1")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
from exams import access
from exams.seb_schema import schema_data


def generate(check=False):
    schema = schema_data()
    references = {
        ROOT / "docs/seb-settings-reference.json": json.dumps(schema, indent=2) + "\n"
    }
    rows = [
        "# Permission reference",
        "",
        "Owners retain all permissions. Shared teachers receive only the currently effective accepted set. Presets are shortcuts; each permission below is checked separately.",
        "",
        "Dependencies: `grade_work` and `export_reports` require `view_work`; `export_recovery` requires `recovery`; `start_exam` requires `close_entry`. Every set includes its resource's base viewing right.",
        "",
        "See [sharing](sharing.md) for invitation/reduction/delegation behavior and [student actions](student-actions.md) for parameters and eligibility.",
    ]
    for kind, flags in access.CATALOG.items():
        rows += [
            "",
            "## " + kind.title(),
            "",
            "| Permission | Allows |",
            "| --- | --- |",
        ] + [f"| `{key}` | {label} |" for key, label in flags.items()]
        rows += [
            "",
            "### Presets",
            "",
            "| Preset | Included permissions |",
            "| --- | --- |",
        ] + [
            f"| {key} | " + ", ".join("`" + v + "`" for v in vals) + " |"
            for key, vals in access.PRESETS[kind].items()
        ]
    rows += [
        "",
        "## Privacy boundaries",
        "",
        "Observers receive progress but no questions, answers, annotations, grades, private optional information or recovery codes. View work allows locked response/key review. Grade work is additionally required for private notes and writes. Export permissions do not imply SEB configuration or credential access. Recovery export includes recovery viewing by dependency.",
        "",
        "Permission loss also applies to images, queued report processing, job progress and downloads. Self-leave revokes dependent grants. Previously downloaded data cannot be recalled.",
    ]
    references[ROOT / "docs/guides/permissions.md"] = "\n".join(rows) + "\n"
    rows = [
        "# Supported SEB settings",
        "",
        "This reference lists the settings exposed by the website registry. Platform labels describe intended client support, not proof that every OS/client build was tested. Use [configuration guidance](../SEB.md) and practise on the actual devices.",
        "",
        "Guided values are overridden by advanced values for the same key. Unknown/protected settings are refused. Settings lock after the first attempt; do not change a frozen profile locally.",
        "",
        "## Protected settings",
        "",
        "The platform generates and protects these values: "
        + ", ".join("`" + k + "`" for k in schema["protected_keys"])
        + ".",
        "",
        "## Editable settings",
        "",
        "| Key and label | Type/default | Platforms | Bounds/options and explanation |",
        "| --- | --- | --- | --- |",
    ]
    for item in schema["settings"]:
        extras = []
        if item.get("values") is not None:
            extras.append("Values: " + str(item["values"]))
        if item.get("minimum") is not None:
            extras.append("Minimum: " + str(item["minimum"]))
        if item.get("maximum") is not None:
            extras.append("Maximum: " + str(item["maximum"]))
        if item.get("help"):
            extras.append(item["help"])
        extra = " ".join(extras).replace("|", "\\|")
        rows += [
            f"| `{item['key']}`: {item['label']} | {item['type']}; `{json.dumps(item['default'])}` | {', '.join(item['platforms'])} | {extra} |"
        ]
    rows += [
        "",
        "## URLs, verification and defaults",
        "",
        "Allowed/blocked URL patterns are delivery settings alongside the native settings. Automatic mode requires the generated Config Key; Strict also uses approved Browser Exam Keys. Supervisor exit credentials are generated separately and are not public settings. The settings-schema API returns current typed defaults, bounds and protected keys without credentials. See the [API reference](../API.md).",
    ]
    references[ROOT / "docs/guides/seb-settings.md"] = "\n".join(rows) + "\n"
    from django.urls import get_resolver

    routes = []
    for pattern in get_resolver().url_patterns:
        route = str(pattern.pattern)
        if not route.startswith("api/"):
            continue
        callback = pattern.callback
        methods = sorted(
            m.upper()
            for m in getattr(getattr(callback, "cls", None), "http_method_names", [])
            if m not in ("options", "head")
        )
        routes.append({"route": "/" + route, "methods": methods})
    references[ROOT / "docs/api-routes-reference.json"] = (
        json.dumps(routes, indent=2) + "\n"
    )
    api = [
        "# API route index",
        "",
        "This generated index lists every registered API route and its allowed methods. Path placeholders such as `<uuid:pk>` are replaced by the corresponding resource identifier. The [complete API reference](../API.md) explains authentication, request/response fields, revisions, action parameters, permissions and error behavior.",
        "",
        "All routes begin with `/api/v1`. Unsafe methods require CSRF; teacher/student and SEB checks still apply. An allowed HTTP method is not a grant of access.",
        "",
        "| Route | Methods |",
        "| --- | --- |",
    ]
    api += [
        "| `" + r["route"] + "` | " + ", ".join(r["methods"]) + " |" for r in routes
    ]
    api += [
        "",
        "## Dynamic actions",
        "",
        "The authentication route accepts register, login, logout, verify, resend, reset and reset-confirm. Student attempt operations include read, live, save, assistance, checkpoint, resume and submit. Recovery operations include code, QR and email. Each validates its own permitted state and identity; the route index does not imply arbitrary action names are supported.",
        "",
        "See the [student action reference](student-actions.md), [SEB settings](seb-settings.md), [permission catalog](permissions.md), and complete API guide for payloads and limitations.",
    ]
    references[ROOT / "docs/guides/api-index.md"] = "\n".join(api) + "\n"
    for file, text in references.items():
        if check:
            assert (
                file.read_text() == text
            ), f"{file.relative_to(ROOT)} is out of date; run tools/update_docs_reference.py"
        else:
            file.write_text(text)
    print(
        "Registry references match current source."
        if check
        else "Updated registry references."
    )


if __name__ == "__main__":
    generate("--check" in sys.argv)
