# File, audio and video responses

## Limits and readiness

| Response | Default / installation ceiling | Teacher choices |
| --- | --- | --- |
| File upload | 25 MB per file; one file initially, up to five | Allowed extensions, count, smaller size |
| Audio | Five minutes and 25 MB | Smaller duration/size; existing-file fallback |
| Video | Five minutes and 100 MB | Smaller duration/size; existing-file fallback |
| Whole attempt | 500 MB acknowledged bytes | Operator can lower `ATTEMPT_ASSET_LIMIT_MB` |

Supported ordinary files are PDF, PNG, JPEG, WebP, UTF-8 TXT/CSV and macro-free DOCX/XLSX/PPTX. Extension and content must agree. Office files are download-only. Files are private; do not place the media directory behind a public static-file route.

Before entry, students check required browser APIs, an actual binary recovery-storage round trip, and camera/microphone permissions without starting the exam clock. Recording requires a secure context and operating-system permission in addition to SEB permission. Localhost is suitable for local checks; other devices need reachable trusted HTTPS. Existing-recording upload fallback is **off by default** and only appears if the teacher permits it. A successful API check is not native SEB certification.

## Student workflow

Choose files or start recording. Audio/video controls show elapsed time; video offers a live preview, and available devices can be selected. Stop to upload and process the recording, then play the compatible saved result. A replacement recording asks for confirmation and keeps the previous saved response until the replacement uploads. Removing an attachment changes the response, not historical audit records.

Chunks are checksummed and acknowledged in sequence. A device copy in IndexedDB, stored as binary buffers for WebKit compatibility, supports retry after a network interruption or navigation. **Resume upload** sends only missing bytes. **Discard device copy** asks for confirmation and cancels an unfinished server upload. Device storage can be unavailable or cleared; it is recovery assistance, not proof that the server saved a response.

Status distinguishes **uploading**, **processing/validating**, **ready**, **failed** and **cancelled**. Only ready files count as complete. A failed media response can remain visible while other answers continue saving. Read the error and replace it or ask the proctor. Pending work blocks deliberate submission until handled; forced submission still obeys the server cutoff.

## Pause, expiry and recovery

Capture stops when the question becomes disabled. New chunks require a running attempt and matching control revision. Bytes arriving after pause, expiry, checkpoint or submission are rejected. Finalization seals only bytes already acknowledged by the server; a recording prefix can be incomplete and may fail decoding. Acknowledged interrupted recordings are retained for the teacher and do not replace an earlier saved recording automatically.

Recovery/checkpoint/reopen keeps structured answers and protected attachments under the same attempt permissions. Failed originals remain accessible to teachers for inspection. Teacher review also lists other retained uploads for the question, separately from the answer selected for marking. Unacknowledged bytes cannot be retroactively accepted after the deadline. If resumed with permission and time, a student can retry retained device work.

## Processing and privacy

Run the separate media worker with FFmpeg and Poppler installed. Recordings normalize to compatible AAC/H.264 playback; originals remain protected. PDF/image/document inspection runs in a bounded child process. Recordings have protocol, resolution, duration, CPU and output limits. The worker container has resource limits and no code execution service credentials beyond its app configuration.

File names, voices, images and source text can reveal identity even during anonymous grading. Anonymous mode hides account identity, but cannot anonymize submitted content. In reports, large files/recordings are represented by metadata and protected original links; viewers still need authorized access.
