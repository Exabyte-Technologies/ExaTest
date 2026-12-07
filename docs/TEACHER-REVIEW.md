# Teacher review, grading, reports, and student access

## Student exit and QR recovery

The app offers Exit SEB before entry, in the unified waiting room, after a confirmed save for later, and after submission. Running, paused, and final-checkpoint states do not offer an exit. The server checks the bound attempt's current state immediately before returning the configured SEB quit link. A waiting student's attempt remains enrolled and follows normal unified class timing after exiting. The existing supervisor-password emergency exit remains available.

This uses SEB's configured quit-link behavior. The website controls its own exit actions; it does not add a new operating-system enforcement mechanism or change already-frozen profiles.

Recovery-code forms also offer **Scan recovery QR**. Camera frames and uploaded QR images are decoded on the device using a locally bundled decoder. The scanner validates the installation's public origin and delivery before redeeming the existing one-use ticket. Manual long-code, six-digit-code, and ticket entry remain available. Camera capture stops on close, success, or page hiding.

Camera scanning requires a supported client, camera permission, a secure browser context, and camera-enabled SEB settings. The website's camera option maps to Windows capture and modern Apple capture settings for newly generated profiles. Existing frozen profiles retain their settings and can use manual entry. Results-only recovery refuses in-progress attempts without taking over their student session.

## Teacher account settings

Open Account settings from the header icon. Display-name changes apply immediately. Password changes require the current password and matching confirmation, retain the current session, and invalidate other login sessions. Email changes require the current password and verification at the new address. The old email remains the login until the one-use, 24-hour verification succeeds. A pending change can be cancelled. Email transport failures preserve the existing login and pending state.

## Reopening submitted attempts

**Unsubmit / reopen** works for individual or bulk selections. Assign 1–1,440 remaining minutes or choose untimed. The prior submission, grades, student annotations, teacher markings, and private notes are archived under their submission version. Answers remain in the same attempt, which returns saved and locked pending teacher release. Reopening is refused if the same student account already has another active attempt.

The server withdraws that attempt's results independently of the delivery's result-release setting. Resubmission recomputes automatic grades and requires fresh manual marking. **Release revised result** requires completed grading; the class result-release setting must also permit student access. Saved resumption still respects the current closing time. Previously disclosed answers cannot be made unknown by reopening an attempt.

## Review and grading

Open the delivery's **Grading** tab beside **Accommodations** to launch named or anonymous grading in the separate workspace. The tab also shows submitted/fully graded/needs-grading/review counts, remaining ungraded responses, withheld revised results, average/median/range, a ten-band score distribution, and question-level average points and full-credit rates. Statistics count current submitted attempts, including separate retakes, and exclude archived, reopened, and trashed work. Overall score summaries require fully graded work; question statistics include scored responses from partially graded work and display sample sizes. Use **Refresh statistics** to update on demand. A failed refresh retains the prior data and its timestamp, with a visible error. No additional background polling is added.

The student Actions dialog groups Overview into identity, status, timing, and activity cards. Responses are summarized in a bounded scrolling list. Annotations are part of the response views rather than a separate tab.

- **View as student & mark** opens a new teacher tab with one question at a time, locked responses, student highlights/notes, and a teacher marking panel. Student chat, timer, submit, flagging, and elimination controls are absent.
- **Open answer sheet & mark** opens a stacked view of all questions, all choices, selected/correct markers, rich essays, and the same marking controls.
- The delivery's **Grading workspace** supports by-student, by-question, needs-grading, and teacher-review queues. Named and anonymous sessions are available. Anonymous sessions return candidate labels instead of identity fields and keep candidate order stable. Names written inside free responses cannot be automatically concealed.

Use **Refresh queue** to include new arrivals and refresh grading status on demand. Existing candidate labels and order remain stable. The workspace does not continuously poll the delivery.

Review requires delivery work-viewing permission; marking and private grading notes require grading permission. Shared access must be accepted first. Only submitted work can be marked. Active attempts show the last server-saved responses read-only; archived submission versions remain read-only. Teacher previews never bind or replace a student session.

Marks, feedback, private notes, and review flags share a grading revision. Saving from a stale tab returns a conflict and preserves local edits for review. Navigation warns about unsaved marking changes. Ordinary actions time out after 30 seconds so loading overlays do not remain indefinitely.

Drawing tools include pen, highlighter, rectangle, ellipse, arrow, eraser, undo/redo, and clear. Drawings are stored as validated geometry anchored to the question/answer/submission version, with normalized coordinates on a canonical 720px response surface. Student annotations and teacher markings are separate. Teacher feedback, drawings, and highlight comments appear with released results; private notes remain teacher-only.

## Reports and credential exports

**Reports & recovery exports** supports one attempt, selected attempts, or all non-Trash attempts. Reports contain identity or anonymous candidate labels, submission version/status, totals, question-by-question answers and correct choices, marks, feedback, and drawings. Unsubmitted or incompletely graded work is labelled provisional. Archived versions can be exported from their review view. Private teacher notes are excluded.

Formats are individual PDF, combined PDF, ZIP of individual PDFs, and score-summary CSV. Downloaded PDFs can be printed. Report timestamps include the chosen browser timezone. PDF rendering runs in the separate `export-worker` service using trusted application HTML and bundled fonts; external network requests are blocked. Database work stays outside the renderer's event-loop thread.

Jobs expose progress, cancellation, retry, and authenticated downloads. Reopen **Recent exports for this delivery** to resume checking or download an existing job. Downloads expire after one hour; the worker removes expired files and snapshots. Interrupted rendering jobs become eligible for retry after their five-minute lease expires. Keep `export-worker` running for rendering and cleanup. This does not add a student/proctor polling stream; only an open pending-export dialog polls with increasing intervals and skips hidden-page requests.

Recovery exports contain long codes, available short codes with expiry, and optionally one-use QR tickets. QR tickets expire ten minutes after generation, including while a file is being prepared. Treat these exports as credentials. Access is audited and requires recovery-export permission; anonymous grading must be left before generating identifying recovery exports.

Roster managers can select students and generate replacement passwords, then print login cards or export CSV. Existing hashes cannot be recovered. Replacement requires explicit acknowledgement that passwords change across all shared rosters. Plain passwords are returned only in the immediate no-store response, kept in page memory, and discarded on close. They are not stored for reprinting.

## Local validation limits

Chrome browser and local HTTP checks do not establish native Windows/macOS/iPad SEB acceptance. Native exit interception, physical camera scanning, native permissions/IME, and real SMTP delivery require the corresponding devices and infrastructure. Actual automated counts, rendered-file observations, and capacity measurements are recorded separately in `VALIDATION.md`.
