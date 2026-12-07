import uuid
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient
from .models import (
    Teacher,
    Test,
    Roster,
    Student,
    TestVersion,
    Delivery,
    AccessGrant,
    ShareInvitation,
    Attempt,
    Notification,
    ExportJob,
)
from . import access, notifications


class SharingInboxTests(TestCase):
    def setUp(self):
        self.owner = Teacher.objects.create_user(
            username="owner@qa.test",
            email="owner@qa.test",
            password="ExamplePassword!28",
            first_name="Owner",
            verified=True,
        )
        self.peer = Teacher.objects.create_user(
            username="peer@qa.test",
            email="peer@qa.test",
            password="ExamplePassword!28",
            first_name="Peer",
            verified=True,
        )
        self.third = Teacher.objects.create_user(
            username="third@qa.test",
            email="third@qa.test",
            password="ExamplePassword!28",
            first_name="Third",
            verified=True,
        )
        self.owner_client, self.peer_client, self.third_client = (
            APIClient() for _ in range(3)
        )
        for client, user in [
            (self.owner_client, self.owner),
            (self.peer_client, self.peer),
            (self.third_client, self.third),
        ]:
            client.force_login(user)
        self.questions = [
            {"id": "q", "type": "essay", "prompt": "Explain", "points": 2}
        ]
        self.test = Test.objects.create(
            owner=self.owner, title="Test", questions=self.questions
        )
        self.roster = Roster.objects.create(owner=self.owner, title="Roster")
        self.student = Student.objects.create(
            first_name="Example",
            last_name="Student",
            username="example",
            password=make_password("ExampleStudent!28"),
        )
        self.roster.students.add(self.student)
        self.version = TestVersion.objects.create(
            test=self.test,
            number=1,
            payload={"questions": self.questions, "description": ""},
        )
        self.delivery = Delivery.objects.create(
            owner=self.owner,
            version=self.version,
            title="Exam",
            roster=self.roster,
            seb_required=False,
        )
        self.base = f"/api/v1/deliveries/{self.delivery.pk}"
        guest = APIClient()
        result = guest.post(
            self.base + "/enter",
            {"mode": "name", "first_name": "Example", "last_name": "Student"},
            format="json",
        )
        self.assertEqual(result.status_code, 201)
        self.attempt = Attempt.objects.get(pk=result.data["id"])
        self.guest = guest

    def post(self, client, path, data):
        return client.post(path, data, format="json")

    def invite(self, values, client=None, email=None, kind="deliveries", resource=None):
        resource = resource or self.delivery.pk
        response = self.post(
            client or self.owner_client,
            f"/api/v1/{kind}/{resource}/shares",
            {"email": email or self.peer.email, "permissions": values},
        )
        self.assertEqual(response.status_code, 202, response.data)
        return response.data["invitation"]

    def accept(self, invitation, client=None):
        return self.post(
            client or self.peer_client,
            f'/api/v1/invitations/{invitation["id"]}/decision',
            {"revision": invitation["revision"], "action": "accept"},
        )

    def grant(self, values, user=None, grantor=None, parent=None):
        row, _ = AccessGrant.objects.update_or_create(
            kind="deliveries",
            resource=str(self.delivery.pk),
            recipient=user or self.peer,
            defaults={
                "grantor": grantor or self.owner,
                "parent": parent,
                "permissions": access.normalize("deliveries", values),
                "active": True,
            },
        )
        return row

    def test_pending_accept_decline_and_inbox_identity(self):
        invitation = self.invite(["view_progress"])
        self.assertEqual(self.peer_client.get(self.base + "/monitor").status_code, 404)
        inbox = self.peer_client.get("/api/v1/inbox").data
        self.assertEqual(inbox["unread"], 1)
        self.assertEqual(inbox["items"][0]["invitation"]["shared_by"]["name"], "Owner")
        self.assertEqual(self.accept(invitation).status_code, 200)
        self.assertEqual(self.peer_client.get(self.base + "/monitor").status_code, 200)
        self.assertEqual(self.third_client.get(self.base + "/monitor").status_code, 404)
        self.assertEqual(
            self.third_client.post(
                f'/api/v1/invitations/{invitation["id"]}/decision',
                {"revision": invitation["revision"], "action": "accept"},
                format="json",
            ).status_code,
            404,
        )
        invitation = self.invite(["view_progress", "view_work"])
        result = self.post(
            self.peer_client,
            f'/api/v1/invitations/{invitation["id"]}/decision',
            {"revision": invitation["revision"], "action": "decline"},
        )
        self.assertEqual(result.status_code, 200)
        self.assertNotIn("view_work", access.permissions(self.peer, self.delivery))

    def test_increases_wait_reductions_apply_and_stale_accept_fails(self):
        initial = self.invite(["view_progress", "view_work"])
        self.accept(initial)
        upgrade = self.invite(["view_progress", "view_work", "grade_work"])
        self.assertNotIn("grade_work", access.permissions(self.peer, self.delivery))
        reduced = self.invite(["view_progress", "view_work", "grade_work", "announce"])
        self.assertEqual(self.accept(upgrade).status_code, 409)
        self.assertEqual(self.accept(reduced).status_code, 200)
        response = self.post(
            self.owner_client,
            self.base + "/shares",
            {"email": self.peer.email, "permissions": ["view_progress"]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            access.permissions(self.peer, self.delivery), {"view_progress"}
        )

    def test_duplicate_invitation_is_idempotent_and_cancelled_invites_cannot_accept(
        self,
    ):
        first = self.invite(["view_progress"])
        self.assertEqual(self.invite(["view_progress"])["id"], first["id"])
        self.assertEqual(ShareInvitation.objects.count(), 1)
        self.owner_client.delete(
            self.base + "/shares", {"email": self.peer.email}, format="json"
        )
        self.assertEqual(self.accept(first).status_code, 409)

    def test_delegated_access_cannot_escalate_and_parent_leave_cascades(self):
        root = self.grant(["view_progress", "pause_class", "manage_sharing"])
        invitation = self.invite(
            ["view_progress", "pause_class"], self.peer_client, self.third.email
        )
        pending_rows = self.peer_client.get(self.base + "/shares").data["shares"]
        pending_row = next(
            row for row in pending_rows if row["teacher__email"] == self.third.email
        )
        self.assertEqual(pending_row["invitation"]["id"], invitation["id"])
        self.assertTrue(pending_row["can_manage"])
        self.assertEqual(self.accept(invitation, self.third_client).status_code, 200)
        result = self.post(
            self.peer_client,
            self.base + "/shares",
            {"email": self.third.email, "permissions": ["grade_work"]},
        )
        self.assertEqual(result.status_code, 403)
        result = self.peer_client.delete(
            self.base + "/shares", {"leave": True}, format="json"
        )
        self.assertEqual(result.status_code, 200)
        self.assertFalse(access.permissions(self.third, self.delivery))
        self.assertEqual(self.third_client.get(self.base + "/monitor").status_code, 404)
        self.assertEqual(
            self.owner_client.delete(
                self.base + "/shares", {"leave": True}, format="json"
            ).status_code,
            400,
        )

    def test_cancel_upgrade_keeps_accepted_access(self):
        self.accept(self.invite(["view_progress"]))
        upgrade = self.invite(["view_progress", "pause_class"])
        response = self.owner_client.patch(
            self.base + "/shares",
            {"email": self.peer.email, "action": "cancel_invitation"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.accept(upgrade).status_code, 409)
        self.assertEqual(
            access.permissions(self.peer, self.delivery), {"view_progress"}
        )

    def test_parent_reduction_persists_and_cancels_dependent_offers(self):
        root = self.grant(["view_progress", "pause_class", "manage_sharing"])
        child = self.grant(
            ["view_progress", "pause_class"], self.third, self.peer, root
        )
        pending = self.invite(
            ["view_progress", "pause_class", "manage_sharing"],
            self.peer_client,
            self.third.email,
        )
        response = self.post(
            self.owner_client,
            self.base + "/shares",
            {
                "email": self.peer.email,
                "permissions": ["view_progress", "manage_sharing"],
            },
        )
        self.assertEqual(response.status_code, 200)
        child.refresh_from_db()
        self.assertEqual(child.permissions, ["view_progress"])
        self.assertEqual(self.accept(pending, self.third_client).status_code, 409)
        parent_upgrade = self.invite(["view_progress", "pause_class", "manage_sharing"])
        self.assertEqual(self.accept(parent_upgrade).status_code, 200)
        self.assertEqual(
            access.permissions(self.third, self.delivery), {"view_progress"}
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.third, title="Delegated permissions reduced"
            ).exists()
        )

    def test_observer_redaction_and_action_matrix(self):
        self.grant(["view_progress"])
        self.attempt.answers = {"q": "PRIVATE ANSWER"}
        self.attempt.private_notes = {"q": "PRIVATE NOTE"}
        self.attempt.save()
        response = self.peer_client.get(self.base + "/monitor")
        row = response.data["attempts"][0]
        self.assertEqual(row["answers"], {})
        self.assertEqual(row["questions"], [])
        self.assertNotIn("private_notes", row)
        self.assertNotIn("browser_keys", response.data["delivery"])
        for action in access.COMMANDS:
            with self.subTest(action=action):
                result = self.post(
                    self.peer_client,
                    self.base + "/commands",
                    {
                        "action": action,
                        "attempt_ids": [str(self.attempt.pk)],
                        "expected": {
                            str(self.attempt.pk): self.attempt.control_revision
                        },
                        "request_id": str(uuid.uuid4()),
                    },
                )
                self.assertEqual(result.status_code, 403, result.data)
        for action in access.PROCTOR:
            with self.subTest(proctor=action):
                result = self.post(
                    self.peer_client,
                    self.base + "/proctor",
                    {"action": action, "request_id": str(uuid.uuid4())},
                )
                self.assertEqual(result.status_code, 403, result.data)
        for path in [
            f"/api/v1/attempts/{self.attempt.pk}/review",
            self.base + "/export",
        ]:
            self.assertEqual(self.peer_client.get(path).status_code, 403)
        self.assertEqual(
            self.post(
                self.peer_client, self.base + "/exports", {"kind": "recovery"}
            ).status_code,
            403,
        )
        for field, value in [
            ("closed", True),
            ("closed", False),
            ("released", True),
            ("show_answers", True),
            ("allow_early_submission", False),
            ("closes_at", None),
            ("timing_mode", "untimed"),
            ("seb_options", {}),
        ]:
            self.assertEqual(
                self.peer_client.patch(
                    self.base, {field: value}, format="json"
                ).status_code,
                403,
            )
        self.assertEqual(
            self.post(
                self.peer_client,
                f"/api/v1/attempts/{self.attempt.pk}/recovery/code",
                {},
            ).status_code,
            403,
        )

    def test_only_grading_permission_can_write_and_private_notes_are_hidden_from_reviewers(
        self,
    ):
        self.attempt.status = "submitted"
        self.attempt.answers = {"q": "Example"}
        self.attempt.grades = {"q": {"score": None, "feedback": ""}}
        self.attempt.private_notes = {"q": "PRIVATE"}
        self.attempt.save()
        self.grant(["view_work"])
        path = f"/api/v1/attempts/{self.attempt.pk}"
        response = self.peer_client.get(path + "/review")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("private_notes", response.data)
        body = {
            "submission_version": 1,
            "grading_revision": 0,
            "grades": {"q": {"score": 2, "feedback": "Good"}},
        }
        self.assertEqual(
            self.peer_client.patch(path + "/grading", body, format="json").status_code,
            403,
        )
        self.grant(["grade_work"])
        self.assertEqual(
            self.peer_client.patch(path + "/grading", body, format="json").status_code,
            200,
        )
        self.assertEqual(self.attempt.delivery.owner_id, self.owner.pk)

    def test_tests_and_rosters_require_acceptance_and_separate_action_flags(self):
        for kind, obj, permission in [
            ("tests", self.test, "edit"),
            ("rosters", self.roster, "add_students"),
        ]:
            with self.subTest(kind=kind):
                invitation = self.invite(["view"], kind=kind, resource=obj.pk)
                self.assertEqual(
                    self.peer_client.get(f"/api/v1/{kind}/{obj.pk}").status_code, 403
                )
                self.accept(invitation)
                self.assertEqual(
                    self.peer_client.get(f"/api/v1/{kind}/{obj.pk}").status_code, 200
                )
                if kind == "tests":
                    self.assertEqual(
                        self.peer_client.patch(
                            f"/api/v1/tests/{obj.pk}",
                            {"title": "Blocked"},
                            format="json",
                        ).status_code,
                        403,
                    )
                    self.assertEqual(
                        self.post(
                            self.peer_client, f"/api/v1/tests/{obj.pk}", {}
                        ).status_code,
                        403,
                    )
                else:
                    self.assertEqual(
                        self.post(
                            self.peer_client,
                            f"/api/v1/rosters/{obj.pk}",
                            {"students": [{"first_name": "A", "last_name": "B"}]},
                        ).status_code,
                        403,
                    )
                    self.assertEqual(
                        self.post(
                            self.peer_client,
                            f"/api/v1/rosters/{obj.pk}/reset-batch",
                            {
                                "student_ids": [str(self.student.pk)],
                                "confirm_shared_reset": True,
                            },
                        ).status_code,
                        403,
                    )

    def test_read_archive_pagination_and_permission_filtered_notifications(self):
        self.grant(["receive_alerts"])
        notifications.exam_event(self.attempt, "test", "Alert", "Example alert")
        notifications.exam_event(self.attempt, "test", "Alert", "Example alert")
        self.assertEqual(Notification.objects.filter(recipient=self.peer).count(), 1)
        result = self.peer_client.get("/api/v1/inbox").data
        pk = result["items"][0]["id"]
        self.assertEqual(
            self.peer_client.patch(
                f"/api/v1/inbox/{pk}", {"action": "read"}, format="json"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.peer_client.get("/api/v1/inbox?summary=1").data["unread"], 0
        )
        self.peer_client.patch(
            f"/api/v1/inbox/{pk}", {"action": "archive"}, format="json"
        )
        self.assertEqual(self.peer_client.get("/api/v1/inbox").data["items"], [])
        self.peer_client.patch(
            f"/api/v1/inbox/{pk}", {"action": "unarchive"}, format="json"
        )
        self.grant(["view_progress"])
        self.assertEqual(self.peer_client.get("/api/v1/inbox").data["items"], [])
        self.assertEqual(
            self.third_client.patch(
                f"/api/v1/inbox/{pk}", {"action": "read"}, format="json"
            ).status_code,
            404,
        )

    def test_battery_thresholds_deduplicate_and_are_advisory(self):
        self.grant(["receive_alerts"])
        path = f"/api/v1/attempts/{self.attempt.pk}/live"
        for level in (20, 19, 18):
            self.assertEqual(
                self.post(
                    self.guest, path, {"battery": {"level": level, "charging": False}}
                ).status_code,
                200,
            )
        row = Notification.objects.get(recipient=self.peer)
        self.assertEqual(row.title, "Low student battery")
        row.read_at = timezone.now()
        row.save()
        self.post(self.guest, path, {"battery": {"level": 10, "charging": False}})
        row.refresh_from_db()
        self.assertEqual(row.title, "Critical student battery")
        self.assertIsNone(row.read_at)
        self.post(self.guest, path, {"battery": {"level": -99, "charging": "bad"}})
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.battery_level, 10)
        self.assertEqual(self.attempt.revision, 0)
        self.post(self.guest, path, {"battery": {"level": 10, "charging": True}})
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.battery_warning, 0)
        self.assertEqual(
            APIClient()
            .post(path, {"battery": {"level": 3, "charging": False}}, format="json")
            .status_code,
            403,
        )

    def test_connection_checkpoint_and_progress_notifications_are_grouped(self):
        self.grant(["receive_alerts", "grade_work"])
        self.attempt.last_contact = timezone.now() - timedelta(minutes=3)
        self.attempt.save()
        notifications.scan()
        notifications.scan()
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.peer, title="Student connection needs attention"
            ).count(),
            1,
        )
        self.attempt.status = "saved"
        self.attempt.saved_at = timezone.now()
        self.attempt.save()
        notifications.scan()
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.peer, title="Unconfirmed saved work"
            ).exists()
        )
        self.attempt.status = "submitted"
        self.attempt.save()
        # A deleted attempt must not suppress the current class milestone.
        Attempt.objects.create(
            delivery=self.delivery,
            first_name="Trashed",
            last_name="Fixture",
            status="running",
            deleted_at=timezone.now(),
            recovery_hash="",
            session_key="",
        )
        notifications.scan()
        rows = Notification.objects.filter(recipient=self.peer)
        self.assertEqual(rows.filter(title="All current attempts submitted").count(), 1)
        progress = rows.get(title="Grading progress")
        self.assertIn(
            "1 of 1 attempts submitted; 1 submissions need grading", progress.body
        )
        progress.read_at = timezone.now()
        progress.save()
        notifications.scan()
        progress.refresh_from_db()
        self.assertIsNotNone(progress.read_at)
        self.attempt.grades = {"q": {"score": 2}}
        self.attempt.save()
        notifications.scan()
        progress.refresh_from_db()
        self.assertIsNone(progress.read_at)
        self.assertIn("0 submissions need grading", progress.body)

    def test_help_retry_does_not_reopen_read_notification(self):
        self.grant(["assist_students"])
        path = f"/api/v1/attempts/{self.attempt.pk}/assistance"
        body = {
            "action": "message",
            "text": "Please help",
            "request_id": str(uuid.uuid4()),
        }
        self.assertEqual(self.post(self.guest, path, body).status_code, 200)
        row = Notification.objects.get(
            recipient=self.peer, title="A student needs assistance"
        )
        row.read_at = timezone.now()
        row.save()
        self.assertEqual(self.post(self.guest, path, body).status_code, 200)
        row.refresh_from_db()
        self.assertIsNotNone(row.read_at)
        body["request_id"] = str(uuid.uuid4())
        self.assertEqual(self.post(self.guest, path, body).status_code, 200)
        row.refresh_from_db()
        self.assertIsNone(row.read_at)

    def test_revoked_export_permission_denies_existing_download_and_worker(self):
        from .reporting import process_job, Cancelled

        self.grant(["export_reports"])
        job = ExportJob.objects.create(
            owner=self.peer,
            delivery=self.delivery,
            expires_at=timezone.now() + timedelta(hours=1),
            snapshot=[],
            format="csv",
            total=0,
        )
        self.grant(["view_progress"])
        for endpoint in (
            f"/api/v1/exports/{job.pk}",
            f"/api/v1/exports/{job.pk}/download",
        ):
            self.assertEqual(self.peer_client.get(endpoint).status_code, 403)
        with self.assertRaises(Cancelled):
            process_job(job)

    def test_shared_proctor_controls_and_grading_do_not_require_owner_identity(self):
        invitation = self.invite(
            ["view_progress", "close_entry", "pause_student", "add_time"]
        )
        self.accept(invitation)
        self.attempt.answers = {"q": "Retained answer"}
        self.attempt.save()
        self.assertEqual(
            self.post(
                self.peer_client,
                self.base + "/proctor",
                {"action": "close_entry", "request_id": str(uuid.uuid4())},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post(
                self.peer_client,
                self.base + "/proctor",
                {"action": "open_entry", "request_id": str(uuid.uuid4())},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.post(
                self.peer_client,
                self.base + "/proctor",
                {
                    "action": "pause_student",
                    "attempt_id": str(self.attempt.pk),
                    "request_id": str(uuid.uuid4()),
                },
            ).status_code,
            200,
        )
        self.attempt.refresh_from_db()
        self.assertTrue(self.attempt.individually_paused)
        self.assertEqual(self.attempt.answers, {"q": "Retained answer"})
        self.assertEqual(
            self.post(
                self.peer_client,
                self.base + "/commands",
                {
                    "action": "add_time",
                    "attempt_ids": [str(self.attempt.pk)],
                    "params": {"minutes": 5},
                    "expected": {str(self.attempt.pk): self.attempt.control_revision},
                    "request_id": str(uuid.uuid4()),
                },
            ).status_code,
            200,
        )

    def test_legacy_shares_are_preserved_by_the_data_migration(self):
        import importlib
        from django.apps import apps
        from .models import TestShare, RosterShare

        TestShare.objects.create(test=self.test, teacher=self.peer, role="edit")
        RosterShare.objects.create(roster=self.roster, teacher=self.peer, role="manage")
        migration = importlib.import_module(
            "exams.migrations.0009_attempt_battery_charging_attempt_battery_level_and_more"
        )
        migration.preserve_shares(apps, None)
        self.assertTrue(access.grant_for(self.peer, self.test).active)
        self.assertIn("archive", access.permissions(self.peer, self.test))
        self.assertIn("reset_passwords", access.permissions(self.peer, self.roster))
        self.assertNotIn("publish", access.permissions(self.peer, self.test))

    def test_inbox_pagination_is_private_and_mark_all_read_does_not_accept(self):
        invitation = self.invite(["view_progress"])
        for i in range(53):
            notifications.put(self.peer, f"qa:{i}", "access", f"Notice {i}", "Example")
        page = self.peer_client.get("/api/v1/inbox").data
        self.assertEqual(len(page["items"]), 50)
        second = self.peer_client.get("/api/v1/inbox", {"cursor": page["next"]}).data
        self.assertEqual(len(second["items"]), 4)
        self.assertFalse(
            set(row["id"] for row in page["items"])
            & set(row["id"] for row in second["items"])
        )
        self.post(self.peer_client, "/api/v1/inbox", {"action": "read_all"})
        self.assertEqual(
            self.peer_client.get("/api/v1/inbox?summary=1").data["unread"], 0
        )
        self.assertFalse(access.permissions(self.peer, self.delivery))
        self.assertEqual(self.accept(invitation).status_code, 200)

    def test_delivery_media_requires_current_work_access_but_students_keep_snapshot_access(
        self,
    ):
        import tempfile
        from django.core.files.base import ContentFile
        from .models import Media

        with tempfile.TemporaryDirectory() as directory, self.settings(
            MEDIA_ROOT=directory
        ):
            media = Media.objects.create(test=self.test)
            media.file.save("test.jpg", ContentFile(b"test image"))
            url = f"/api/v1/media/{media.pk}"
            self.version.payload["questions"][0]["image"] = url
            self.version.save()
            self.grant(["view_progress"])
            self.assertEqual(self.peer_client.get(url).status_code, 403)
            self.grant(["view_work"])
            self.assertEqual(self.peer_client.get(url).status_code, 200)
            self.grant(["view_progress"])
            self.assertEqual(self.peer_client.get(url).status_code, 403)
            self.assertEqual(self.guest.get(url).status_code, 200)
