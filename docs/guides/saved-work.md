# Save work for later and resume

Save for later is different from pausing: it preserves an attempt for a later sitting and lets the student reach a saved page with a quit control.

![Save-later and recovery state transitions](../assets/recovery.svg "Time freezes during saving/saved states. Authentication alone does not restart the clock; the released student explicitly resumes.")

## Save an attempt

1. Find the student or select a group in Live progress.
2. Open Actions/Bulk actions and choose **Save test for later**.
3. Confirm the selected attempts.
4. Wait for the current student device's checkpoint, up to 20 seconds.
5. Check the saved status and whether its final checkpoint was confirmed.

A checkpoint includes answers, rich essays, annotations, eliminated choices and flags. If the device cannot upload in time, ExaTest keeps the last acknowledged server work and marks the checkpoint unconfirmed. It never calls unreceived work uploaded. Device-local pending changes remain available for recovery on that device.

## Release or schedule

Choose Release saved work now, or set its availability time. Check closing time and remaining time before releasing. You can add/remove time, choose timed/untimed, relock, replace the resume code, force-submit acknowledged work, or move the saved attempt to Trash.

An unconfirmed checkpoint generates an inbox alert. Contact the student before continuing if unsent device work might exist. Retry/reconnect guidance appears when a checkpoint fails; a loading overlay must clear rather than trapping the student indefinitely.

## Student reentry

At the same delivery link, use the configured account credentials, long recovery code, teacher-generated QR ticket, or six-digit resume code. Leading zeroes matter for a numeric code. These methods authenticate the saved attempt; the student must then choose **Resume**. Opening the saved page alone does not start its clock.

Six-digit codes are unique within the delivery, work for 30 minutes from release/scheduled availability and are consumed by successful resumption. Long recovery credentials remain subject to teacher release, blocking and the closing schedule. A teacher can renew/replace the short code window when needed.

## Same attempt, preserved work

Resumption returns to the same attempt and saved remaining duration, capped by the current closing time. The rest of a unified class can continue while this student's time remains saved. Use Retake for a separate attempt; use Unsubmit/reopen for continuing an already submitted version.
