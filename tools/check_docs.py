#!/usr/bin/env python3
"""Validate built public documentation, local links and source feature coverage."""
import ast
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.links, self.images, self.ids = [], [], set()
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
        if tag == "img":
            self.images.append(a)


def check(destination=ROOT / "frontend/dist/docs"):
    manifest = json.loads((ROOT / "docs/navigation.json").read_text())
    pages = [page for section in manifest["sections"] for page in section["pages"]]
    inventory = json.loads((ROOT / "docs/feature-coverage.json").read_text())
    slugs = {p["slug"] for p in pages}
    for topic, coverage in inventory.items():
        assert coverage["features"] and coverage["guides"], f"Empty feature area {topic}"
        assert set(coverage["guides"]).issubset(slugs), f"Missing guide for {topic}"
    sources = [(ROOT / "docs" / p["source"]).read_text() for p in pages]
    text = "\n".join(sources)
    access = ast.parse((ROOT / "backend/exams/access.py").read_text())
    catalog = next(
        ast.literal_eval(n.value)
        for n in access.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "CATALOG" for t in n.targets)
    )
    for kind, flags in catalog.items():
        for flag in flags:
            assert f"`{flag}`" in text, f"Undocumented permission {kind}.{flag}"
    for action in [
        "add_time",
        "remove_time",
        "pause",
        "resume",
        "set_timed",
        "set_untimed",
        "force_submit",
        "save_later",
        "release_saved",
        "revoke_release",
        "replace_code",
        "unblock",
        "retake",
        "trash",
        "restore",
        "reopen",
        "release_result",
    ]:
        assert f"`{action}`" in text, f"Undocumented command {action}"
    settings = json.loads((ROOT / "docs/seb-settings-reference.json").read_text())
    for setting in settings["settings"]:
        assert (
            f'`{setting["key"]}`' in text
        ), f'Undocumented SEB setting {setting["key"]}'
    question_source = ast.parse((ROOT / "backend/exams/question_system.py").read_text())
    names = next(ast.literal_eval(n.value) for n in question_source.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "NAMES" for t in n.targets))
    for kind in names:
        assert f"`{kind}`" in text, f"Undocumented question type {kind}"
    routes = json.loads((ROOT / "docs/api-routes-reference.json").read_text())
    for route in routes:
        assert "`" + route["route"] + "`" in text, f"Undocumented API route {route}"
    parsed = {}
    for page in pages:
        file = destination / page["slug"] / "index.html"
        body = file.read_text()
        assert body.count("<!--Start of Tawk.to Script-->") == 1, file
        assert re.search(r"<!--End of Tawk.to Script-->\s*</body>", body), file
        assert body.count("embed.tawk.to/6b162467c3a7393d0262ec30/1k977seh5") == 1, file
        parsed[file.resolve()] = Page(body)
    images = set()
    for file, page in parsed.items():
        for href in page.links + [i.get("src", "") for i in page.images]:
            u = urlsplit(href)
            if u.scheme or u.netloc:
                continue
            if u.path.startswith("/docs/"):
                candidate = destination / unquote(u.path[len("/docs/") :])
            elif not u.path:
                candidate = file
            elif u.path.startswith("/"):
                continue  # Deliberate links to the application.
            else:
                candidate = file.parent / unquote(u.path)
            if candidate.is_dir():
                candidate = candidate / "index.html"
            assert candidate.is_file(), f"{file}: missing link/asset {href}"
            if u.fragment and candidate.suffix == ".html":
                target = parsed.get(candidate.resolve()) or Page(candidate.read_text())
                assert (
                    unquote(u.fragment) in target.ids
                ), f"{file}: missing anchor {href}"
        for image in page.images:
            assert (
                image.get("alt", "").strip() or image.get("aria-hidden") == "true"
            ), f"{file}: image missing description"
            if image.get("src", "").startswith("/docs/assets/"):
                images.add(image.get("src"))
    assert (
        len(images) >= 10
    ), "Documentation must include real screenshots and diagrams."
    app = (ROOT / "frontend/index.html").read_text()
    assert "Tawk_API" not in app and "embed.tawk.to" not in app
    print(
        json.dumps(
            {
                "passed": True,
                "pages": len(pages),
                "permission_flags": sum(map(len, catalog.values())),
                "seb_settings": len(settings["settings"]),
                "api_routes": len(routes),
                "visual_assets": len(images),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "frontend/dist/docs")
