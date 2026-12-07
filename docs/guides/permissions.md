# Permission reference

Owners retain all permissions. Shared teachers receive only the currently effective accepted set. Presets are shortcuts; each permission below is checked separately.

Dependencies: `grade_work` and `export_reports` require `view_work`; `export_recovery` requires `recovery`; `start_exam` requires `close_entry`. Every set includes its resource's base viewing right.

See [sharing](sharing.md) for invitation/reduction/delegation behavior and [student actions](student-actions.md) for parameters and eligibility.

## Tests

| Permission | Allows |
| --- | --- |
| `view` | View test |
| `edit` | Edit questions and details |
| `copy` | Make an independent copy |
| `archive` | Archive or restore test |
| `publish` | Publish deliveries |
| `manage_sharing` | Manage sharing |

### Presets

| Preset | Included permissions |
| --- | --- |
| view | `view`, `copy` |
| edit | `view`, `copy`, `edit`, `archive` |
| manager | `view`, `edit`, `copy`, `archive`, `publish`, `manage_sharing` |

## Rosters

| Permission | Allows |
| --- | --- |
| `view` | View student accounts |
| `use` | Use accounts in deliveries |
| `add_students` | Create or attach students |
| `reset_passwords` | Reset passwords and issue login cards |
| `manage_sharing` | Manage sharing |

### Presets

| Preset | Included permissions |
| --- | --- |
| view | `view`, `use` |
| manage | `view`, `use`, `add_students`, `reset_passwords` |
| manager | `view`, `use`, `add_students`, `reset_passwords`, `manage_sharing` |

## Deliveries

| Permission | Allows |
| --- | --- |
| `view_progress` | View student progress |
| `view_work` | View responses, answer keys and marks |
| `grade_work` | Grade work and private grading notes |
| `open_entry` | Open entry |
| `close_entry` | Close entry |
| `start_exam` | Start unified exam |
| `pause_class` | Pause or resume class |
| `pause_student` | Pause or resume students |
| `add_time` | Add time |
| `remove_time` | Remove time |
| `set_timing` | Change timed/untimed mode |
| `accommodations` | Set accommodations |
| `force_submit` | Force submit |
| `save_later` | Save work for later |
| `release_saved` | Release or schedule saved work |
| `revoke_release` | Relock saved work |
| `replace_code` | Replace resume codes |
| `unblock` | Unblock students |
| `retake` | Grant retakes |
| `trash` | Move responses to Trash |
| `restore` | Restore responses |
| `reopen` | Reopen submissions |
| `release_result` | Release revised results |
| `announce` | Send announcements |
| `delete_announcement` | Delete announcements |
| `assist_students` | Private student assistance |
| `recovery` | View recovery codes and issue QR tickets |
| `release_results` | Release or hide class results |
| `show_answers` | Configure released answer visibility |
| `export_reports` | Export reports and score summaries |
| `export_recovery` | Export recovery credentials |
| `edit_settings` | Edit delivery schedule and settings |
| `submission_policy` | Change early-submission policy |
| `configure_seb` | Configure SEB and supervisor credentials |
| `receive_alerts` | Receive exam alerts |
| `manage_sharing` | Manage sharing |

### Presets

| Preset | Included permissions |
| --- | --- |
| observer | `view_progress` |
| proctor | `view_progress`, `open_entry`, `close_entry`, `start_exam`, `pause_class`, `pause_student`, `add_time`, `remove_time`, `assist_students`, `announce`, `receive_alerts` |
| grader | `view_progress`, `view_work`, `grade_work`, `export_reports` |
| manager | `view_progress`, `view_work`, `grade_work`, `open_entry`, `close_entry`, `start_exam`, `pause_class`, `pause_student`, `add_time`, `remove_time`, `set_timing`, `accommodations`, `force_submit`, `save_later`, `release_saved`, `revoke_release`, `replace_code`, `unblock`, `retake`, `trash`, `restore`, `reopen`, `release_result`, `announce`, `delete_announcement`, `assist_students`, `recovery`, `release_results`, `show_answers`, `export_reports`, `export_recovery`, `edit_settings`, `submission_policy`, `configure_seb`, `receive_alerts`, `manage_sharing` |

## Privacy boundaries

Observers receive progress but no questions, answers, annotations, grades, private optional information or recovery codes. View work allows locked response/key review. Grade work is additionally required for private notes and writes. Export permissions do not imply SEB configuration or credential access. Recovery export includes recovery viewing by dependency.

Permission loss also applies to images, queued report processing, job progress and downloads. Self-leave revokes dependent grants. Previously downloaded data cannot be recalled.
