# Website SEB configuration acceptance

Implementation and evidence updated on 2026-12-05. This records software evidence; native-client and production deployment gates remain open.

| Requirement | Implementation and evidence |
| --- | --- |
| Configure on the website | Guided controls, platform labels, validated Advanced JSON and searchable registry. Chrome creation and editing exercised. |
| Generate file and key without manual setup | Automatic mode is the API/UI default; server generates `.seb` and Config Key. New deliveries ready without Browser Exam Keys. |
| Retain stronger build checks | Strict requires Config Key plus an allowlisted Browser Exam Key. Missing/wrong keys fail; valid proofs complete attempts. |
| Preserve existing exams | Migration defaults old deliveries to Strict and retains exact stored settings, key and allowlist. Migration preservation regression passed. |
| Protect managed settings | Start/quit URLs, password hashes, salts, JS/WebView/verification settings and essential URL rules cannot be overridden. Unknown keys/types and blocking the exam host fail validation. |
| Avoid stale changes | Atomic regeneration, revision conflicts, revision-bound token invalidation, Strict key clearing and no-op preservation covered by backend/API checks. |
| Freeze after entry | Delivery-row locking serializes updates and entry; all configuration mutations freeze after any attempt starts. Backend and HTTP checks passed. |
| Keep private configuration private | Owner-only editor/schema, redacted preview, public endpoint key/settings privacy tests passed. |
| Verify native proof URLs correctly | JavaScript document-URL checks and request-URL header fallback tests passed. Automatic and Strict synthetic HTTP proofs tested. |
| Match SEB’s key algorithm | Complete supported-profile fixture matches the unchanged official Windows `Json.cs` serializer compiled under .NET 8, including binary salt, mixed-case keys, nested resources and Unicode/quotes/backslashes. Fixture records source URL and SHA-256. This does not execute the SEB app. |
| Preserve test delivery functionality | Full suite: 67 backend tests on PostgreSQL (66 previously on SQLite), 22 frontend tests, TypeScript/build, migration drift check. Proxy smoke covers all seven implemented question types, saving, recovery, submission, grading and release. |
| Browser experience | Chrome: invalid JSON is rejected without saving; Automatic delivery ready without manual keys; override labels and redacted preview visible; saved clock change advances revision 1 to 2. |

## Outstanding native checks

The official SEB app is not installed in this environment; no Windows or iPad device is available. Real protocol launch, native file import/key parity, per-platform setting enforcement, OS permissions, quitting and recovery must be checked with exact SEB/OS versions as described in `VALIDATION.md`. No native compatibility or kiosk-enforcement claim follows from the synthetic proofs.

The isolated local restore matched all 18 model snapshots and protected media hashes. Restored recovery/submission and secure cookies passed over verified local TLS. A 200-student local TLS workload passed 1,200 saves and 200 submissions with no errors and p95 saves of 0.417 seconds. Native/mobile visual checks and public-network deployment remain unverified. File encryption/certificate provisioning, arbitrary native setting import remain outside the original first-release scope.

## Expanded question-system acceptance (2026-12-07)

The 22-type expansion adds protected uploads/capture, PDF references, interactive controls and a same-origin coding-editor frame. Capture/upload flags and the editor URL are derived from the published snapshot before the SEB profile freezes. Multipart proofs are checked with the same Config Key rules. Native Windows, macOS and iPadOS checks remain **unverified**: test device permission prompts, record/stop/playback, file picker and protected PDF fallback, pointer/touch/keyboard interactions, code-frame focus/typing, pause/expiry and recovery. No suitable native SEB clients/devices are available in this local environment. Browser and synthetic-proof checks do not prove kiosk enforcement.
