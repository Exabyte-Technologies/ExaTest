# Inbox and notifications

The workspace header's Inbox icon shows an unread count. Open it to accept invitations and review grouped updates requiring attention.

## Invitations

An invitation names the sharing teacher and shows offered permissions. Choose **Accept access** or Decline. Reading, archiving or marking all read does not accept an invitation. Accepting an outdated revision fails; refresh and review the current offer. A cancellation or lost sharing authority prevents acceptance.

![Teacher inbox with an invitation](../assets/screens/inbox.webp "Example inbox. Invitation acceptance is separate from marking an item read.")

## What generates updates

- Sharing invitations, acceptance/decline and access changes.
- Student messages/raised hands for teachers with assistance access.
- Low/critical supported-device battery and prolonged connection loss for teachers receiving exam alerts.
- Unconfirmed save-for-later checkpoints.
- Grouped submitted/grading progress milestones, excluding trashed work.
- Ready or failed report/recovery export jobs for their creator.

Routine answer saves do not create notifications. Repeated events update grouped items rather than flooding the inbox. Notification bodies omit answers, private message text, credentials and teacher-only notes. Permission-specific alerts stop being visible if that permission ends.

## Find and manage items

Use All, Unread, Invitations or Exam alerts. Mark individual items/all read, archive an item or include archived items to unarchive it. Load older entries when a page has more than 50. Open delivery/test/roster links appear only while you retain access.

## Update intervals

The visible badge checks normally no more than once per minute, including route changes. An open inbox checks every 30 seconds. Hidden pages stop checks, failures back off and refresh requests are serialized. The existing expiry worker scans connection/checkpoint/progress alerts at most every 30 seconds; the export worker produces export completion/failure alerts.

If an expected alert does not arrive, refresh, check permissions and ask an administrator to verify workers. In-exam messages remain available in the delivery/student chat independently of inbox presentation.
