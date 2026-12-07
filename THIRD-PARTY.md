# Third-party software notices

ExaTest is GPL-3.0. Its frontend includes MIT-licensed CodeMirror/Lezer packages and Apache-2.0 PDF.js, along with the existing React, ProseMirror, QR and icon packages. Full installed production dependency notices are collected in `frontend/public/third-party-notices.txt` and shipped at `/third-party-notices.txt`. Regenerate with `python3 tools/generate_third_party.py` after a lockfile/install update.

The optional code runner uses the pinned Judge0 CE base image, which contains its upstream source at `/api`. Isolate 2.7 source and GPL license are included in `deploy/runner/vendor/isolate/` and copied into the built runner image. `deploy/runner/UPSTREAM.md` records upstream source links and the release archive checksum. The Dockerfile records every integration patch; no compiler source executes in the application process.

The media worker installs distribution FFmpeg and Poppler packages. Their notices/source obligations follow the corresponding Debian package builds; keep those notices available when redistributing a worker image. Existing font license files remain alongside the frontend font assets.
