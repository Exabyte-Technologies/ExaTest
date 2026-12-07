# Validation and release gates

## Public homepage and complete documentation — 2026-12-07

- **151 PostgreSQL tests passed**; SQLite discovered 151 with two PostgreSQL-only skips. This change introduces no backend schema changes. **69 frontend tests and two documentation-template tests passed**, along with TypeScript and production/Docker frontend builds.
- The public documentation comprises **38 pages**, with teacher/student guides and a distinct Technical section. Checks validate **45 API routes, 47 permission flags, 53 SEB settings**, a ten-area feature-to-guide inventory, all local links/anchors/assets and image descriptions. Visual material includes **10 real UI screenshots using fictional records and three accessible system diagrams**. Registry references match current application definitions.
- Read-only HTTP checks pass every documentation route, exact once-per-document support initialization immediately before the body closes, CSP hashes, same-origin docs framing, unchanged application framing restrictions, documentation 404 behavior and favicon/image MIME types. The supplied Tawk widget loaded in the real browser after fixing a proxy-header precedence issue; application bundles and non-docs HTML omit it.
- Documentation remained **HTTP 200 with the isolated API container stopped**, and the API was restarted and returned healthy. Existing HTTP tests passed all seven implemented question types and Automatic/Strict synthetic SEB proofs.
- Native Chrome checks verified signed-out/signed-in root selection; real homepage imagery and guide links; the student's timer eye placement/hide behavior; documentation search/navigation; Help iframe navigation and Tawk isolation; 390px public/docs layout; and a readable two-page print preview with navigation/chat omitted. No support reply was sent and no print job was submitted.

Source is in `docs/`, with a navigation manifest, feature coverage inventory, screenshot provenance and maintenance/verification commands. The static site builds alongside the app and is served under `/docs/`. Native SEB/device and real SMTP acceptance remain separate from these local results. Existing capacity measurements are retained; no API polling or attempt-lifecycle behavior changed in this presentation work.

## Sharing, inbox, device indicators and UI — 2026-12-07

- **151 PostgreSQL tests passed**; the SQLite run discovered 151 with two PostgreSQL-only skips. No migration drift. New coverage checks invitation acceptance/revisions, pending upgrades/cancellation, delegated visibility and revocation, persisted child permission reductions, migrated legacy shares, the proctor/attempt permission matrix, work/key/note/recovery/export privacy, inbox pagination/read/archive, battery thresholds, and grouped help/connection/checkpoint/progress notifications.
- **64 frontend tests passed**, with TypeScript and the production build. Permission dependencies, battery validity/severity/coalescing/retry, unavailable-device rendering and compact clock output have dedicated checks; existing adaptive refresh, editor, review, grading and transport checks remain passing.
- Final local HTTP runs passed accepted/delegated sharing, shared proctor controls, retained answers, battery alerts, shared grading, a real PDF and its ready inbox notification, self-leave/revocation and denied downloads. Seven question types and both synthetic SEB proof modes passed. Report integration also passed archived Unicode/image reports, anonymous combined PDF, individual PDFs in ZIP, scores CSV and recovery-card PDF.
- An isolated **200-student** workload retained **1,200 acknowledged saves** and verified **200 submissions**, with **0.354s save p95**. Quiet status requests were **600 versus 3,000** in the earlier baseline (80% fewer). Maximum start/pause/resume detection was **9.973/7.980/4.970s**. An earlier run overlapping database tests and report rendering exceeded the one-second target at 1.159s; it retained all work. Both observations are recorded in `validation-results.json`.
- Native Chrome UI checks verified inbox/invitation layouts, sharing presets and advanced groups, sharing-teacher attribution/self-leave, permitted shared-proctor controls, actual clock and charging battery display, eye timer toggle, corner chat resize/keyboard control, fresh submission-confirmation behavior and dark/equal-height receipt actions. A 390px shared-delivery/attribution layout was contained; the desktop viewport was restored.

The stack is local HTTP with PostgreSQL 17, Caddy and four Gunicorn workers/four threads. These are local acceptance results, not native SEB or production capacity claims. Battery API support varies; unavailable-device handling is tested. Native Windows/macOS/iPad SEB, physical scanning and real SMTP remain separate device/infrastructure checks. See [sharing and inbox](SHARING-INBOX.md) and the detailed machine-readable evidence below.

## Delivery layout, semantic alerts, and grading statistics — 2026-12-07

- All **58 frontend tests passed**, including the existing transport, adaptive refresh, QR, drawing, editor and compatibility checks. New cases cover retakes, Trash/history/reopened exclusions, partial and missing grades, zero and boundary scores, score-bin integrity, empty datasets, per-question sample sizes, retained statistics on refresh failure, and semantic alert classes/icons/roles. TypeScript and the production build passed.
- All **133 backend tests passed on PostgreSQL 17**. HTTP smoke checks passed for seven question types and Automatic/Strict synthetic SEB proofs. The real grading/history/report integration also passed for archived and anonymous PDFs, individual-PDF ZIPs, score CSVs, and recovery cards. Backend schemas and public APIs are unchanged.
- Native Chrome checks verified the new Grading tab, both launch modes, score summaries, question statistics, and desktop/390px layouts. An offline refresh retained the prior statistics and timestamp, showed an error, and recovered on a successful refresh. The browser's network mode was restored. Mobile testing found and fixed grid overflow and a global table rule hiding analytical column headers.
- Browser checks verified green account-save success, red server-validation failure, and recovery to success; student entry/recovery controls, exam/chat controls, review and confirmed submission, and spaced code-copy/QR/email actions. Existing compact chat tabs, question navigation and editor controls retain their grouping. A final gap was added above the recovery form's Back button.
- A recovery-email UI attempt was initially rejected by automatic approval review. A read-only runtime check then confirmed `django.core.mail.backends.console.EmailBackend`; the approved retry exercised only that local console backend and verified the green success notice. No email was delivered externally. Success/error presentation is separated in source and shared notice rendering is covered by automated tests. No real SMTP or native SEB/device pass is claimed.

Statistics use existing owner-only delivery data and refresh only on explicit request. The 200-student capacity figures below are prior measurements, not a new load run for this presentation change.

## Student access, teacher review, grading, and reports — 2026-12-06

- All **133 backend tests passed on PostgreSQL 17**. SQLite ran the same suite with two PostgreSQL-only tests skipped. No migration drift was detected. Coverage includes account verification and session invalidation, shared password resets, reopening/history/revised-result release, locked owner-only review, anonymous sessions, grading conflicts and marking validation, exit-state checks, QR recovery, export permissions/expiry/cancellation/retry, and stale worker recovery.
- All **47 frontend tests passed**. TypeScript and the production build passed; the production npm audit found zero known vulnerabilities. Checks include generated QR decoding, approved-origin validation, locked responses, drawing geometry/eraser behavior, and timeout/invalid-response handling.
- Final HTTP smoke checks passed for all seven implemented question types and Automatic/Strict synthetic SEB proofs. The reproducible `tools/review_smoke_test.py` also verified archived submission history, marked reports with owned images and long Unicode/CJK essays, anonymous combined PDFs, ZIPs containing individual PDFs, score CSVs, and recovery-card PDFs. Private teacher notes were absent from reports. Rendered pages were inspected for clipping, page breaks, ink, fonts, and identifying page footers.
- The local adaptive-refresh workload verified **200 students, 1,200 acknowledged saves, and 200 submissions**. Save p95 was **0.270 seconds**. It made 600 quiet refreshes versus the previous 3,000-request baseline, an 80% reduction. Maximum start/pause/resume detection was 10.008/7.989/5.292 seconds, consistent with the deliberate slower refresh policy.
- A real combined export of **200 student reports, 600 pages**, completed in **23.36 seconds**; all 200 report headers were verified. A batch font-readiness failure found during validation was fixed by using a fresh page per report within a shared renderer browser and explicitly awaiting fonts. The final rebuilt worker also passed the smaller PDF/ZIP/CSV integration run.
- Native Chrome UI checks covered account settings layout, structured student overview and response lists, recovery popups/focus handling, both new-tab review layouts, saved grading/feedback/pen marks, anonymous by-question grading, reopening to saved/locked state, and actual teacher-generated QR image recovery. The review page and marking controls were inspected at a 390px viewport. Export progress reached a ready authenticated download in the browser.

These measurements use fictional accounts in an isolated local Docker Caddy/Gunicorn/PostgreSQL stack. The export worker uses bundled Chromium and fonts. Native Windows/macOS/iPad SEB exit and QR behavior, physical camera scanning, native IME, and real SMTP delivery remain unverified. Camera-image decoding was tested; it does not establish camera capture support. Chrome mobile emulation does not replace native device testing. See [Teacher review and reports](TEACHER-REVIEW.md) and the machine-readable evidence in `validation-results.json`.

## Automated checks

The Django suite covers account verification, guest CSRF, permissions, test copies, shared reusable credentials, password privacy/reset permissions, required names, optional fields, entry-mode restrictions, grading-secret privacy, attempt limits/retakes, stale saves, duplicate submission, deadline expiry, recovery takeover, grading bounds, frozen publication, schedules/accommodations, closure, SEB proofs and mid-attempt blocking, configuration encoding, objective grading and private CSV export.

Frontend checks include TypeScript compilation, production bundling and response/transport tests. Test output is the source of truth for the number of checks passed.

## Native SEB acceptance (required before classroom production)

For each supported Windows/macOS/iOS/iPadOS client build:

1. Install the official SEB app. Create an Automatic delivery entirely on the website; verify entry without registering keys. Separately create a Strict delivery, download its configuration and register that build’s Browser Exam Key without altering the file.
2. Follow the test URL from an ordinary browser; test protocol launch, the explicit launch button, configuration-download fallback and missing-app guidance.
3. Enter once using credentials and once using required names plus each optional field type.
4. Verify correct configuration succeeds and modified configuration or a spoofed user-agent fails before receiving questions. Strict must also reject unapproved builds. Before the first attempt, change settings and confirm the old file/token fails; after entry confirm the editor is locked.
5. Save every supported response type; reload and recover without losing acknowledged answers. Disconnect briefly, reconnect before deadline and confirm pending saves are acknowledged.
6. Confirm the server enforces expiry despite changing the device clock; verify no receipt is shown for an unacknowledged offline submission.
7. Submit twice, confirm one immutable submission, and follow the quit link. Test supervisor exit and teacher unlock after failed verification.
8. Grade, release results with/without correct answers, and confirm withdrawn results are no longer available on refresh.
9. Check iPad touch targets, keyboard operation, focus indicators, landscape/portrait layouts, and question-image access.

These checks cannot be replaced by browser emulation. Record exact client/OS versions and outcomes.

## Capacity gate

Run the disposable-delivery benchmark in `tools/load_test.py` against a PostgreSQL staging deployment using 200 concurrent students. Record hardware, p95 saves, errors and acknowledged-answer integrity. Required: p95 under one second and zero lost acknowledged answers. Run backup/restore and service-restart recovery drills on staging.

Docker daemon availability, native-device availability and results from the above manual gates must be reported separately from passing unit tests.

## Local implementation results

- Backend test counts and database details are recorded in `validation-results.json`, including migration preservation and website configuration checks.
- Frontend response/state tests and SEB editor tests pass; TypeScript and the production bundle compile successfully.
- The HTTP smoke test validates all seven question types, account login, CSRF, student entry, save/submit, manual grading, result privacy and post-closure recovery through the proxy.
- The direct Linux-proxy workload completed 200 concurrent students, 1,200 acknowledged saves and 200 verified submissions, with zero errors. Save p95 was 0.455 seconds over six rounds at ten-second intervals.
- An earlier Mac-to-Docker host-port startup burst aborted after connection resets before attempts began. This remains a deployment-path limitation; the passing Linux test does not establish public HTTPS capacity.
- The production npm dependency audit reports zero known vulnerabilities after upgrading React Router.

Machine-readable evidence is in `validation-results.json`. The desktop Chrome configuration flow was exercised through the native accessibility UI: invalid JSON, creation without manual keys, advanced override indicators and redacted saved preview. Mobile visual checks, real SEB device checks and public-network HTTPS capacity remain unverified. Local backup/restore and restart drills passed.

Source finish review identified and repaired teacher-save overwrites, unguarded internal navigation, delayed device restoration, storage failures, timeout copy loss and low-contrast field edges. Regression tests cover acknowledgement reconciliation, retained timeout copies and answer equality across PostgreSQL JSON key order.

Website-configuration requirement mapping and outstanding native gates are recorded in [SEB acceptance](SEB-ACCEPTANCE.md). The generated profile matches the official Windows serializer fixture; synthetic proof tests do not execute native SEB.

The local restore drill reproduced all 18 model snapshots and protected media hashes, then verified recovery and submission through TLS with Secure cookies and anonymous-media rejection. The isolated HTTPS workload passed 200 students, 1,200 acknowledged saves and 200 submissions with p95 save latency 0.417 seconds and no errors. This uses a private CA explicitly trusted by the clients, not a public domain or a disabled certificate check.

WebKit compatibility work adds a Safari 12/ES2018 build target, secure UUID and JSON-copy fallbacks, sRGB color and layout fallbacks, and reachable native request-header verification when JavaScript proofs are unavailable. These source/build checks do not prove native SEB kiosk enforcement. Safari UI automation expired before it supplied evidence, so no Safari visual pass is claimed.

## Live proctoring acceptance

In a local seeded installation, create a Unified start delivery and open Live progress and its test in separate teacher and student browser sessions. Check that the lobby displays no questions, the class starts together, and starting closes admission while existing students can recover. Switch between class and individual pauses, check the frozen timer and retained answers, and exercise class extensions, announcements, hand requests, and private replies. Repeat admission and pause checks under each SEB verification mode.

Run `python3 tools/proctor_load_test.py http://localhost:8081 --students 200` against a seeded, disposable installation. The saved results include control detection latency, p95 autosave latency, acknowledgements and verified submissions. The test creates a disposable delivery and writes fictional attempts.


## Chat, recovery and adaptive refresh — 2026-12-05

- All 92 backend tests passed on PostgreSQL, including both concurrency checks. SQLite passed with the two PostgreSQL-only checks skipped. Migration drift check reports no changes.
- All 29 frontend tests passed, including scheduler fake-clock checks for a quiet minute, overlapping requests, hidden-page suspension, action postponement and failure backoff. TypeScript and production build passed.
- HTTP smoke checks passed for all seven implemented question types and both Automatic and Strict synthetic SEB proofs.
- The updated 200-student local HTTP/proxy workload made 600 quiet refreshes against a 3,000-request two-second baseline: an 80% reduction. It verified 1,200 acknowledged saves and 200 submissions; save p95 was 0.128 seconds. Maximum observed start/pause/resume detection times were 9.963/8.077/5.012 seconds. This matches the deliberate slower refresh tradeoff. This is local Docker capacity evidence, not public HTTPS or native-client acceptance.
- Chrome browser checks covered auto-opening announcement/private tabs, student help and raised hands, teacher search and private replies, announcement deletion, unified start, pause/resume with retained chat draft, keyboard moving/resizing, review navigation, server-backed early-submission policy, confirmation, recovery takeover preserving saved answers/flags, and post-submission code/QR/email controls. Email used DEBUG console output, not a real recipient.
- Actual browser server logs showed 14 status refreshes from 11:38:41 to 11:40:31 UTC, separated by about 8–9 seconds, and no delivery-metadata polling after entry. The entry timer is stopped while the attempt component runs.

The new behavior and recovery contracts are documented in [Chat, submission and recovery](CHAT-PROCTORING.md). Native SEB apps and physical camera scanning remain unverified. SMTP delivery requires configured infrastructure.


## Expanded exam tools and attempt management — 2026-12-05

- All **112 backend tests passed on PostgreSQL 17**, including concurrency checks. SQLite ran 112 tests with its two PostgreSQL-only checks skipped. No migration drift was detected.
- All **37 frontend tests passed**. TypeScript and the production build passed. The dependency audit reported zero known vulnerabilities. Tests cover safe structured rich content, plain-text compatibility, cursor-position alignment, CSP-compatible rendering, metadata save races, and PostgreSQL JSON key ordering.
- Final HTTP smoke checks passed for all seven implemented question types and Automatic/Strict synthetic SEB proofs. These do not execute native SEB.
- The adaptive 200-student workload made 600 quiet refreshes versus the previous 3,000-request baseline (80% fewer), verified 1,200 saves and 200 submissions, and measured 0.189-second save p95. Maximum start/pause/resume detection was 10.008/7.986/4.990 seconds.
- A separate expanded 200-student workload verified 1,200 rich working-state saves, 200 confirmed checkpoints, 200 fresh-session six-digit recoveries, and 200 bulk force submissions, with **zero lost acknowledged working data**. Save/checkpoint p95 was 0.221/0.168 seconds. Bulk save-later/release/force-submit requests took 0.309/0.166/0.273 seconds.
- Chrome acceptance covered the teacher information/actions dialog, bulk pause, independent searches, Trash/restore, recovery codes, saved-attempt release/reentry, retained essay formatting/annotations/eliminations/flags, timer hiding/final red warning, the reference-layout review grid, confirmed submission, and separate released results. Chat was checked on desktop and a 390px viewport, including full-width announcements, centered tabs, hand icon and resize control. Line reader keyboard movement/height and colored highlight notes were checked.
- A deliberate HTTP 503 rule scoped to one disposable student's save/checkpoint endpoints verified the failure path in the actual browser. The loading overlay cleared, retry guidance remained usable, the server flagged the final checkpoint as unconfirmed after timeout, and the pending device essay returned after teacher release and saved successfully. The temporary proxy rule was removed. A native click-focus issue found in the essay editor was fixed and rechecked.

The local load environment was an isolated Docker Caddy/Gunicorn/PostgreSQL instance using fictional seeded accounts. These are local capacity measurements, not public HTTPS acceptance. Native SEB on Windows/macOS/iPad, physical QR scanning, native IME behavior, and real SMTP delivery require devices/infrastructure unavailable here. No native or SMTP pass is claimed.

Behavior and operational details: [Expanded exam tools](EXAM-TOOLS.md). Reproducible structured-state workload: `tools/expanded_load_test.py`.
