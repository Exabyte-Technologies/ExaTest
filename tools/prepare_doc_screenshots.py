#!/usr/bin/env python3
"""Crop native Chrome captures to actual app content; never alter rendered UI.

Capture the fictional docs classroom with CUA at 1200x850, collapsed browser tabs.
Raw files are /tmp/exatest-doc-NAME.png. Coordinates below are CSS-pixel crops
observed during capture, scaled for native screenshot pixel density.
"""
import json
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CROPS = {
    "proctor": (120, 158, 1124, 836),
    "statistics": (118, 158, 1126, 835),
    "sharing": (118, 276, 1125, 838),
    "test-editor": (118, 125, 1125, 820),
    "grading": (143, 72, 1098, 782),
    "inbox": (118, 170, 1125, 785),
    "student-exam": (57, 48, 1185, 812),
    "essay": (408, 238, 1125, 835),
    "check-work": (143, 236, 1112, 535),
    "chat": (68, 135, 470, 636),
}
records = []
for name, crop in CROPS.items():
    source = Path("/tmp") / f"exatest-doc-{name}.png"
    image = Image.open(source).convert("RGB")
    ratio = image.width / 1200
    bounds = tuple(round(v * ratio) for v in crop)
    result = image.crop(bounds)
    # Keep source resolution; WebP reduces transfer without inventing pixels.
    target = ROOT / "docs/assets/screens" / f"{name}.webp"
    result.save(target, "WEBP", quality=90, method=6)
    records.append(
        {
            "file": target.relative_to(ROOT).as_posix(),
            "source": "Native Chrome app screenshot via CUA",
            "fictional": True,
            "css_crop": crop,
            "width": result.width,
            "height": result.height,
        }
    )
(ROOT / "docs/assets/screens/provenance.json").write_text(
    json.dumps(
        {"date": "2026-12-07", "capture_css_size": [1200, 850], "records": records},
        indent=2,
    )
    + "\n"
)
print(f"Prepared {len(records)} real UI captures.")
