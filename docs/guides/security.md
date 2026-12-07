# Security, privacy and data handling

## Authentication and access

Teachers require verified accounts. Cookies are HttpOnly and Secure in production, with SameSite protection; unsafe requests also require CSRF. Student attempts are bound to their authenticated/recovered browser session. Recovery moves that binding and closes the previous session's access.

Owners have full resource rights. Accepted grants are checked server-side for reads, commands, images, grading, recovery, SEB configuration and export processing/download. Sharing a test/roster never implies delivery-result access. Delegation cannot exceed current authority; reductions and removal constrain dependent access.

## Identity limitations

Name entry is self-reported. Browser-session limits cannot establish per-person uniqueness. Generated student accounts are reusable login identities, not physical identity verification. Battery readings/contact signals are advisory. SEB restricts the client environment according to its supported configuration, not a guarantee against every form of misconduct.

## Credentials and secrets

Student passwords and recovery authentication values are hashed/digested. Existing student passwords cannot be retrieved. Replacement passwords appear only in the immediate no-store response and page memory. Recovery/QR access is deliberate and audited, not included in ordinary teacher roster refreshes. QR tickets are one-use and ten-minute; numeric saved-attempt codes have scoped expiry and failure limits.

Keep `.env`, databases, media, backups and downloaded credentials out of public source. Use trusted HTTPS. Protect supervisor passwords and approved Browser Exam Keys according to your school's process.

## Work integrity and rendering

The server enforces deadlines, state transitions, revision checks and permissions. Rich essays, student annotations and teacher geometry are validated; arbitrary HTML/scripts/SVG are not accepted as work. Question media has access checks. Reports exclude private notes and renderer network access is blocked. Export files/snapshots expire after one hour.

## Support chat and external resources

The documentation loads Tawk.to support chat only on docs pages, including the docs embedded in Help. It is separate from proctor chat. No teacher identity, exam answer, recovery code or private message is automatically added to the widget. Users should avoid sending sensitive exam data through a general support conversation. Tawk may set its own service data/cookies under its policies; operators should account for this in their installation's notices.

Application/exam pages retain a restrictive CSP; only documentation responses permit the widget's sources and same-origin framing. Fonts and product visuals are served locally. Support outages do not prevent reading static guides.

## Operations and limitations

Keep backups encrypted and access restricted. Monitor logs, disk, database health, queue workers and HTTP/save latency. Django admin includes account administration and read-only audit events. No permanent student-response purge UI, school SSO, high availability or general retention-policy engine is introduced. Data lifecycle obligations and operational access are the installation operator's responsibility.
