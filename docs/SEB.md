# Safe Exam Browser delivery

## Configure an exam on the website

1. Create a delivery and enable **Require Safe Exam Browser**. New deliveries default to **Automatic, no manual keys**. ExaTest generates the `.seb` file and its Config Key on the server.
2. Set navigation, clipboard, writing tools, camera/microphone, taskbar, clock, display and quitting options in the guided editor. Optional allowed/blocked website patterns are separate from the protected exam resources. Platform labels describe where a setting is supported; native/OS permissions still apply.
3. Open **Advanced SEB settings** for supported native settings as JSON. These values override guided controls. The searchable reference lists accepted keys, types and values. Unknown settings, wrong types, and managed settings are rejected. This is a validated subset of SEB settings, not an arbitrary native configuration importer. Additional resources support Windows web resources only, not embedded files or application installation.
4. Save the one-time supervisor password securely. It is used for manual quitting and configuration administration, and is separate from student credentials. The effective saved configuration preview hides password hashes and salts.
5. Download the saved configuration, or share the student `/join/<id>` link. Automatic mode is ready immediately; no local configuration editor or manual key registration is needed. Students still need the official SEB app.
6. Test on the actual devices and approved SEB versions before exam day. The site attempts `sebs://` launch for HTTPS (`seb://` for explicit local HTTP development) and provides an explicit button, configuration-download fallback and official installation link. Browser/OS policies can require a click or confirmation; a website cannot install or force-open SEB.

The `.seb` file uses standard gzip-wrapped `plnd` with a compressed XML property list and a binary exam-key salt. It is not encrypted and contains no test questions, grading keys or student credentials. Password/certificate encryption and managed-device provisioning are outside this release.

## Automatic and Strict verification

**Automatic** checks the URL-bound Config Key generated from the saved settings. Official SEB documentation explicitly supports server-generated configuration and Config Keys. This verifies the configuration; it does not independently attest a particular official client binary or device.

**Strict** additionally checks one or more approved Browser Exam Keys. These are specific to the configuration and each SEB platform/build. They cannot be replaced with a server-generated Config Key. To use Strict mode:

1. Choose Strict on the website and save the settings.
2. Download the current saved file. Open the **unchanged** file in each approved official SEB build and copy its Browser Exam Key. Do not resave it in the local editor.
3. Enter those keys in **Approved Browser Exam Keys**. A Strict delivery is ready only after at least one key is registered.
4. Repeat for changed settings or newly approved builds.

Existing deliveries migrate to Strict with their exact stored settings, Config Key and Browser Exam Keys preserved, including ongoing attempts. New deliveries created through the API or website default to Automatic.

## Updates and locking

Only the delivery owner can edit or view private configuration data. Saving changed options, switching verification mode, or resetting the supervisor password atomically generates a new file/key, increases the configuration revision, invalidates old launch/download tokens and clears Strict-mode Browser Exam Keys. Unchanged saves preserve the existing file/key/revision. Password hashes survive ordinary option changes.

Concurrent updates require the current revision; stale writes return `409` and must be reloaded explicitly. After the first attempt starts, all SEB settings, verification mode, approved keys and password reset are frozen. Create another delivery to change them. The update and student-entry paths lock the same delivery row to serialize this boundary.

ExaTest manages the start/quit URLs, password hashes, salts, JavaScript/WebView policy, verification switches and exam resource rules. Advanced JSON cannot replace them. Block rules cannot match the ExaTest host. Camera/microphone access, when enabled by a teacher, remains subject to native device permission and is restricted to the site origin by the proxy.

## Proof verification

- The frontend calls `SafeExamBrowser.security.updateKeys()` where available, then reads URL-bound Config Key and Browser Exam Key hashes from the native JavaScript API. Modern supported SEB clients are required.
- JavaScript proofs are checked against the exact exam document URL. Header fallback uses the actual API request URL, including its query string. A claimed page URL alone is never accepted as proof.
- Automatic requires a valid Config Key; Strict requires both valid proofs. User-agent strings are not evidence of SEB.
- Proofs are checked on entry, running-attempt recovery and every protected read/save/submission. Failed verification locks continuation while preserving previously acknowledged answers until a teacher unlocks it.
- Public delivery metadata contains no raw keys or effective settings. Launch URLs are short-lived bearer tokens bound to the configuration revision.
- All exam fonts/assets are self-hosted. Modern Apple WebView uses navigation filtering, not legacy content filtering. Additional teacher-approved sites expand the resources available during the exam.

Standard SEB integration is not hardware attestation. Use trusted HTTPS and appropriate supervision and device controls for the exam’s stakes. Native Windows/macOS/iOS/iPadOS acceptance remains a deployment gate; source-code parity and synthetic API proofs do not establish kiosk enforcement.

## Exit and recovery

Students receive a receipt only after the server confirms submission. Its explicit quit URL is configured in SEB. Knowing this URL does not submit an attempt. Supervisors may use the quit password for technical problems.

Recovery codes give access to one attempt. Recovery rebinds it to a new browser session and invalidates the prior session. Account holders can also resume by signing in. Name-entry attempts require their recovery code after losing the original session; a matching name does not establish identity.

Pending answers are queued in IndexedDB on that device during short interruptions. Server deadlines continue. Late pending answers are not silently counted as submitted; fully offline exams are unsupported.

## References

- [Config Key and JavaScript API](https://safeexambrowser.org/developer/seb-config-key.html)
- [Integration and Browser Exam Keys](https://safeexambrowser.org/developer/seb-integration.html)
- [Configuration keys specification](https://safeexambrowser.org/developer/documents/SEB-Specification-ConfigKeys.pdf)
- [Configuration file format](https://safeexambrowser.org/developer/seb-file-format.html)
- [Official downloads](https://safeexambrowser.org/download_en.html)
