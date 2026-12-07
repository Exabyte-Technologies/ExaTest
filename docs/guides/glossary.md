# Glossary and status reference

| Term | Meaning |
| --- | --- |
| Test | Editable draft questions and marking definitions |
| Version / snapshot | Immutable question content published for a delivery |
| Delivery | Student link plus entry, timing, SEB and release policy |
| Attempt | One student's work/state in a delivery |
| Submission version | Archived/current hand-in version of an attempt after reopening |
| Roster | Group of reusable student accounts |
| Owner / grantor / recipient | Resource owner, teacher issuing access, and teacher receiving it |
| Config Key | Verification value derived from the generated SEB configuration |
| Browser Exam Key | SEB client/build verification key used additionally by Strict mode |
| Checkpoint | Final device upload requested during Save for later |
| Acknowledged save | Work the server confirmed receiving |
| Recovery code | Long credential for return to the delivery's attempt |
| Resume code | Six-digit saved-attempt credential, with a release/expiry window |
| QR ticket | One-use, short-lived recovery credential in a generated QR |

## Attempt states

| State | Student experience | Normal next steps |
| --- | --- | --- |
| Waiting | Enrolled unified lobby, no questions | Proctor starts, or allowed exit while waiting |
| Running | Answering, unless paused/blocked | Save, pause, checkpoint or submit |
| Paused | Held answering UI; ordinary time frozen | Resume; closing cutoff can still expire |
| Saving | Final checkpoint requested; blocking work in progress | Confirmed saved state or unconfirmed timeout |
| Saved | Answers preserved, remaining time frozen, continuation locked/released | Teacher release and explicit student Resume, or force submission |
| Submitted | Confirmed receipt; work locked | Grading/results or teacher reopening |
| Blocked | Verification/security hold | Proctor assistance/unblock after investigation |
| Not started | Exam closed before the waiting attempt began | No counted attempt; teacher guidance |
| Trash | Recoverably excluded from ordinary lists/recovery/statistics | Authorised restore; formerly active work returns saved/locked |

Paused/blocked are conditions layered on lifecycle state. Exam closing rules and individual/class conditions can combine. Read the specific eligibility reason rather than assuming every action is available from a label alone.

## Common distinctions

- Close entry affects joining; Pause exam affects students already testing.
- Pause keeps an active sitting held; Save for later permits a later, teacher-released continuation.
- Retake creates a separate attempt; Reopen archives a submitted version and continues the same attempt.
- Result release permits viewing; Submission confirmation proves hand-in.
- Proctor chat belongs to the delivery; Tawk chat belongs to documentation support.
- Time of day is a compact clock; the timer is remaining exam time.
