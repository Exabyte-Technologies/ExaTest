# Sharing, teacher inbox, and device indicators

## Invitations and access

The header Inbox icon shows unread invitations and actionable updates. New shares of tests, rosters, and deliveries require the recipient to **Accept access** in their inbox. Declining, reading, or archiving an invitation does not grant access. Permission increases also require acceptance; reductions and revocation take effect immediately. Existing test and roster shares are migrated as accepted with their previous rights.

Open **Sharing and access** on a test or roster, or the delivery's **Sharing** tab. Start with a preset, then optionally enable **Advanced permissions**. Dependencies are shown consistently: grading/report exports require viewing work, recovery exports require recovery access, and starting a unified exam requires closing entry. Presets are conveniences; the server checks individual permissions on every action.

| Resource | Simple presets |
| --- | --- |
| Test | Viewer, Editor, Co-manager |
| Roster | Use roster, Manage students, Co-manager |
| Delivery | Observer, Proctor, Grader, Co-manager |

Delivery permissions separately cover admission, unified start, class/student pause, adding/removing time, accommodations, submission policy, saved-work management, reopening, Trash/restore, announcements, private assistance, recovery, result release, grading, exports, SEB configuration, and sharing delegation. An observer sees progress without responses, keys, private conversations, recovery codes, or grades. Viewing work allows read-only review; private grading notes and marking require grading permission. Recovery credentials and SEB supervisor configuration each require their own permissions.

Recipients see both the owner and sharing teacher's name/email, and can **Leave shared access** themselves. Owners can revoke any share. Teachers with delegation permission can issue and manage only their own grants and cannot grant rights they do not hold. Leaving or losing a parent share removes dependent access. Parent reductions are persisted through the chain; later upgrades cannot silently restore removed child permissions. Pending offers are revision checked and cancelled when their authority ends. **Cancel pending change** preserves previously accepted access.

Sharing a test or roster does not share any delivery or student results. Deliveries are shared separately. Access is checked again for review pages, images, queued export workers, job status and downloads. Revoking access prevents subsequent requests; already downloaded information cannot be recalled. Owners retain full control.

## Inbox behavior

Notifications cover invitations and decisions, access changes, student assistance, low/critical battery, prolonged disconnection, unconfirmed saved-work checkpoints, grouped grading/submission milestones, and ready/failed exports. The inbox does not create an alert for every answer save. Repeated events update one grouped item. Alerts requiring a permission disappear when the recipient loses it. Notification bodies exclude student answers, private message text, credentials and teacher notes.

Use All, Unread, Invitations, or Exam alerts, mark individual/all items read, archive/unarchive, or load older entries. Pages contain up to 50 entries. Reading an invitation does not accept it.

The badge checks at most once per minute while visible; the open inbox checks every 30 seconds. Hidden pages stop requests, failures back off, and refresh requests are serialized. Existing student/proctor adaptive refresh remains in place.

The existing `expire_attempts --loop` worker scans for connection/checkpoint and grouped progress alerts at most every 30 seconds. The export worker produces export notifications. Keep both workers running.

## Student clock and battery

A compact local clock uses the existing server-time offset. Battery readings use the browser's Battery Status API when available, without prompting or blocking entry. Unsupported clients show **Battery status unavailable**. Actual support varies by browser/OS/SEB build and secure context; a website cannot supply battery measurements a client does not expose.

While discharging, 20% triggers a low warning and 10% triggers a critical warning. Students see a small dismissible notice; teachers with **Receive exam alerts** receive an inbox item. Charging or recovery above 25% rearms warnings. Battery data is advisory, not an integrity signal. It piggybacks existing successful live/save requests, normally at most once per minute with threshold/charging changes sent on the next request. No separate battery polling endpoint or timer is added. Offline warnings reach teachers after connectivity returns.

## Layout and submission

Response search/actions align on one toolbar; recovery/export actions have consistent gaps; assistance picker/search icons match input height. Student chat has a round resize handle centered on its corner (one quarter inside), without a footer strip, with pointer and arrow-key resizing. The timer toggle uses eye/hidden-eye icons. Final-time warning rules still force the timer visible.

Submission confirmation appears only on **Check your work**. Navigating to a question dismisses it; returning requires a new Submit click. Receipt actions stretch to equal height and **Finish & exit** uses the dark primary style.

See [validation evidence](VALIDATION.md) for automated/local checks and native-device limitations.
