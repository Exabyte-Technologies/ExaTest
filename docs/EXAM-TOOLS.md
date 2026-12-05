# Expanded exam tools and attempt management

## Teacher workspace

Live progress groups controls into Admission, Exam controls, Timing, and Communication. Green signals readiness/opening/resumption, amber signals pauses or waiting, and red marks closures, blocks, and destructive actions. Labels remain visible alongside color.

Assistance combines student selection and search in one row. Search expands while the student picker becomes an icon; choosing the picker reverses that arrangement. The student response table has its own name/username search. Selection persists across searches, including hidden selected rows. With multiple selections, the row buttons become **Bulk actions** and target the selected set. Select-all applies to the current filter.

**Actions** opens student information, responses, working annotations, recovery, and activity tabs. Recovery values are retrieved on demand and audited, rather than distributed in routine roster refreshes. The dialog offers timing changes, individual pause/resume, force submission, saved-attempt controls, SEB continuation, retakes, and Trash. Bulk operations validate ownership and current control revisions, report ineligible students individually, and safely retry with a request ID.

**Move responses to Trash** is recoverable. Trashed attempts disappear from active monitoring, exports, statistics, admission limits, and student recovery. Trashing never unlocks frozen SEB settings. Restore preserves submitted answers/grades; formerly active attempts return saved and locked. Restoring a conflicting active account attempt is refused. No permanent purge is introduced.

## Save for later and reentry

1. The teacher selects **Save test for later**. The server freezes remaining time and enters Saving, allowing up to 20 seconds for the currently bound student device to upload a final checkpoint.
2. A successful checkpoint includes answers, essay documents, annotations, eliminated choices, and flags. The student sees **Answers saved for later**, recovery details, and Quit.
3. If the upload is unavailable or times out, the server preserves the last acknowledged work and records that the device checkpoint was not confirmed. Device-local pending work is retained. Failed uploads clear the loading overlay and offer retry/reconnection guidance; they are never labelled uploaded.
4. The teacher can release now, schedule release, revoke permission, replace the numeric code/renew its window, change remaining time, switch timing mode, force-submit acknowledged answers, or move the saved attempt to Trash.
5. Reentry authenticates using configured credentials, the long recovery code, a one-use QR, or a unique six-digit code at that delivery’s link. The student explicitly chooses Resume; merely opening the saved page does not start the clock.

Six-digit codes are unique within a delivery, retain leading zeroes, and work for 30 minutes from release/scheduled availability. Successful resumption consumes the code. Codes use a keyed digest for lookup; failed lookups have shared database limits of five per session per minute and thirty per IP/delivery per five minutes. Successful classroom logins do not consume failure budgets. Long recovery codes and credentials remain usable after the short-code window, subject to teacher release, blocking, and closing-time rules.

Saved time stays frozen while the rest of a unified exam continues. Resumption uses the saved student’s remaining time, capped by the current scheduled closing time. Extend that closing time before releasing a saved attempt after it has passed. Account reentry resumes the same saved attempt rather than creating another. Retakes remain separate attempts; a name-entry retake credit applies to the bound browser (or after recovering the granted attempt), consistent with self-reported guest identity. The finished page includes Start another attempt, with server limits still enforced.

## Timing and results

Choose timed or untimed when publishing; individual accommodations/actions can also make an attempt untimed. Untimed removes the individual duration, permits manual submission, and still respects a configured closing time. Without a closing time, it ends only through submission or a teacher action.

Students may hide ordinary timed countdowns. A teacher-configurable final warning, default five minutes, forces the timer visible and red. A scheduled cutoff also produces the final warning for untimed/paused attempts. Timer display uses server-corrected local time; the server decides expiry.

The finished page displays confirmation and recovery controls. **View results** opens a separate results page beneath the existing allowed exam URL prefix. Scores never appear automatically on the finished page and remain unavailable until teacher release. Existing frozen SEB configurations need no regeneration for these routes.

## Writing and reading tools

- Essays use a structured ProseMirror editor: bold, italic, underline, strike-through, headings, lists, indentation, alignment, quotations, undo/redo, and a word/character count. Existing plain text imports without losing line breaks. Teacher grading and results render approved formatting; plain-text answers remain available for compatibility. The server validates node/mark types, nesting, document size, and the 50,000-character text limit. Arbitrary HTML, links, scripts, and embeds are not accepted.
- Students can highlight question/option text in yellow, green, blue or pink, add notes to highlights, and keep whole-question notes. Offsets use Unicode code points so non-ASCII text remains aligned with server validation. Teachers can review these working annotations; they do not change grading.
- The option-eliminator icon sits beside supported question titles. It exposes reversible per-option strike-through controls for multiple choice, multiple select, and true/false. Eliminating an option does not alter an answer; selecting an eliminated option restores it visually.
- The line reader is draggable vertically, has adjustable window height, supports arrow keys, and leaves answer controls reachable beneath its shading.
- Check your work uses a responsive numbered grid based on the supplied reference: filled answered squares, dashed unanswered squares, and red review flags. Back and Submit remain below the grid, with confirmation before submission.
- Chat has full-width announcement messages, equal centered tabs, a plain draggable title/close control, a yellow raised-hand icon above Send, and a round diagonal resize handle with pointer and keyboard controls.

Answers, formatting, notes and flags share revision-controlled autosaves and device recovery. Edits made during an in-flight save are preserved. Blocking requests use a translucent loading overlay; normal autosaves remain unobtrusive. The existing single adaptive refresh stream remains in use.

## Verification

Automated checks, browser observations, and both 200-student workloads are recorded in `VALIDATION.md` and `validation-results.json`. The expanded workload is reproducible with:

```sh
python3 tools/expanded_load_test.py http://localhost:8083 --students 200
```

Use a seeded disposable instance only. It verifies rich working state before/after checkpoints, fresh-session numeric recovery, and bulk force submission. Physical Windows/macOS/iPad SEB launch, native keyboard/IME behavior, and real SMTP delivery still require the corresponding devices/infrastructure; local browser and synthetic-proof checks do not establish those native results.
