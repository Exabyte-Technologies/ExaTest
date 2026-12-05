# Chat, submission and recovery

Delivery owners have two chat panels in Live progress. Announcements reach the class; Student assistance shows the selected attempt's private conversation. Search by name or username, then use the status and attempt time to distinguish attempts. Histories scroll above their composers and offer older-message pagination. Deleting an announcement asks for confirmation, hides its text from student responses and records the deletion in the audit trail.

Students use Chat in the waiting room, paused view or exam. Its Announcements and Proctor chat tabs share a closable, draggable, resizable window. Move and resize buttons support arrow keys; small screens use a viewport-sized window. New announcements and proctor replies open the matching tab without taking answer focus. Initial history and a student's own messages do not reopen the window. Drafts remain when switching tabs, closing chat, or moving between running and paused states. Raising/lowering a hand is in Proctor chat.

Review & submit opens a separate Check your work view within the exam's existing URL, preserving SEB URL verification. It shows answered, unanswered and flagged questions, with links back to each question. Back returns to the exam. Submit opens a confirmation before final submission.

The owner can turn off Allow early submission in Live progress. The server rejects early manual submission with `423`, even if an older page still shows an enabled button. Students may continue saving until their deadline. Expiry submits the last acknowledged answers. Existing deliveries retain early submission enabled after migration.

## Quieter refresh

| Page/state | Normal refresh interval |
| --- | --- |
| Working student | 8 seconds |
| Paused student | 5 seconds |
| Waiting room or entry form | 10 seconds |
| Teacher Live progress | 10 seconds |

Requests are staggered and refreshes do not overlap. Hidden or offline pages stop status refreshes and check immediately on return/reconnection. Failures back off; the teacher scheduler caps its backoff at 60 seconds. Successful student saves include current exam status and chat deltas, postponing a separate refresh. The entry-form timer stops once the attempt opens. The teacher uses lightweight roster updates and fetches full attempt details on roster/status changes. Answer autosaves retain their existing cadence. The displayed timer runs locally and the server remains authoritative.

Student editing is held after 20 seconds without a successful server contact. Admission and pause restrictions take effect on the server immediately; the page displays them on its next successful save or refresh. This deliberately trades the former two-second update rate for lower server traffic. Messages use per-channel cursors, bounded pages, deletion tombstones and delivery-ordered commits to avoid missing concurrent messages.

## Recovery

Students see their reusable recovery code only after submission. The receipt offers an optional email field and a one-use QR link. Teachers can fetch a selected student's code or generate a QR on demand, including during a live attempt. Routine monitor responses do not include codes. Owner recovery access is audited.

QRs encode a random ticket, rather than the reusable code. Only its SHA-256 digest is stored. A ticket expires after 10 minutes, is consumed once under a database lock, and transfers the session binding. Active attempts require the usual SEB proof before consumption; a blocked attempt requires the teacher to unlock it first. Previously issued recovery codes remain valid. Newly retrievable codes use HMAC and require the installation's `SECRET_KEY` to survive backup/restore; preserve old keys in `SECRET_KEY_FALLBACKS` when rotating them.

Scanning opens the delivery launch page. New profiles enable `startURLAppendQueryParameter`, using SEB's [documented query forwarding](https://www.safeexambrowser.org/developer/documents/SEB-Specification-ConfigKeys.pdf#page=39) where the client supports it. Existing frozen profiles are unchanged. Clients that do not forward the ticket can use the displayed one-time ticket in the recovery field after launching their original configuration. Native Windows/macOS/iOS device acceptance remains necessary; synthetic proofs do not establish native compatibility.

Recovery email is session-bound to a submitted attempt, validates the address and allows three successful sends per attempt per ten minutes. Transport failures return an error. Configure SMTP for real delivery; DEBUG defaults to console output, so local checks do not send external email.

## Verification

See [validation evidence](VALIDATION.md) and `validation-results.json`. Run `tools/proctor_load_test.py` only against a seeded disposable installation. It creates 200 fictional students by default, measures a quiet waiting period using ten-second refreshes, then checks start, pause, resume, saves and submission. Its gates are at least 70% fewer quiet refreshes than two-second polling, save p95 below one second, and no lost acknowledged answers.
