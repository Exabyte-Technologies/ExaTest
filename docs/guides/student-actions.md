# Individual and bulk student actions

Use **Actions** beside a student in Live progress. The dialog shows a structured Overview, bounded Responses list, Recovery tools and Activity. Some tabs or controls are absent when your permissions do not allow them.

## Select and inspect

The response-list search matches names and usernames. Select checkboxes for a group; select-all applies to the current filtered rows. Selection persists through searches, including selected students no longer visible. With multiple selected students, row buttons say **Bulk actions** and target the selected set, not only the row you click. Review that set before applying an action.

Overview groups identity, status/marks, timing/continuation and activity. Technical details and eligibility reasons explain why an action may be unavailable. Responses offers both student-style and stacked answer-sheet review in new tabs. Recovery credentials appear in a separate audited popup rather than the roster.

## Action reference

| Action/API name | Effect and important conditions |
| --- | --- |
| Pause / resume (`pause`, `resume`) | Stop/restore an individual student's answering. A class pause still applies. |
| Add time (`add_time`) | Extend eligible remaining time; a scheduled closing cutoff can still limit it. |
| Remove time (`remove_time`) | Reduce remaining time; review carefully because expiry may submit saved work. |
| Set timed (`set_timed`) | Assign remaining timed minutes to an eligible attempt. |
| Set untimed (`set_untimed`) | Remove the individual duration, while keeping a closing cutoff. |
| Force submit (`force_submit`) | Submit last server-acknowledged work, not unsent text still on a disconnected device. |
| Save test for later (`save_later`) | Freeze time and request a final checkpoint before saved/locked state. |
| Release saved work (`release_saved`) | Permit resumption now or at a scheduled availability time. |
| Relock (`revoke_release`) | Withdraw saved-attempt resumption permission. |
| Replace resume code (`replace_code`) | Replace/renew the six-digit code/window for saved reentry. |
| Unblock (`unblock`) | Clear a teacher-remediable SEB/security block after checking the cause. |
| Grant retake (`retake`) | Permit another attempt; does not overwrite the previous submission. |
| Move responses to Trash (`trash`) | Recoverably remove the attempt from ordinary monitoring, statistics, exports and recovery. |
| Restore (`restore`) | Restore submitted work; previously active work returns saved/locked. Account conflicts can prevent restoration. |
| Unsubmit / reopen (`reopen`) | Archive the previous submission/marks and return the same attempt to saved/locked with specified remaining minutes or untimed mode. |
| Release revised result (`release_result`) | Release a fully regraded reopened submission, also subject to class result-release policy. |

## Apply safely

Choose an action, enter its parameters, review eligibility and confirm. The server rechecks permissions, attempt membership, state and control revisions. Ineligible records are explicitly skipped/reported rather than silently changed. Refresh details after a conflict and review again. Reusing the same request ID retries the same command safely; changing a retry payload is refused.

A translucent loading overlay appears for blocking commands. Wait for the result before trying a competing action. Mixed-state selections may produce different outcomes for individual students.

## Trash and history

Trash is recoverable; no permanent purge is provided. Trashing does not unlock a frozen SEB profile. Restoring cannot create a second active attempt for the same account. Reopening preserves prior submission history and annotations while clearing current grades/teacher markings for fresh marking. The student must be released before resuming; previously disclosed correct answers cannot be made unknown.
