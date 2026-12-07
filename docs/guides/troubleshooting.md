# Troubleshooting and common questions

## The test link does not open SEB

Confirm the official SEB app is installed and the device is supported. Allow the operating system's open-app prompt. Use the explicit launch button or download/open the configuration if protocol launch is blocked. Ask the teacher to confirm the exact delivery link and readiness. A browser-only practice delivery does not require SEB.

## Verification fails

Use the configuration downloaded for this delivery. Automatic mode checks the Config Key; Strict also requires the teacher to register an approved client build's Browser Exam Key. A modified/stale configuration or unapproved Strict build can fail. Settings lock after the first attempt; create a new delivery if a different profile is required. Do not assume changing a user-agent proves SEB use.

## A student cannot join

Check opening/closing times, admission state, required SEB proof, assigned roster, entry mode and attempt limits. Closing entry affects new joins, not students already testing. Unified waiting students need the proctor's start. Self-entered names do not override an account-only delivery.

## Answers look unsaved or the connection drops

Keep the device/page open and reconnect. Check acknowledgement, not just what is visible in the input. Pending local work is device-specific. A save conflict requires current server state/reconciliation, not blind repeated overwriting. Late work is not accepted after expiry. Teachers should check contact timestamps and unconfirmed checkpoints.

## Saved work will not resume

Check teacher release/scheduled availability, code expiry/leading zeroes, blocked status and closing time. A saved attempt needs explicit Resume after authentication. The teacher can renew a numeric code or extend the close before release. A used/expired QR needs a fresh one-use ticket.

## Camera or battery is unavailable

Camera scanning requires suitable device support, permission, HTTPS and enabled SEB capture settings. Upload a QR image or enter a code manually. Battery readings depend on the browser API; the student indicator is hidden if unavailable. The website cannot infer a missing battery reading.

## Results or grades are missing

Check class release, manual grading completeness and any per-student revised-result hold after reopening. Teachers need accepted work-viewing/grading rights. A revoked export permission also blocks existing download links.

## Sharing or inbox looks delayed

New access/increases require acceptance by the recipient. Read/Archive is not acceptance. Check the current revision and dependency chain. The badge updates around once a minute and inbox around every 30 seconds; refresh explicitly if needed. Hidden pages back off. Operators should check workers for delayed progress/export alerts.

## Exports or email fail

Ask the operator to check the export worker, storage/fonts and logs for rendering failures. Retry an eligible job before it expires. Verify SMTP settings for account verification/password/recovery mail. Development console email prints locally and does not reach a real mailbox.

## Can I use every question type from the roadmap?

No. The seven current types are listed in [question types](questions.md). Roadmap ideas, native SEB acceptance and production capacity must not be inferred from a browser screenshot or a synthetic proof check.
