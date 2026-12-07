# Share tests, rosters and deliveries

Every new share requires acceptance in the recipient teacher's Inbox. Sharing a test does not share its deliveries, student responses or roster. Invite verified teachers by their registered email.

## Send an invitation

1. Open Sharing and access on a test/roster, or the delivery's Sharing tab.
2. Enter the recipient's registered email.
3. Choose a simple preset.
4. Optionally enable **Advanced permissions** and adjust individual rights.
5. Send the invitation. The resource remains unavailable to a new recipient until accepted.

| Resource | Presets |
| --- | --- |
| Test | Viewer, Editor, Co-manager |
| Roster | Use roster, Manage students, Co-manager |
| Delivery | Observer, Proctor, Grader, Co-manager |

![Sharing with presets and advanced permissions](../assets/screens/sharing.webp "Start with an access preset, then refine permissions grouped by task.")

## Understand advanced permissions

Presets are conveniences; actual permissions determine every action. For example, seeing progress need not reveal answers, grading need not reveal recovery credentials, and pausing need not allow closing entry. The [permission reference](permissions.md) lists every supported right.

Required dependencies are retained consistently: grading/report exports require viewing work; recovery exports require recovery access; starting a unified exam requires closing entry. You cannot delegate rights you do not currently hold.

## Change or cancel

Permission increases require a new acceptance. Previously accepted access remains until that decision, except any reductions apply immediately. Reductions and revocation do not need acceptance. **Cancel pending change** cancels an upgrade while preserving accepted access. Stale or superseded invitations cannot be accepted.

The owner can remove any share. Delegated managers can manage only grants they issued. A recipient sees the owner's name and the sharing teacher's name/email, and can choose **Leave shared access** themselves.

## Delegation and dependent access

A teacher needs Manage sharing to invite further teachers. Their grants cannot exceed their own authority or form a cycle. Leaving/revoking a parent removes dependent access. Reductions persist down the chain, and invalid pending offers are cancelled. Restoring more rights to a parent later cannot silently restore rights already removed from a child.

Existing test/roster shares from older installations migrate as accepted with equivalent previous rights. Grant checks apply to pages, commands, images, review, queued export processing and downloads. Information already downloaded cannot be recalled.
