# Reports, printing and exports

Reports & recovery exports can target one attempt, selected attempts or all non-Trash attempts. Report export and recovery export are separate permissions. Jobs remain private to their creator and also require current resource permission when checked, processed or downloaded.

## Generate student reports

1. Select students if you want a subset, or leave selection empty for all eligible attempts.
2. Open Reports & recovery exports.
3. Choose student reports, format and any available grading-session/version context.
4. Generate and wait for the queued/rendering job to become ready.
5. Download; print a PDF through your normal PDF viewer if required.

Reports include submitted version/status, identity or anonymous candidate labels, totals, questions, chosen/correct answers, rich responses, scores, feedback and teacher drawings. Unsubmitted/incompletely graded work is labelled provisional. Private grading notes are excluded. Archived submission versions can be exported from their review view.

| Format | Use |
| --- | --- |
| Individual PDF | One selected student's report |
| Combined PDF | A single printable document for the selected group/all |
| ZIP | Separate student PDFs packaged together |
| Score-summary CSV | Tabular scores/status for further authorised analysis |

## Export recovery credentials

Choose Recovery codes to print PDF cards or export a CSV list. This includes long codes and available short-code expiry information. PDF cards can optionally include one-use QR tickets. QR tickets expire ten minutes after generation, even while the export is being prepared. Treat downloaded credential files as private and distribute them only to the intended students.

Roster password cards/CSV are a different feature: they generate replacement passwords, require the relevant roster permission and show plaintext only in that immediate response. [Roster credentials](rosters.md) explains shared reset effects.

## Job progress and failure

Reopen Recent exports for this delivery to inspect or download a prior job. The open pending-job dialog checks progress at increasing intervals and skips hidden pages. Cancel or retry through the available controls. Failed exports produce an inbox notification; ask the administrator to check the export worker if failures continue.

Ready files and snapshots expire after one hour and are cleaned by the worker. Rendering leases older than five minutes become retryable. Losing export permission blocks future processing/download even for an existing job. Already downloaded files cannot be recalled.

PDF rendering uses trusted application HTML, bundled fonts and isolated Chromium without external network access. Long responses may span pages; timestamps use the requested browser timezone. See the Technical section for worker operation.
