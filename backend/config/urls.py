from django.contrib import admin
from django.urls import path
from exams import views as v
from exams import attempt_views as av

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health", v.health),
    path("api/v1/session", v.session),
    path("api/v1/auth/<str:action>", v.auth),
    path("api/v1/tests", v.tests),
    path("api/v1/tests/<int:pk>", v.test_detail),
    path("api/v1/<str:kind>/<int:pk>/shares", v.share),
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
