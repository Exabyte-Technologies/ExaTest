from datetime import timedelta
from unittest.mock import patch
from tempfile import TemporaryDirectory
from uuid import uuid4
from django.core import mail
from django.core.files.base import ContentFile
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from django.contrib.auth.hashers import check_password
from rest_framework.test import APIClient
from . import tests as fixtures, lifecycle, seb
from .domain import finish
from .models import (
    Attempt,
    SubmissionHistory,
    ExportJob,
    GradingSession,
    RosterShare,
    RecoveryTicket,
)
from .review_views import submission_snapshot, anchor
from .reporting import report_html, csv_bytes, run_next


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PUBLIC_ORIGIN="https://exam.example.com",
)
class ReviewWorkflowTests(TransactionTestCase):
    def setUp(self):
        fixtures.PlatformTests.setUp(self)
        directory = self.enterContext(TemporaryDirectory(prefix="exatest-export-test-"))
        self.enterContext(override_settings(MEDIA_ROOT=directory))

    post = fixtures.PlatformTests.post
    enter = fixtures.PlatformTests.enter
    attempt = fixtures.PlatformTests.attempt

    def command(self, a, action, params=None):
        a.refresh_from_db()
        return self.post(
            f"/deliveries/{self.delivery.pk}/commands",
            {
                "request_id": str(uuid4()),
                "attempt_ids": [str(a.pk)],
                "expected": {str(a.pk): a.control_revision},
                "action": action,
                "params": params or {},
            },
            self.teacher,
        )

    def submitted(self):
        a = Attempt.objects.get(pk=self.attempt()["id"])
        a.answers = {
            self.questions[0]["id"]: [0],
            self.questions[1]["id"]: "A clear explanation.",
        }
        a.save()
        finish(a)
        return a

    def test_account_profile_and_password_session_invalidation(self):
        second_login = APIClient()
        second_login.force_login(self.owner)
        result = self.teacher.patch(
            "/api/v1/account",
            {"action": "name", "name": "Updated Teacher"},
            format="json",
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(
            self.teacher.get("/api/v1/session").data["user"]["name"], "Updated Teacher"
        )
        bad = self.teacher.patch(
            "/api/v1/account",
            {
                "action": "password",
                "current_password": "wrong",
                "password": "DistinctNew!543",
                "confirmation": "DistinctNew!543",
            },
            format="json",
        )
        self.assertEqual(bad.status_code, 403)
        good = self.teacher.patch(
            "/api/v1/account",
            {
                "action": "password",
                "current_password": "GoodPassword!28",
                "password": "DistinctNew!543",
                "confirmation": "DistinctNew!543",
            },
            format="json",
        )
        self.assertEqual(good.status_code, 200, good.data)
        self.assertIsNotNone(self.teacher.get("/api/v1/session").data["user"])
        self.assertIsNone(second_login.get("/api/v1/session").data["user"])
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password("DistinctNew!543"))

    def test_email_change_verified_atomic_and_token_one_use(self):
        result = self.teacher.patch(
            "/api/v1/account",
            {
                "action": "email",
                "email": "new@example.com",
                "current_password": "GoodPassword!28",
            },
            format="json",
        )
        self.assertEqual(result.status_code, 200, result.data)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.email, "owner@example.com")
        token = mail.outbox[-1].body.split("token=")[1].split()[0]
        confirmed = self.post("/account/confirm-email", {"token": token})
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.username, "new@example.com")
        self.assertEqual(
            self.post("/account/confirm-email", {"token": token}).status_code, 400
        )
        self.assertEqual(
            self.post(
                "/auth/login",
                {"email": "new@example.com", "password": "GoodPassword!28"},
                APIClient(),
            ).status_code,
            200,
        )

    def test_email_duplicate_cancel_and_transport_failure(self):
        body = {
            "action": "email",
            "email": self.other.email,
            "current_password": "GoodPassword!28",
        }
        self.assertEqual(
            self.teacher.patch("/api/v1/account", body, format="json").status_code, 400
        )
        body["email"] = "pending@example.com"
        with patch("exams.account_views.send_mail", side_effect=RuntimeError("smtp")):
            self.assertEqual(
                self.teacher.patch("/api/v1/account", body, format="json").status_code,
                503,
            )
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.pending_email, "")
        self.teacher.patch("/api/v1/account", body, format="json")
        token = mail.outbox[-1].body.split("token=")[1].split()[0]
        self.teacher.patch(
            "/api/v1/account",
            {"action": "cancel_email", "current_password": "GoodPassword!28"},
            format="json",
        )
        self.assertEqual(
            self.post("/account/confirm-email", {"token": token}).status_code, 400
        )

    def test_batch_passwords_require_manage_and_shared_confirmation(self):
        path = f"/rosters/{self.roster.pk}/reset-batch"
        body = {"student_ids": [str(self.student.pk)]}
        self.assertEqual(self.post(path, body, self.teacher).status_code, 400)
        body["confirm_shared_reset"] = True
        RosterShare.objects.create(roster=self.roster, teacher=self.other, role="view")
        self.assertEqual(self.post(path, body, self.second).status_code, 403)
        RosterShare.objects.filter(roster=self.roster).update(role="manage")
        result = self.post(path, body, self.second)
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result["Cache-Control"], "no-store")
        self.student.refresh_from_db()
        self.assertTrue(
            check_password(
                result.data["credentials"][0]["password"], self.student.password
            )
        )
        self.assertFalse(check_password("StudentPass!", self.student.password))
        self.assertNotIn(
            "password", str(self.teacher.get(f"/api/v1/rosters/{self.roster.pk}").data["students"])
        )

    def test_reopen_archives_and_withholds_then_resumes_same_attempt(self):
        a = self.submitted()
        a.grades[self.questions[1]["id"]] = {"score": 2, "feedback": "Old comment"}
        a.private_notes = {self.questions[1]["id"]: "Private"}
        a.save()
        self.delivery.released = True
        self.delivery.save()
        result = self.command(a, "reopen", {"minutes": 12})
        self.assertEqual(result.status_code, 200, result.data)
        a.refresh_from_db()
        self.assertEqual(a.status, "saved")
        self.assertTrue(a.results_withheld)
        self.assertFalse(a.resume_released)
        self.assertEqual(a.submission_version, 2)
        self.assertEqual(a.saved_remaining, timedelta(minutes=12))
        self.assertEqual(a.grades, {})
        history = SubmissionHistory.objects.get(attempt=a, version=1)
        self.assertEqual(
            history.snapshot["grades"][self.questions[1]["id"]]["feedback"],
            "Old comment",
        )
        self.assertEqual(
            history.snapshot["private_notes"][self.questions[1]["id"]], "Private"
        )
        self.command(a, "release_saved")
        resumed = self.post(f"/attempts/{a.pk}/resume")
        self.assertEqual(resumed.status_code, 200, resumed.data)
        self.assertEqual(
            resumed.data["answers"][self.questions[1]["id"]], "A clear explanation."
        )
        a.refresh_from_db()
        finish(a)
        result = self.post(f"/attempts/{a.pk}/read").data
        self.assertFalse(result["released"])
        self.assertNotIn("grades", result)
        self.assertEqual(Attempt.objects.count(), 1)

    def test_reopen_requires_time_and_refuses_account_active_conflict(self):
        a = self.submitted()
        self.assertEqual(self.command(a, "reopen").status_code, 400)
        other = Attempt.objects.create(
            delivery=self.delivery,
            student=self.student,
            first_name="A",
            last_name="B",
            recovery_hash="",
            session_key="another",
            status="saved",
        )
        result = self.command(a, "reopen", {"minutes": 5})
        self.assertFalse(result.data["outcomes"][0]["applied"])
        self.assertEqual(SubmissionHistory.objects.count(), 0)
        other.delete()
        self.assertEqual(self.command(a, "reopen", {"untimed": True}).status_code, 200)
        a.refresh_from_db()
        self.assertEqual(a.timing_mode, "untimed")
        self.assertIsNone(a.saved_remaining)

    def test_reopened_attempt_obeys_closing_time_and_stays_held_until_complete_release(
        self,
    ):
        a = self.submitted()
        self.command(a, "reopen", {"minutes": 5})
        self.command(a, "release_saved")
        self.delivery.closes_at = timezone.now() - timedelta(seconds=1)
        self.delivery.save()
        self.assertEqual(self.post(f"/attempts/{a.pk}/resume").status_code, 403)
        self.delivery.closes_at = None
        self.delivery.released = True
        self.delivery.save()
        self.post(f"/attempts/{a.pk}/resume")
        a.refresh_from_db()
        finish(a)
        self.assertFalse(
            self.command(a, "release_result").data["outcomes"][0]["applied"]
        )
        a.refresh_from_db()
        a.grades[self.questions[1]["id"]] = {"score": 3, "feedback": "New feedback"}
        a.save()
        self.command(a, "release_result")
        self.assertTrue(self.post(f"/attempts/{a.pk}/read").data["released"])

    def test_preview_is_owner_only_and_does_not_rebind_student(self):
        a = self.submitted()
        old_key = a.session_key
        self.assertEqual(
            self.second.get(f"/api/v1/attempts/{a.pk}/review").status_code, 404
        )
        result = self.teacher.get(f"/api/v1/attempts/{a.pk}/review")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["questions"][0]["correct"], [0])
        a.refresh_from_db()
        self.assertEqual(a.session_key, old_key)
        self.assertEqual(self.post(f"/attempts/{a.pk}/read").status_code, 200)

    def test_anonymous_session_stable_labels_and_historical_identity_redaction(self):
        a = self.submitted()
        self.command(a, "reopen", {"minutes": 5})
        session = self.post(
            f"/deliveries/{self.delivery.pk}/grading-sessions",
            {"anonymous": True},
            self.teacher,
        ).data["id"]
        first = self.teacher.get(f"/api/v1/grading-sessions/{session}").data
        second = self.teacher.get(f"/api/v1/grading-sessions/{session}").data
        self.assertEqual(first, second)
        self.assertEqual(first["attempts"][0]["label"], "Candidate 001")
        result = self.teacher.get(
            f"/api/v1/attempts/{a.pk}/review?session={session}&version=1"
        ).data
        self.assertEqual(result["first_name"], "Candidate")
        self.assertEqual(result["username"], "")
        self.assertNotIn("student_id", result)
        self.assertEqual(
            self.second.get(f"/api/v1/grading-sessions/{session}").status_code, 404
        )

    def test_grading_queue_refresh_adds_arrivals_without_relabeling_candidates(self):
        self.submitted()
        session = self.post(
            f"/deliveries/{self.delivery.pk}/grading-sessions",
            {"anonymous": True},
            self.teacher,
        ).data["id"]
        old = self.teacher.get(f"/api/v1/grading-sessions/{session}").data["attempts"][
            0
        ]
        self.post(
            f"/deliveries/{self.delivery.pk}/enter",
            {"mode": "name", "first_name": "Late", "last_name": "Example"},
            APIClient(),
        )
        refreshed = self.teacher.patch(
            f"/api/v1/grading-sessions/{session}", {"refresh": True}, format="json"
        )
        self.assertEqual(refreshed.status_code, 200, refreshed.data)
        self.assertEqual(len(refreshed.data["attempts"]), 2)
        self.assertEqual(
            next(
                row["label"]
                for row in refreshed.data["attempts"]
                if row["id"] == old["id"]
            ),
            old["label"],
        )

    def grade_payload(self, a):
        data = submission_snapshot(a)
        qid = self.questions[1]["id"]
        return {
            "grading_revision": a.grading_revision,
            "submission_version": a.submission_version,
            "grades": {qid: {"score": 2, "feedback": "Helpful"}},
            "private_notes": {qid: "Private"},
            "teacher_review_flags": [qid],
            "teacher_markings": {
                qid: {
                    "anchor": anchor(data, self.questions[1]),
                    "strokes": [
                        {
                            "id": "ink",
                            "tool": "arrow",
                            "color": "red",
                            "width": 0.003,
                            "points": [[0.1, 0.2], [0.3, 0.4]],
                        }
                    ],
                    "highlights": [
                        {
                            "id": "h",
                            "start": 0,
                            "end": 1,
                            "color": "yellow",
                            "note": "Comment",
                        }
                    ],
                }
            },
        }

    def test_shared_grading_revision_marks_and_release_boundary(self):
        a = self.submitted()
        body = self.grade_payload(a)
        result = self.teacher.patch(
            f"/api/v1/attempts/{a.pk}/grading", body, format="json"
        )
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(
            self.teacher.patch(
                f"/api/v1/attempts/{a.pk}/grading", body, format="json"
            ).status_code,
            409,
        )
        self.assertNotIn("teacher_markings", self.post(f"/attempts/{a.pk}/read").data)
        self.delivery.released = True
        self.delivery.save()
        public = self.post(f"/attempts/{a.pk}/read").data
        self.assertIn("teacher_markings", public)
        self.assertNotIn("private_notes", public)
        self.assertEqual(
            public["teacher_markings"][self.questions[1]["id"]]["anchor"], ""
        )
        self.assertEqual(
            public["grades"][self.questions[1]["id"]]["feedback"], "Helpful"
        )

    def test_grading_rejects_active_stale_anchor_and_invalid_drawing(self):
        a = Attempt.objects.get(pk=self.attempt()["id"])
        body = self.grade_payload(a)
        self.assertEqual(
            self.teacher.patch(
                f"/api/v1/attempts/{a.pk}/grading", body, format="json"
            ).status_code,
            400,
        )
        finish(a)
        body = self.grade_payload(a)
        qid = self.questions[1]["id"]
        body["teacher_markings"][qid]["anchor"] = "old"
        self.assertEqual(
            self.teacher.patch(
                f"/api/v1/attempts/{a.pk}/grading", body, format="json"
            ).status_code,
            400,
        )
        body = self.grade_payload(a)
        body["teacher_markings"][qid]["strokes"][0]["points"][0] = [2, 0]
        self.assertEqual(
            self.teacher.patch(
                f"/api/v1/attempts/{a.pk}/grading", body, format="json"
            ).status_code,
            400,
        )

    def test_exit_allowed_before_entry_and_waiting_saved_submitted_but_not_running_paused_saving(
        self,
    ):
        path = f"/deliveries/{self.delivery.pk}/exit"
        self.assertEqual(self.post(path).status_code, 200)
        a = Attempt.objects.get(pk=self.attempt()["id"])
        for status, paused in [
            ("running", False),
            ("running", True),
            ("saving", False),
        ]:
            Attempt.objects.filter(pk=a.pk).update(
                status=status,
                individually_paused=paused,
                paused_time=timedelta(minutes=5),
                deadline=timezone.now() + timedelta(minutes=5),
                checkpoint_due_at=timezone.now() + timedelta(seconds=20),
            )
            self.assertEqual(self.post(path).status_code, 403)
        for status in ["waiting", "saved", "submitted", "not_started"]:
            Attempt.objects.filter(pk=a.pk).update(
                status=status, individually_paused=False, deadline=None
            )
            self.assertEqual(self.post(path).status_code, 200)

    def test_camera_capture_maps_legacy_setting_without_changing_stored_profile(self):
        values, _ = seb.make_settings(
            self.delivery, {"settings": {"allowVideoCapture": True}}
        )
        self.assertTrue(values["browserMediaCaptureCamera"])
        self.assertFalse(values["browserMediaCaptureMicrophone"])

    def test_public_metadata_declares_qr_origin_without_teacher_secrets(self):
        data = self.client.get(f"/api/v1/deliveries/{self.delivery.pk}").data
        self.assertEqual(data["public_origin"], "https://exam.example.com")
        self.assertNotIn("browser_keys", data)
        self.assertNotIn("config_url", data)

    def test_results_only_ticket_refuses_active_attempt_without_rebinding_or_consuming(
        self,
    ):
        a = Attempt.objects.get(pk=self.attempt()["id"])
        qr = self.post(f"/attempts/{a.pk}/recovery/qr", {}, self.teacher).data
        ticket = qr["url"].split("recovery_ticket=")[1]
        result = self.post(
            f"/deliveries/{self.delivery.pk}/redeem",
            {"ticket": ticket, "results_only": True},
            APIClient(),
        )
        self.assertEqual(result.status_code, 403)
        self.assertIsNone(RecoveryTicket.objects.get(attempt=a).consumed_at)
        a.refresh_from_db()
        self.assertEqual(a.session_key, self.client.session.session_key)

    def test_report_snapshot_excludes_private_notes_anonymous_and_owner_only(self):
        a = self.submitted()
        a.private_notes = {self.questions[1]["id"]: "Private never exported"}
        a.save()
        path = f"/deliveries/{self.delivery.pk}/exports"
        self.assertEqual(self.post(path, {}, self.second).status_code, 404)
        session = self.post(
            f"/deliveries/{self.delivery.pk}/grading-sessions",
            {"anonymous": True},
            self.teacher,
        ).data["id"]
        result = self.post(
            path, {"session": str(session), "format": "csv"}, self.teacher
        )
        self.assertEqual(result.status_code, 202, result.data)
        job = ExportJob.objects.get(pk=result.data["id"])
        self.assertNotIn("private_notes", job.snapshot[0])
        self.assertEqual(job.snapshot[0]["first_name"], "Candidate")
        self.assertNotIn("Alex", csv_bytes(job.snapshot, job.kind).decode())
        self.assertEqual(
            self.post(
                path, {"session": str(session), "kind": "recovery"}, self.teacher
            ).status_code,
            400,
        )
        recent = self.teacher.get("/api/v1" + path + "?session=" + str(session)).data
        self.assertEqual(len(recent), 1)
        self.assertNotIn("snapshot", recent[0])
        self.assertEqual(self.second.get("/api/v1" + path).status_code, 404)

    def test_recovery_export_optional_qr_audited_and_expiring(self):
        a = self.submitted()
        result = self.post(
            f"/deliveries/{self.delivery.pk}/exports",
            {"kind": "recovery", "include_qr": True},
            self.teacher,
        )
        self.assertEqual(result.status_code, 202, result.data)
        job = ExportJob.objects.get(pk=result.data["id"])
        self.assertIn("recovery_code", job.snapshot[0])
        self.assertIn("qr_image", job.snapshot[0])
        self.assertEqual(RecoveryTicket.objects.filter(attempt=a).count(), 1)
        self.assertLess(
            RecoveryTicket.objects.get(attempt=a).expires_at,
            timezone.now() + timedelta(minutes=11),
        )

    def test_export_worker_csv_authorization_cancel_retry_expiry(self):
        self.submitted()
        result = self.post(
            f"/deliveries/{self.delivery.pk}/exports", {"format": "csv"}, self.teacher
        )
        pk = result.data["id"]
        path = f"/exports/{pk}"
        self.assertEqual(self.second.get("/api/v1" + path).status_code, 404)
        self.assertEqual(
            self.post(path, {"action": "cancel"}, self.teacher).data["status"],
            "cancelled",
        )
        self.assertEqual(
            self.post(path, {"action": "retry"}, self.teacher).data["status"], "queued"
        )
        with patch(
            "exams.reporting.process_job", return_value=(b"CSV contents", "csv")
        ):
            self.assertTrue(run_next())
        response = self.teacher.get("/api/v1" + path + "/download")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        response.close()
        job = ExportJob.objects.get(pk=pk)
        name = job.file.name
        ExportJob.objects.filter(pk=pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        self.assertEqual(
            self.teacher.get("/api/v1" + path + "/download").status_code, 403
        )
        run_next()
        job.refresh_from_db()
        self.assertEqual(job.snapshot, [])
        self.assertFalse(job.file.storage.exists(name))

    def test_report_html_escapes_text_keeps_drawings_and_has_no_private_notes(self):
        a = self.submitted()
        a.answers[self.questions[1]["id"]] = "<script>alert(1)</script>"
        a.save()
        data = submission_snapshot(a)
        content = report_html(data, "reports")
        self.assertNotIn("<script>", content)
        self.assertIn("&lt;script&gt;", content)
        self.assertIn("Correct answer", content)
        self.assertIn("Provisional", content)
        data["first_name"] = "=cmd"
        self.assertIn("'=cmd", csv_bytes([data], "reports").decode())

    def test_export_worker_recovers_an_interrupted_stale_job(self):
        a = self.submitted()
        job = ExportJob.objects.create(
            owner=self.owner,
            delivery=self.delivery,
            status="rendering",
            format="csv",
            snapshot=[submission_snapshot(a)],
            total=1,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        ExportJob.objects.filter(pk=job.pk).update(
            updated_at=timezone.now() - timedelta(minutes=6)
        )
        with patch("exams.reporting.process_job", return_value=(b"recovered", "csv")):
            self.assertTrue(run_next())
        job.refresh_from_db()
        self.assertEqual(job.status, "ready")
        self.assertEqual(job.processed, 1)
        self.assertEqual(Attempt.objects.get(pk=a.pk).status, "submitted")
