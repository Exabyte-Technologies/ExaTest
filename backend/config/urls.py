from django.contrib import admin
from django.urls import path
from exams import views as v
from exams import attempt_views as av
from exams import account_views as account
from exams import review_views as review
from exams import export_views as exports
from exams import sharing_views as sharing
from exams import inbox_views as inbox

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/inbox", inbox.inbox),
    path("api/v1/inbox/<int:pk>", inbox.detail),
    path("api/v1/invitations/<uuid:pk>/decision", sharing.decide),
    path("api/v1/deliveries/<uuid:pk>/shares", sharing.shares, {"kind": "deliveries"}),
    path("api/v1/health", v.health),
    path("api/v1/session", v.session),
    path("api/v1/auth/<str:action>", v.auth),
    path("api/v1/account", account.account),
    path("api/v1/account/confirm-email", account.confirm_email),
    path("api/v1/rosters/<int:pk>/reset-batch", account.reset_batch),
    path("api/v1/deliveries/<uuid:code>/exit", review.exit_exam),
    path("api/v1/deliveries/<uuid:code>/grading-sessions", review.create_session),
    path("api/v1/grading-sessions/<uuid:pk>", review.grading_session),
    path("api/v1/attempts/<uuid:pk>/review", review.review),
    path("api/v1/attempts/<uuid:pk>/grading", review.grade),
    path("api/v1/deliveries/<uuid:code>/exports", exports.create),
    path("api/v1/exports/<uuid:pk>", exports.detail),
    path("api/v1/exports/<uuid:pk>/download", exports.download),
    path("api/v1/tests", v.tests),
    path("api/v1/tests/<int:pk>", v.test_detail),
    path("api/v1/<str:kind>/<int:pk>/shares", sharing.shares),
    path("api/v1/tests/<int:pk>/media", v.upload),
    path("api/v1/rosters", v.rosters),
    path("api/v1/rosters/<int:pk>", v.roster_detail),
    path("api/v1/rosters/<int:pk>/students/<uuid:student_id>/reset", v.student_reset),
    path("api/v1/seb/settings-schema", v.seb_settings_schema),
    path("api/v1/deliveries", v.deliveries),
    path("api/v1/deliveries/<uuid:code>", v.delivery_detail),
    path("api/v1/deliveries/<uuid:code>/config", v.config),
    path("api/v1/deliveries/<uuid:code>/launch", v.launch),
    path("api/v1/deliveries/<uuid:code>/verify", v.verify_seb),
    path("api/v1/deliveries/<uuid:code>/enter", v.enter),
    path("api/v1/deliveries/<uuid:code>/recover", v.recover),
    path("api/v1/deliveries/<uuid:code>/redeem", v.redeem_ticket),
    path("api/v1/deliveries/<uuid:code>/results", v.student_results),
    path("api/v1/deliveries/<uuid:code>/monitor", v.monitor),
    path("api/v1/deliveries/<uuid:code>/proctor", v.proctor_controls),
    path("api/v1/deliveries/<uuid:code>/commands", av.commands),
    path("api/v1/deliveries/<uuid:code>/resume-code", av.resume_code),
    path("api/v1/attempts/<uuid:pk>/information", av.information),
    path("api/v1/deliveries/<uuid:code>/export", v.export),
    path("api/v1/attempts/<uuid:pk>/manage", v.manage_attempt),
    path("api/v1/attempts/<uuid:pk>/recovery/<str:action>", v.recovery_action),
    path("api/v1/attempts/<uuid:pk>/<str:action>", v.attempt_action),
    path("api/v1/media/<uuid:pk>", v.media),
]
