# API route index

This generated index lists every registered API route and its allowed methods. Path placeholders such as `<uuid:pk>` are replaced by the corresponding resource identifier. The [complete API reference](../API.md) explains authentication, request/response fields, revisions, action parameters, permissions and error behavior.

All routes begin with `/api/v1`. Unsafe methods require CSRF; teacher/student and SEB checks still apply. An allowed HTTP method is not a grant of access.

| Route | Methods |
| --- | --- |
| `/api/v1/coding/languages` | GET |
| `/api/v1/tests/<int:pk>/code-runs` | POST |
| `/api/v1/attempts/<uuid:pk>/code-runs` | POST |
| `/api/v1/code-runs/<uuid:pk>` | GET |
| `/api/v1/tests/<int:pk>/references` | POST |
| `/api/v1/assets/<uuid:pk>` | GET |
| `/api/v1/assets/<uuid:pk>/info` | GET |
| `/api/v1/assets/<uuid:pk>/pages/<int:page>` | GET |
| `/api/v1/attempts/<uuid:pk>/uploads` | POST |
| `/api/v1/uploads/<uuid:pk>` | DELETE, GET, POST |
| `/api/v1/response-assets/<uuid:pk>/content` | GET |
| `/api/v1/response-assets/<uuid:pk>/content/info` | GET |
| `/api/v1/response-assets/<uuid:pk>/content/pages/<int:page>` | GET |
| `/api/v1/inbox` | GET, POST |
| `/api/v1/inbox/<int:pk>` | PATCH |
| `/api/v1/invitations/<uuid:pk>/decision` | POST |
| `/api/v1/deliveries/<uuid:pk>/shares` | DELETE, GET, PATCH, POST |
| `/api/v1/health` | GET |
| `/api/v1/session` | GET |
| `/api/v1/auth/<str:action>` | POST |
| `/api/v1/account` | GET, PATCH |
| `/api/v1/account/confirm-email` | POST |
| `/api/v1/rosters/<int:pk>/reset-batch` | POST |
| `/api/v1/deliveries/<uuid:code>/exit` | POST |
| `/api/v1/deliveries/<uuid:code>/grading-sessions` | POST |
| `/api/v1/grading-sessions/<uuid:pk>` | GET, PATCH |
| `/api/v1/attempts/<uuid:pk>/review` | GET |
| `/api/v1/attempts/<uuid:pk>/grading` | PATCH |
| `/api/v1/deliveries/<uuid:code>/exports` | GET, POST |
| `/api/v1/exports/<uuid:pk>` | GET, POST |
| `/api/v1/exports/<uuid:pk>/download` | GET |
| `/api/v1/tests` | GET, POST |
| `/api/v1/tests/<int:pk>` | GET, PATCH, POST |
| `/api/v1/<str:kind>/<int:pk>/shares` | DELETE, GET, PATCH, POST |
| `/api/v1/tests/<int:pk>/media` | POST |
| `/api/v1/rosters` | GET, POST |
| `/api/v1/rosters/<int:pk>` | GET, POST |
| `/api/v1/rosters/<int:pk>/students/<uuid:student_id>/reset` | POST |
| `/api/v1/seb/settings-schema` | GET |
| `/api/v1/deliveries` | GET, POST |
| `/api/v1/deliveries/<uuid:code>` | GET, PATCH |
| `/api/v1/deliveries/<uuid:code>/config` | GET |
| `/api/v1/deliveries/<uuid:code>/launch` | POST |
| `/api/v1/deliveries/<uuid:code>/verify` | POST |
| `/api/v1/deliveries/<uuid:code>/enter` | POST |
| `/api/v1/deliveries/<uuid:code>/recover` | POST |
| `/api/v1/deliveries/<uuid:code>/redeem` | POST |
| `/api/v1/deliveries/<uuid:code>/results` | POST |
| `/api/v1/deliveries/<uuid:code>/monitor` | GET, POST |
| `/api/v1/deliveries/<uuid:code>/proctor` | GET, POST |
| `/api/v1/deliveries/<uuid:code>/commands` | POST |
| `/api/v1/deliveries/<uuid:code>/resume-code` | POST |
| `/api/v1/attempts/<uuid:pk>/information` | GET |
| `/api/v1/deliveries/<uuid:code>/export` | GET |
| `/api/v1/attempts/<uuid:pk>/manage` | PATCH |
| `/api/v1/attempts/<uuid:pk>/recovery/<str:action>` | POST |
| `/api/v1/attempts/<uuid:pk>/<str:action>` | POST |
| `/api/v1/media/<uuid:pk>` | GET |

## Dynamic actions

The authentication route accepts register, login, logout, verify, resend, reset and reset-confirm. Student attempt operations include read, live, save, assistance, checkpoint, resume and submit. Recovery operations include code, QR and email. Each validates its own permitted state and identity; the route index does not imply arbitrary action names are supported.

See the [student action reference](student-actions.md), [SEB settings](seb-settings.md), [permission catalog](permissions.md), and complete API guide for payloads and limitations.
