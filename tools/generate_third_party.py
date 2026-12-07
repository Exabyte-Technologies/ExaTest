#!/usr/bin/env python3
"""Collect shipped JavaScript package license notices from the pinned local install."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent
frontend = root / "frontend"
lock = json.loads((frontend / "package-lock.json").read_text())
rows = [
    "ExaTest frontend third-party notices",
    "Generated from the pinned npm lockfile. ExaTest itself is GPL-3.0.",
    "",
]
missing = []
for path, info in sorted(lock["packages"].items()):
    if not path or info.get("dev"):
        continue
    package = frontend / path
    if not (package / "package.json").exists():
        continue
    metadata = json.loads((package / "package.json").read_text())
    files = [
        f
        for f in package.iterdir()
        if f.is_file()
        and f.name.lower().split(".")[0] in ("license", "licence", "copying", "notice")
    ]
    rows += [
        "=" * 72,
        f"{metadata['name']} {metadata['version']} — {metadata.get('license','See upstream notice')}",
        f"Repository: {metadata.get('repository','')}",
        "",
    ]
    if not files and metadata["name"].startswith("@napi-rs/canvas-"):
        files = [frontend / "node_modules/@napi-rs/canvas/LICENSE"]
    if not files:
        missing.append(metadata["name"])
    for file in sorted(files):
        rows += [file.name, file.read_text(errors="replace"), ""]
if missing:
    raise SystemExit("Missing license files: " + ", ".join(missing))
(frontend / "public/third-party-notices.txt").write_text("\n".join(rows))
print("Collected shipped frontend license notices.")
