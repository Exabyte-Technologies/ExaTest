# Tests, deliveries and attempts

Understanding these three records makes the rest of ExaTest easier to use.

| Record | What it contains | What changes independently |
| --- | --- | --- |
| Test | Editable questions, descriptions, images, points and marking definitions | Editing a test does not rewrite an already published delivery. |
| Delivery | An immutable published test version plus entry, timing, SEB and result settings | Each delivery has its own student link, attempts and sharing permissions. |
| Attempt | One student's identity, answers, working state, timing, status and submission | A retake is a separate attempt. Reopening keeps the attempt but archives the previous submission version. |
| Roster | Reusable student accounts | The same accounts may be reused across deliveries and shared teachers. |

## Publish, then deliver

A teacher authors a draft, creates a delivery and distributes its entry link. Publishing freezes a test version. If a question needs changing for a future class, edit the draft and create a new delivery; students in the existing delivery continue with its original snapshot.

Sharing a draft or a roster does not automatically share a delivery, student responses or results. [Share each resource explicitly](sharing.md).

## Entry and identity

Account entry uses a username/password from the assigned roster. Name entry requires first and last name and can collect teacher-defined extra fields. Self-entered names do not prove identity. Account attempt limits follow the account; name-entry limits cannot reliably identify the same person across unrelated browser sessions.

## Timing and authority

The server decides when a deadline expires and what work was saved. The student clock display is corrected using server time, but changing a device clock cannot extend the exam. Acknowledged saves are authoritative. Pending changes on one device are a recovery aid, not confirmation that work reached the server.

## Permissions and ownership

Owners retain full control. Shared teachers receive only their accepted permissions. A co-proctor may see student progress without seeing answers; a grader can receive access to work without receiving SEB supervisor settings or recovery credentials. See the [complete permission reference](permissions.md).
