# Expanded question system — implementation and verification record

Implementation and local verification record for the accepted “Expand ExaTest’s question system” plan, updated 2026-12-07. Native SEB/device acceptance remains a separate, explicitly unverified release check.

## Accepted decisions

- Preserve legacy snapshots and string/index responses. Rename legacy `blank` to **Text answers**; use a new `cloze` type for paragraph blanks.
- Add all 15 types: cloze, dropdown, ordering, hotspot, matching, file upload, Likert table, fill-in table, classification, hot text, drawing, coding, audio, video and slider. Total: 22 types, plus optional essay PDF references.
- Rich text and pictures on all option-bearing content. Formatting controls are opt-in. Only the image icon, to the right of the editor, opens the option image picker.
- Coding uses an editor plus Run, teacher marking, the broader installed language catalog and pinned runtime versions. Include a self-hosted Judge0 setup on a separate Linux runner; never execute source in Django or its worker.
- Matching supports one-to-one, many-to-one and many-to-many. Dropdown can be single or multiple select.
- Objective marking defaults to exact, with optional partial credit. Open responses are teacher marked. Opinion items support ungraded, manual and automatic modes; default ungraded.
- Classroom limits: ordinary file 25 MB (one by default, up to five); audio five minutes/25 MB; video five minutes/100 MB; default attempt quota 500 MB. Recording upload fallback is teacher controlled and off by default.
- Preserve permissions, anonymous grading, review, reports, checkpoints/recovery, state revisions, deadlines, autosave, annotations and existing exam tools. Only server-acknowledged bytes can be finalized after cutoff.

## Current implementation

- Backend definitions, strict validation, public allowlist, structured response validation, exact/partial grading, completion and summary helpers are in `backend/exams/question_system.py` and `domain.py`.
- Frontend authoring and student response components cover all 22 types. File/recording controls, CodeMirror frame and essay PDF split view are connected, with keyboard alternatives and protected compatible PDF previews.
- Private author PDFs, resumable attempt uploads, chunk checksums, cutoff checks, protected range downloads, media processing and queued code-run APIs exist. Migrations 0010 and 0011 create their models.
- `process_media` supports audio/video normalization and protected compatible PDF page previews; `process_code_runs` only forwards bounded jobs to Judge0.
- Compose has media/code workers. The separate Linux Judge0 deployment is in `deploy/runner/`; real local execution and isolation probes pass.
- Read-only student and all-choice review, marking, annotations, completion statistics, released results and structured reports support the new types. Ungraded opinion items are excluded from totals and marking workload.

## Completion audit

- [x] All 15 editors and response modes, keyboard/touch alternatives, rich options/images, answer-key displays and stale-key cleanup.
- [x] Capture/readiness checks before entry, binary IndexedDB storage probe, derived SEB capabilities and configuration locking. Physical device permissions remain unverified.
- [x] Real file transfers and normalized audio/video playback; replacement/discard, upload retry, quotas, pause/deadline/control guards and checkpoint recovery. Browser capture sources are explicit test doubles.
- [x] Failed attachments remain available to the teacher without blocking unrelated autosaves or counting as complete.
- [x] Actual FFmpeg audio/video and Poppler PDF processing, bounded parser subprocesses and separate processing worker.
- [x] PDF.js and protected server page fallback, split-divider/page/zoom state, private nested assets and copy/history access checks.
- [x] Separate Linux Judge0 deployment/preflight and actual execution/isolation probes, including errors and CPU/memory/output/network limits.
- [x] Structured review/marking, annotations, grading methods, released results and CSV/PDF/ZIP exports; ungraded totals corrected.
- [x] Organized guides and inventories, examples, three screenshots and two diagrams, deployment/troubleshooting and third-party notices.
- [x] Full backend/frontend checks, migrations, docs and actual Compose-mounted Caddy routing/security checks.
- [x] Built desktop/narrow UI inspected; timer clipping repaired. Native Windows/macOS/iPadOS SEB acceptance explicitly remains unverified.

## Verification evidence

- PostgreSQL: **184 tests passed**, no skips. SQLite: 184 tests, 182 passed and two PostgreSQL-only checks skipped. Migration drift and Django system checks passed.
- Frontend: **85 tests plus two documentation tests passed**. TypeScript and production builds passed. Production dependency audit reports zero vulnerabilities.
- WebKit against the built frontend through Caddy: advanced response controls, real file transfers, processed playback, code Run, review navigation, interrupted-upload reload/resume/discard, saved annotations in both teacher layouts and protected PDF fallback. Physical capture and native SEB are not inferred from these results.
- Final browser lifecycle: confirmed submission, saved teacher code marking, withheld grades/keys before release, feedback after results release, keys only after answer release and structured student results. Narrow layout checks verify the timer's full bounds, not just document overflow.
- Separate Linux runner: authenticated access, Python/C++ success, compilation/runtime failures, CPU/memory/output limits and network/private filesystem/environment isolation probes passed. Installed catalog has 47 entries; every runtime was not individually tested.
- Actual export-worker produced combined PDF (11 pages, all 22 prompts), individual-PDF ZIP and score CSV. All PDF pages were rendered and visually inspected.
- Documentation registry checks: 43 pages, 18 visuals, 58 API routes. Actual Compose-mounted Caddy routing, docs-only support script, protected framing and scoped code-frame policy passed.
- Repeatable checks: `tools/test_question_browser.py`, `tools/test_question_recovery_browser.py`, `tools/test_code_runner.py`, `tools/verify_question_exports.py`, `tools/test_docs_proxy.py`. Expanded practice data: `seed_demo --expanded` in DEBUG only.
- Detailed evidence is in `docs/validation-results.json` under `expanded_question_system`. Native SEB checklist: `docs/SEB-ACCEPTANCE.md`.
- No production deployment, source commit or push was performed. Source stays in the canonical checkout; private configs, recordings, databases and verification artifacts are ignored by Git.
