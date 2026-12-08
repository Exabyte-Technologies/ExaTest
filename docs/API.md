# API v1

All paths start with `/api/v1`. JSON is the default format. Obtain a CSRF cookie with `GET /session`, then send it in `X-CSRFToken` on unsafe methods, including anonymous student entry. Cookies are HttpOnly, Secure in production, and SameSite=Lax. Teacher and student permissions are checked server-side.

| Resource | Operations |
| --- | --- |
| `/session` | GET current teacher identity and CSRF cookie |
| `/auth/{register,login,logout,verify,resend,reset,reset-confirm}` | POST account lifecycle |
| `/tests` | GET accessible tests; POST new test |
| `/tests/{id}` | GET draft; PATCH edit/archive; POST independent copy |
| `/tests/{id}/shares` | GET permissions/grants; POST invite/update; PATCH cancel pending offer; DELETE revoke/leave |
| `/tests/{id}/media` | POST PNG/JPEG/WebP image, normalized to JPEG |
| `/rosters` | GET accessible rosters; POST new roster |
| `/rosters/{id}` | GET students; POST bulk generate accounts or attach an account already accessible through another roster |
| `/rosters/{id}/shares` | GET permissions/grants; POST invite/update; PATCH cancel pending offer; DELETE revoke/leave |
| `/rosters/{id}/students/{student}/reset` | POST one-time replacement password |
| `/deliveries` | GET owned/accepted shared deliveries; POST immutable publication |
| `/deliveries/{uuid}` | GET public metadata (permission-scoped teacher fields when authorized); PATCH authorized settings |
| `/deliveries/{uuid}/launch` | POST short-lived configuration and `sebs://` URLs |
| `/deliveries/{uuid}/config?token=...` | GET SEB configuration |
| `/deliveries/{uuid}/verify` | POST SEB proof check |
| `/deliveries/{uuid}/enter` | POST account or name entry; resume existing running account attempt |
| `/deliveries/{uuid}/recover` | POST recovery code and SEB proof for running attempts |
| `/deliveries/{uuid}/results` | POST student credentials to view the latest submitted attempt |
| `/deliveries/{uuid}/monitor` | GET permission-scoped attempt records; POST authorized account accommodation |
| `/deliveries/{uuid}/export` | GET private CSV export |
| `/attempts/{uuid}/{read,save,submit}` | POST session-bound student operations with SEB proof while running |
| `/attempts/{uuid}/manage` | PATCH authorized grades, extra minutes or unlock |
| `/media/{uuid}` | GET authorized image |
| `/health` | GET database-backed health check |

## Question and attempt contracts

Question `type` is one of `mcq`, `multiple_select`, `true_false`, `blank`, `short`, `essay`, `numerical`. Every question has a stable UUID, prompt and positive points. Choice answers are option indices. Blanks use accepted strings and an optional case-sensitive flag. Numerical answers and tolerance use decimal strings. Short/essay rubrics are teacher-only.

Published delivery snapshots contain complete grading definitions. Student question serializers include only ID, type, prompt, points, options and image URL until correct answers are explicitly released.

A save submits a full `answers` object, `flags`, and its last server `revision`. The server locks the attempt and returns `409` for stale revisions. Accepted saves increment the revision. Clients must reconcile conflicts rather than overwrite unseen saves. Submit is idempotent once completed. Server time and deadline are returned so clients can correct their clocks; only server time is authoritative.

SEB proof is `{url, configKey, browserExamKey}` inside the `seb` object. Key fields are the native URL-bound hashes, not raw keys. Raw approved Browser Exam Keys are teacher-only settings. Recovery is scoped to one delivery and moves the attempt’s session binding.

## Permissions

Owners have all resource permissions. Accepted grants provide individual capabilities from the resource catalog. All new shares and permission increases require inbox acceptance; reductions/revocation apply immediately. Existing test/roster shares migrate with equivalent accepted rights. Tests, rosters and deliveries have independent access. Review, grading/private notes, recovery, exports, SEB configuration and each proctor/attempt command check separate permissions. Observer progress responses redact work and secrets. See [Sharing and inbox](SHARING-INBOX.md).

- `GET /{tests|rosters|deliveries}/{id}/shares`: catalog, presets, prerequisites, current permissions, owner and permitted grant rows.
- `POST /{kind}/{id}/shares`: registered teacher `email` plus `preset` or `permissions`; 202 for an acceptance-required invitation, 200 for an immediate reduction. Repeating the same pending offer is idempotent.
- `PATCH /{kind}/{id}/shares`: `email`, `action: cancel_invitation`; preserves accepted access.
- `DELETE /{kind}/{id}/shares`: revoke by `email`, or `leave: true` for self-removal. Dependent delegation is removed.
- `POST /invitations/{uuid}/decision`: `action: accept|decline` and exact `revision`; recipient-only, stale decisions return 409.
- `GET /inbox`: `filter: all|unread|invitations|exam`, optional `archived=1`, signed `cursor`; returns `items`, unread count and next cursor (50/page). `summary=1` returns only unread count.
- `POST /inbox`: `action: read_all`. `PATCH /inbox/{id}`: `action: read|archive|unarchive`. Neither grants invitation access.

Teacher resource serializers include `permissions`, owner/sharing attribution and self-leave metadata. Export jobs and grading sessions remain private to their creator and additionally require current resource permission. Installation administrators use Django admin for account operations.

Name-entry identity is self-reported. Account attempt limits are enforced across sessions; guest limits are per browser session and cannot establish per-person uniqueness. Optional information fields apply to either entry mode. Results can remain provisional until every manually graded question has a mark.

## Website-managed SEB configuration

`GET /seb/settings-schema` requires a verified teacher and returns schema version, guided defaults, typed supported native settings, platform labels and protected keys. Create a delivery with `seb_verification_mode: "config"` (default) or `"strict"`, and optional:

```json
{
  "seb_options": {
    "settings": {"allowSpellCheck": false},
    "advanced": {"allowSpellCheck": true, "showReloadButton": true},
    "allowed_urls": ["https://reference.example.com/*"],
    "blocked_urls": ["https://reference.example.com/answers/*"]
  }
}
```

Advanced values override guided values. Only schema-supported keys are accepted. Teachers with `configure_seb` receive `seb_options`, `seb_config_revision`, redacted `seb_effective_settings`, `seb_locked`, private `browser_keys` and a revision-bound `config_url`. Public responses expose only mode/readiness alongside ordinary delivery metadata.

PATCH configuration with the current integer `seb_config_revision`; missing/stale revisions return `409`. Changing options/mode or sending `reset_quit_password: true` regenerates the profile and clears approved keys. Register Strict keys in a subsequent PATCH using the returned revision. Invalid updates are atomic. Every configuration write is rejected after an attempt exists. Existing deliveries retain Strict policy and exact stored profiles on migration.

Automatic proofs require `{url, configKey}`. Strict additionally requires `browserExamKey`. Values are URL-bound SHA-256 hashes from the native JavaScript API, not raw keys. Header fallback hashes the actual API request URL rather than the exam document URL.

## Live proctoring

Set `start_mode` to `independent` (default) or `unified` when creating a delivery. In Unified start, entry returns the student's own recoverable attempt in the waiting room. It has no questions. The proctor starts one shared clock and closes admission. Reopening entry gives new arrivals the remaining shared time plus their individual accommodation.

- `GET /deliveries/{id}/proctor` returns the authorized, permission-scoped live roster, contact timestamps, hand queue, and announcements. Add `?attempt={attemptId}` for the selected student's private conversation.
- `POST /deliveries/{id}/proctor` accepts an `action` and UUID `request_id`. Actions are `close_entry`, `open_entry`, `start`, `pause_class`, `resume_class`, `extend_class` (with `minutes`), `announce` (with `text`), `pause_student`, `resume_student`, `resolve_hand`, and `teacher_message`. Student-specific actions take `attempt_id`, and a private message also takes `text`. Reusing the same request ID and action safely retries the command.
- `POST /attempts/{id}/live` returns the session-bound student's state, timer, hand request, and messages without returning questions. `POST /attempts/{id}/assistance` takes `action: "hand"` with `raised`, or `action: "message"` with `text` and a UUID `request_id`. Both endpoints use the same SEB proof as answer operations when required.
- Keep sending the answer `revision` on saves and submissions. Also send the last `control_revision`. A waiting or paused attempt, or a write using an obsolete control revision, returns `423` and current live state. Fetch the attempt with `read` after the waiting period to load its questions. The server keeps the scheduled cutoff while paused and submits acknowledged answers at that cutoff, with individual accommodations applied.

## Incremental chat, submission policy and recovery

`allow_early_submission` is a boolean on deliveries and live attempt state, defaulting to `true`. The owner may PATCH it or use proctor action `submission_policy` with `allowed`. When false, manual early submit returns `423` with current live state; deadline expiry still submits acknowledged work.

Chat responses use `{items, cursor, older_before}`. Each item includes `id`, `kind`, `text`, `created_at`, and `deleted`. Student `live`, `assistance`, and successful `save` responses contain `chat`. Send `after` for changes, or `before` for older history. The owner proctor response contains `announcements` and `conversation` pages; query with `announcements_after`, `conversation_after`, or the corresponding `_before` parameters. Keep separate cursors, merge items by ID, and remove deleted items. A delta's `older_before` does not replace the oldest history boundary already loaded. Page sizes are bounded at 50 changes; advance only to the returned cursor.

Proctor action `delete_announcement` takes `message_id` and the usual UUID `request_id`. Deleting announcements requires `delete_announcement`. Deletions return empty text and `deleted: true` to clients that had already loaded the message. The owner roster includes `username`, `started_at`, `last_seen`, and `answered_count` for search and lightweight progress updates.

- `POST /attempts/{id}/recovery/code`: teacher with `recovery` or bound submitted student; returns `recovery_code`. Entry, live and routine owner-monitor responses omit this code. Submitted student attempt reads include it.
- `POST /attempts/{id}/recovery/qr`: teacher with `recovery` or bound submitted student; returns `image` (SVG data URL), `url`, and `expires_at`. The fragment contains a one-use, ten-minute ticket.
- `POST /attempts/{id}/recovery/email` with `email`: bound submitted student only. Returns `sent: true` after transport success, `503` on transport failure, and validation errors for invalid addresses or rate limits.
- `POST /deliveries/{id}/redeem` with `ticket` and active-attempt `seb` proof: atomically consumes the ticket and rebinds the attempt. Invalid proof, blocked attempts, expired tickets and consumed tickets fail without allowing a takeover.
- `POST /deliveries/{id}/launch` optionally accepts `recovery_ticket`; the generated launch/configuration URLs forward it to clients supporting query forwarding. Old profiles can use manual ticket entry. Settings and Config Keys are not regenerated for recovery.

## Expanded attempt lifecycle and working tools

Deliveries add `timing_mode` (`timed`/`untimed`) and `timer_warning_minutes` (1–60, default 5). Untimed still respects a configured close and permits manual submission. Owner PATCH can adjust the warning and `closes_at`; use individual actions to change timing after attempts exist. Account accommodations accept `untimed: true`. Existing deliveries/attempts migrate as timed.

Student attempts add `saving` and `saved` statuses, `timing_mode`, checkpoint/release metadata, `essay_documents`, and `annotations`. A null deadline is no longer sufficient to infer untimed mode. Existing plain answer strings and recovery codes remain supported.

| Endpoint | Contract |
| --- | --- |
| `GET /attempts/{id}/information` | Permission-scoped details, eligibility reasons, annotations, and recent attempt/class-control activity; also supports owned Trash records. |
| `POST /deliveries/{id}/commands` | Authorized command with `request_id`, `attempt_ids` (1–200), `expected` mapping IDs to control revisions, `action`, and optional `params`. Returns per-attempt `outcomes` with `applied` and `detail`. Stale controls return `409` before command application; mismatched retry payloads fail. |
| `GET /deliveries/{id}/monitor?trash=1` | Authorized Trash records; normal monitor/proctor/export paths omit them. |
| `POST /attempts/{id}/checkpoint` | Session-bound final upload during Saving. Send answer `revision`, `control_revision`, normal working fields, and required SEB proof. Returns the saved attempt with checkpoint confirmation. Late/stale uploads cannot overwrite accepted work. |
| `POST /attempts/{id}/resume` | Explicitly resumes a released saved attempt, checking schedule, closing time, block and SEB proof before starting its remaining clock. |
| `POST /deliveries/{id}/resume-code` | Accepts `code` as a six-character numeric string plus required SEB proof. Binds the saved attempt during its release/code window; explicit Resume consumes the code. |

Command actions: `add_time`, `remove_time`, `pause`, `resume`, `set_timed`, `set_untimed`, `force_submit`, `save_later`, `release_saved`, `revoke_release`, `replace_code`, `unblock`, `retake`, `trash`, and `restore`. Timing commands use integer `params.minutes`; scheduled release uses timezone-aware `params.available_at`. Force submission uses the last acknowledged work. Mixed-state commands skip ineligible records explicitly. Delivery membership and current action permission are checked for every requested ID. Request IDs make retries idempotent.

`save` and `checkpoint` additionally accept:

```json
{
  "essay_documents": {
    "essay-question-uuid": {
      "type": "doc",
      "content": [{"type": "paragraph", "content": [{"type": "text", "text": "An essay", "marks": [{"type": "strong"}]}]}]
    }
  },
  "annotations": {
    "question-uuid": {
      "note": "Review this question",
      "eliminated": [0],
      "highlights": [{"id": "stable-highlight-id", "target": "prompt", "start": 0, "end": 5, "color": "yellow", "note": "Working note"}]
    }
  }
}
```

Essay documents are permitted only for essay questions; the server derives their plain answer text. Approved nodes are document, paragraph, heading, lists/list items, block quote, text and line break, with limited marks/alignment. Highlight targets are `prompt` or `option:{index}`; ranges use Unicode code points, colors are yellow/green/blue/pink, and notes are limited to 10,000 characters. Eliminations are independent of answer choices. Owner review includes annotations, while objective grading ignores them.

Saved student reads include their long recovery code and current short code. Routine teacher roster/monitor responses continue to omit recovery codes. The owner can retrieve them through the existing audited recovery action. Existing SEB checks remain required on checkpoint, numeric recovery and resumption.

## Teacher account, review, grading, and exports

| Endpoint | Contract |
| --- | --- |
| `GET /account` | Verified teacher's name, current email and pending email; no credential hashes. |
| `PATCH /account` | `action: name` with `name`; `password` with `current_password`, `password`, `confirmation`; `email` with `current_password`, `email`; or `cancel_email` with `current_password`. |
| `POST /account/confirm-email` | One-use signed `token`, expires in 24 hours; atomically changes email and login identity. |
| `POST /rosters/{id}/reset-batch` | Roster manager; 1–200 `student_ids`, `confirm_shared_reset: true`; replaces shared-account passwords and returns one-time plaintext `credentials` with `Cache-Control: no-store`. |
| `POST /deliveries/{id}/exit` | Student session plus SEB proof when required; returns the configured quit URL only when no bound attempt is running/paused/saving. |
| `GET /attempts/{id}/review` | Requires `view_work`; optional grading `session` and archived `version`; complete locked responses, answer keys, student annotations, grading metadata and response anchors. Does not bind a student session. |
| `PATCH /attempts/{id}/grading` | Requires `grade_work`; submitted/current version only; requires exact `submission_version` and `grading_revision`. Accepts per-question `grades`, `teacher_markings`, `private_notes` and `teacher_review_flags`; stale writes return 409. |
| `POST /deliveries/{id}/grading-sessions` | Creates named or `anonymous: true` grading context with stable candidate labels/order. |
| `GET/PATCH /grading-sessions/{id}` | Owner session metadata/queues; PATCH `anonymous` changes identity mode; `refresh: true` appends new attempts while preserving candidate labels/order. Review/export requests carry its ID to preserve anonymous presentation. |
| `GET/POST /deliveries/{id}/exports` | GET lists the latest 20 unexpired jobs without snapshots; an anonymous `session` filters identifying exports. POST accepts `kind: reports|recovery`, `format: individual|combined|zip|csv`, optional selected `attempt_ids` (omit for all), grading `session`, single archived `version`, IANA `timezone`, and `include_qr` for recovery PDF cards. Returns 202 with job metadata. |
| `GET/POST /exports/{id}` | Owner job state/progress; POST `action: cancel|retry`. Files and snapshots expire after one hour. |
| `GET /exports/{id}/download` | Job creator with current export permission, ready and unexpired; private no-store file response. |

Attempt commands additionally accept `reopen` with `minutes: 1..1440` or `untimed: true`, and `release_result`. Reopen archives an immutable submission snapshot, increments `submission_version`, clears current grades/teacher markings, and returns the same attempt to saved/locked state. `results_withheld` prevents revised results appearing through a previously released delivery until explicitly released again after grading. Existing answers and student annotations remain intact. Active-account conflicts are refused per selected attempt.

Teacher markings are question-ID maps containing an exact server `anchor`, `strokes`, and optional text `highlights`. A stroke has an ID, `tool: pen|highlighter|rectangle|ellipse|arrow`, a supported color, normalized width, and normalized `[x,y]` points. Bounds, size, allowed keys and geometry are validated; arbitrary SVG/HTML is not accepted. Anchors bind to immutable question content, answers, rich documents and submission version. Student reads include teacher markings only after result release, with private anchors blanked; they never include private notes or history snapshots.

QR redemption additionally accepts `results_only: true`; this rejects unsubmitted attempts before consuming the ticket or binding a session. Camera scanning performs decoding locally and submits the same ticket/code APIs as manual recovery. It accepts only the current delivery at the current or server-declared public origin.


Student `live` and `save` may include advisory `battery: {level: 0..100, charging: boolean}` or both null for unavailable. Malformed telemetry is ignored without blocking answers. It does not change the answer/control revision. Authorized proctor rows include battery level, charging and last-read time. Low/critical warnings are deduplicated and permission-filtered in the inbox. The browser coalesces these readings onto existing requests, normally no more than once per minute.

## Structured questions and protected question services

The private question definition contains `schema_version: 2`, `config`, `key`, `grading_mode` and optional `partial_credit` for the 15 added types. `blank` remains the legacy Text answers identifier. Public questions project an allowlisted config and omit all keys/rubrics; published definitions are immutable. Stable UUIDs identify nested options, blanks, cells, regions and spans.

Structured answers use a discriminated `kind`: dropdown/hot-text `selected`; ordering `order`; cloze/Likert/table `values`; matching `links`; hotspot `points`; classification `assignments`; drawing `strokes`; coding `source`; media `files`; slider `value`. See [question guides](guides/questions.md) for modes and marking. Existing string/index responses remain compatible. Malformed kinds, IDs, non-finite numbers and oversized structures are rejected.

Upload start accepts optional stable client `upload_id` (a UUID, making start retries idempotent), `question_id`, `name`, `source` (`upload` or `recording`), `size` for ordinary files, optional `mime`, `control_revision` and the normal SEB proof. Parts use multipart fields `file` (at most 1 MB), `part`, SHA-256 `sha256`, `control_revision` and JSON-serialized `seb`. Numbered retries with identical bytes are idempotent; conflicting/out-of-order parts fail. Complete uses `action: complete`. DELETE cancels an unfinished session. All writes lock/recheck the bound attempt and reject stale control revisions, pause and deadlines. GET metadata and protected originals/derivatives require the teacher's `view_work` permission or a permitted bound student session.

Author reference upload accepts a multipart `file` on a test with edit permission. Reference info/pages and response-PDF info/pages expose authenticated compatible previews and extracted text; pending pages return 202 with Retry-After. Range downloads are authenticated and private/no-store. Failed originals remain teacher-accessible. Images, PDFs and nested rich references are copied/remapped with test ownership; private keys cannot grant students access to unrelated media.

Code-run requests accept only `question_id`, `source`, `stdin`, `control_revision` and proof for students, or a validated private coding `question`, `source` and `stdin` for a teacher with edit access. The server controls runner URL/token, flags and resource caps. The catalog returns active pinned ID/name/version triples. A queued run returns 202 and an ID; poll its status with backoff. Source is not executed in the web app. Output becomes unavailable after an exam control change. Missing runners do not prevent saving source.

Code execution can be disabled with an empty `COMPOSE_PROFILES` deployment variable; enable with `COMPOSE_PROFILES=code-runner`. `GET /session` exposes `code_execution_enabled`. When disabled, the teacher language-catalog endpoint returns `ready:false`, `execution_enabled:false` and the pinned editor-only language choices without contacting a runner. Publishing and source submission/marking remain available; execution requests are rejected before queueing, and run-status responses omit old output.
