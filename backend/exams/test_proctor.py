from . import recovery
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient

from . import tests as fixtures
from .models import Allowance, Attempt, ProctorEvent


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    PUBLIC_ORIGIN="https://exam.example.com",
)
class ProctorTests(TestCase):
    setUp = fixtures.PlatformTests.setUp
    post = fixtures.PlatformTests.post
    enter = fixtures.PlatformTests.enter
    attempt = fixtures.PlatformTests.attempt
    enable_seb = fixtures.PlatformTests.enable_seb
    proof = fixtures.PlatformTests.proof

    def command(self, action, client=None, **body):
        return self.post(f"/deliveries/{self.delivery.pk}/proctor", {
            "action": action, "request_id": str(uuid4()), **body
        }, client or self.teacher)

    def live(self, attempt, client=None, **body):
        return self.post(f"/attempts/{attempt['id']}/live", body, client)

    def mode(self, cutoff=None):
        self.delivery.start_mode = "unified"
        self.delivery.closes_at = cutoff
        self.delivery.save()

    def test_delivery_mode_validation_and_default(self):
        for mode, expected in ((None, "independent"), ("unified", "unified"), ("wrong", None)):
            body = {"test_id": self.test.pk, "entry_mode": "name"}
            if mode:
                body["start_mode"] = mode
            response = self.post("/deliveries", body, self.teacher)
            if expected:
                self.assertEqual(response.status_code, 201, response.data)
                self.assertEqual(response.data["start_mode"], expected)
            else:
                self.assertEqual(response.status_code, 400)

    def test_close_admission_preserves_existing_login_and_recovery(self):
        a = self.attempt()
        self.assertEqual(self.command("close_entry").status_code, 200)
        self.assertEqual(self.enter().data["id"], a["id"])
        self.assertEqual(self.post(f"/attempts/{a['id']}/save", {"revision": 0}).status_code, 200)
        self.client = APIClient()
        self.assertEqual(self.enter(mode="name").status_code, 403)
        recovered = self.post(f"/deliveries/{self.delivery.pk}/recover", {"recovery_code": recovery.code(Attempt.objects.get(pk=a["id"]))})
        self.assertEqual(recovered.data["id"], a["id"])
        self.assertEqual(self.command("open_entry").status_code, 200)
        self.assertEqual(self.enter(mode="name").status_code, 201)

    def test_unified_lobby_recovery_shared_deadline_and_late_arrival(self):
        self.mode()
        a = self.attempt()
        self.assertEqual(a["live_state"], "waiting")
        self.assertEqual(a["questions"], [])
        self.assertIsNone(a["deadline"])
        self.assertEqual(self.enter().data["id"], a["id"])
        self.assertEqual(self.post(f"/attempts/{a['id']}/save", {"revision": 0}).status_code, 423)
        second = APIClient()
        b = self.post(f"/deliveries/{self.delivery.pk}/enter", {
            "mode": "name", "first_name": "Second", "last_name": "Student"
        }, second).data
        self.assertEqual(self.command("start").status_code, 200)
        first_live = self.live(a).data
        second_live = self.live(b, second).data
        self.assertEqual(first_live["deadline"], second_live["deadline"])
        self.assertEqual(first_live["live_state"], "running")
        self.assertNotIn("questions", first_live)
        self.assertEqual(len(self.post(f"/attempts/{a['id']}/read").data["questions"]), 2)
        self.assertEqual(self.post(f"/attempts/{a['id']}/save", {"revision": 0}).status_code, 423)
        self.assertEqual(self.command("start").status_code, 200)
        self.client = APIClient()
        self.assertEqual(self.enter(mode="name").status_code, 403)
        self.command("open_entry")
        self.assertEqual(self.enter(mode="name").data["deadline"], first_live["deadline"])

    def test_pause_stops_writes_and_restores_time_with_individual_hold(self):
        a = self.attempt()
        original = Attempt.objects.get(pk=a["id"])
        pause_at = original.started_at + timedelta(minutes=3)
        with patch("django.utils.timezone.now", return_value=pause_at):
            self.assertEqual(self.command("pause_class").status_code, 200)
            self.assertEqual(self.command("pause_student", attempt_id=a["id"]).status_code, 200)
            live = self.live(a).data
            self.assertEqual(live["live_state"], "paused")
            self.assertAlmostEqual(live["remaining_seconds"], 42 * 60, delta=1)
            for verb in ("save", "submit"):
                result = self.post(f"/attempts/{a['id']}/{verb}", {"revision": 0})
                self.assertEqual(result.status_code, 423)
            self.assertEqual(self.post(f"/attempts/{a['id']}/read").data["questions"], [])
        resume_at = pause_at + timedelta(minutes=8)
        with patch("django.utils.timezone.now", return_value=resume_at):
            self.command("resume_class")
            self.assertEqual(self.live(a).data["live_state"], "paused")
            self.command("resume_student", attempt_id=a["id"])
            new = self.live(a).data
            self.assertEqual(new["live_state"], "running")
            self.assertEqual(Attempt.objects.get(pk=a["id"]).deadline, original.deadline + timedelta(minutes=8))
            self.assertEqual(self.post(f"/attempts/{a['id']}/save", {"revision": 0}).status_code, 423)
            self.assertEqual(self.post(f"/attempts/{a['id']}/save", {
                "revision": 0, "control_revision": new["control_revision"]
            }).status_code, 200)

    def test_independent_entry_during_class_pause_waits_with_full_timer(self):
        a = self.attempt()
        self.command("pause_class")
        self.client = APIClient()
        b = self.enter(mode="name").data
        self.assertEqual(b["live_state"], "waiting")
        self.assertEqual(b["questions"], [])
        self.command("resume_class")
        self.assertEqual(self.live(b).data["live_state"], "running")
        row = Attempt.objects.get(pk=b["id"])
        self.assertAlmostEqual((row.deadline - row.started_at).total_seconds(), 45 * 60, delta=1)
        self.assertEqual(Attempt.objects.get(pk=a["id"]).control_revision, 2)

    @staticmethod
    def run_expiry_worker():
        # The command's connection cleanup normally runs outside a TestCase transaction.
        with patch("exams.management.commands.expire_attempts.close_old_connections"):
            call_command("expire_attempts")

    def test_scheduled_cutoff_expires_lobby_without_grade(self):
        cutoff = timezone.now() + timedelta(minutes=5)
        self.mode(cutoff)
        a = self.attempt()
        with patch("django.utils.timezone.now", return_value=cutoff + timedelta(seconds=1)):
            self.run_expiry_worker()
            snapshot = self.live(a).data
            self.assertEqual(snapshot["status"], "not_started")
            self.assertEqual(self.command("start").status_code, 400)
        row = Attempt.objects.get(pk=a["id"])
        self.assertIsNone(row.submitted_at)
        self.assertEqual(row.grades, {})

    def test_paused_attempt_auto_submits_last_answers_at_accommodated_cutoff(self):
        cutoff = timezone.now() + timedelta(minutes=2)
        self.delivery.closes_at = cutoff
        self.delivery.save()
        Allowance.objects.create(delivery=self.delivery, student=self.student, extra_minutes=2)
        a = self.attempt()
        answers = {self.questions[0]["id"]: [0]}
        self.post(f"/attempts/{a['id']}/save", {"revision": 0, "answers": answers})
        self.command("pause_class")
        with patch("django.utils.timezone.now", return_value=cutoff + timedelta(minutes=1)):
            self.run_expiry_worker()
            self.assertEqual(self.live(a).data["live_state"], "paused")
        with patch("django.utils.timezone.now", return_value=cutoff + timedelta(minutes=3)):
            self.run_expiry_worker()
            self.assertEqual(self.live(a).data["status"], "submitted")
        row = Attempt.objects.get(pk=a["id"])
        self.assertEqual(row.answers, answers)
        self.assertEqual(row.submitted_at, cutoff + timedelta(minutes=2))

    def test_class_time_is_idempotent_and_shared_with_late_arrivals(self):
        self.mode()
        a = self.attempt()
        self.command("start")
        row = Attempt.objects.get(pk=a["id"])
        request_id = str(uuid4())
        self.command("pause_class")
        self.assertEqual(self.command("extend_class", minutes=5, request_id=request_id).status_code, 200)
        self.assertEqual(self.command("extend_class", minutes=5, request_id=request_id).status_code, 200)
        self.assertEqual(self.command("extend_class", minutes=8, request_id=request_id).status_code, 400)
        self.command("resume_class")
        updated = Attempt.objects.get(pk=a["id"]).deadline
        self.assertAlmostEqual((updated - row.deadline).total_seconds(), 300, delta=1)
        self.command("open_entry")
        self.client = APIClient()
        self.enter(mode="name")
        self.assertEqual(
            Attempt.objects.get(delivery=self.delivery, student=None).deadline, updated
        )

    def test_hands_announcements_private_replies_and_authorization(self):
        self.mode()
        a = self.attempt()
        second = APIClient()
        b = self.post(f"/deliveries/{self.delivery.pk}/enter", {
            "mode": "name", "first_name": "Another", "last_name": "Student"
        }, second).data
        self.assertEqual(self.command("start", client=self.second).status_code, 404)
        self.assertEqual(self.live(a, second).status_code, 403)
        path = f"/attempts/{a['id']}/assistance"
        self.assertIsNotNone(self.post(path, {"action": "hand", "raised": True}).data["hand_raised_at"])
        self.assertEqual(self.command("resolve_hand", attempt_id=a["id"]).status_code, 200)
        self.assertIsNone(self.live(a).data["hand_raised_at"])
        self.assertEqual(self.command("announce", text="Class notice").status_code, 200)
        private = {"action": "message", "text": "Private question", "request_id": str(uuid4())}
        self.assertEqual(self.post(path, private).status_code, 200)
        self.assertEqual(self.post(path, private).status_code, 200)
        self.assertEqual(ProctorEvent.objects.filter(kind="student_message").count(), 1)
        self.assertEqual(self.command("teacher_message", attempt_id=a["id"], text="Private reply").status_code, 200)
        self.assertEqual(
            {m["text"] for m in self.live(a).data["chat"]["items"]},
            {"Class notice", "Private question", "Private reply"}
        )
        self.assertEqual([m["text"] for m in self.live(b, second).data["chat"]["items"]], ["Class notice"])
        monitor = self.teacher.get(f"/api/v1/deliveries/{self.delivery.pk}/proctor", {"attempt": a["id"]})
        self.assertEqual(len(monitor.data["conversation"]["items"]), 2)
        self.assertTrue(all(a["last_contact"] for a in monitor.data["attempts"]))

    def test_seb_lobby_and_live_controls_in_both_verification_modes(self):
        for mode in ("strict", "config"):
            with self.subTest(mode=mode):
                self.mode()
                self.enable_seb()
                self.delivery.seb_verification_mode = mode
                self.delivery.save(update_fields=["seb_verification_mode"])
                proof = self.proof()
                if mode == "config":
                    proof.pop("browserExamKey")
                self.client = APIClient()
                self.assertEqual(self.enter(mode="name").status_code, 403)
                a = self.enter(mode="name", seb=proof).data
                self.assertEqual(a["live_state"], "waiting")
                self.assertEqual(self.live(a, seb=proof).status_code, 200)
                self.command("start")
                self.assertEqual(self.live(a, seb=proof).data["live_state"], "running")
                self.command("pause_class")
                self.assertEqual(self.live(a, seb=proof).data["live_state"], "paused")
                self.command("resume_class")
                self.assertEqual(self.live(a, seb=proof).data["live_state"], "running")
                self.assertEqual(self.live(a).status_code, 403)
                self.delivery.unified_started_at = None
                self.delivery.shared_deadline = None
                self.delivery.closed = False
                self.delivery.save()
                self.assertTrue(Attempt.objects.get(pk=a["id"]).blocked)

    def test_before_start_and_during_pause_media_is_withheld_even_if_results_released(self):
        from .models import Media

        self.mode()
        media = Media.objects.create(test=self.test, file="questions/does-not-need-to-exist.jpg")
        self.questions[0]["image"] = f"/api/v1/media/{media.pk}"
        self.version.payload["questions"] = self.questions
        self.version.save()
        self.delivery.released = True
        self.delivery.show_answers = True
        self.delivery.save()
        a = self.attempt()
        self.assertNotIn("grades", a)
        self.assertEqual(self.client.get(self.questions[0]["image"]).status_code, 403)
        self.command("start")
        self.command("pause_class")
        self.assertEqual(self.client.get(self.questions[0]["image"]).status_code, 403)

    def test_close_caps_resumed_clock_but_does_not_shorten_frozen_display(self):
        cutoff = timezone.now() + timedelta(minutes=7)
        self.delivery.closes_at = cutoff
        self.delivery.save()
        a = self.attempt()
        self.command("pause_class")
        frozen = self.live(a).data["remaining_seconds"]
        with patch("django.utils.timezone.now", return_value=cutoff - timedelta(minutes=1)):
            self.command("extend_class", minutes=5)
            self.assertEqual(self.live(a).data["remaining_seconds"], frozen)
            self.command("resume_class")
        self.assertEqual(Attempt.objects.get(pk=a["id"]).deadline, cutoff)

    def test_seb_launch_and_recovery_remain_available_when_admission_closes(self):
        self.enable_seb()
        a = self.enter(seb=self.proof()).data
        self.command("close_entry")
        self.client = APIClient()
        launch = self.post(f"/deliveries/{self.delivery.pk}/launch")
        self.assertEqual(launch.status_code, 200)
        path = launch.data["config_url"].split("exam.example.com", 1)[1]
        self.assertEqual(self.client.get(path).status_code, 200)
        resp = self.post(f"/deliveries/{self.delivery.pk}/recover", {
            "recovery_code": recovery.code(Attempt.objects.get(pk=a["id"])), "seb": self.proof(),
        })
        self.assertEqual(resp.data["id"], a["id"])


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ProctorConcurrencyTests(TransactionTestCase):
    setUp = fixtures.PlatformTests.setUp
    post = fixtures.PlatformTests.post
    enter = fixtures.PlatformTests.enter
    attempt = fixtures.PlatformTests.attempt
    command = ProctorTests.command

    @skipUnlessDBFeature("has_select_for_update")
    def test_in_flight_save_commits_before_pause_then_later_writes_are_fenced(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from django.db import close_old_connections, connections
        from . import proctor, views

        attempt = self.attempt()
        save_locked = Event()
        command_arrived = Event()
        release_save = Event()
        validate = views.validate_answers
        remember = proctor.remember
        answers = {self.questions[0]["id"]: [0]}

        def hold_save(*args):
            save_locked.set()
            if not release_save.wait(5):
                raise RuntimeError("Pause command did not arrive.")
            return validate(*args)

        def signal_command(*args):
            result = remember(*args)
            command_arrived.set()
            return result

        def call(fn, *args):
            close_old_connections()
            try:
                return fn(*args)
            finally:
                connections.close_all()

        path = f"/attempts/{attempt['id']}/save"
        with patch.object(views, "validate_answers", side_effect=hold_save), patch.object(
            proctor, "remember", side_effect=signal_command
        ), ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(call, self.post, path, {"revision": 0, "answers": answers})
            try:
                self.assertTrue(save_locked.wait(5))
                pause = pool.submit(call, self.command, "pause_class")
                self.assertTrue(command_arrived.wait(5))
                self.assertFalse(pause.done())
            finally:
                release_save.set()
            self.assertEqual(first.result(5).status_code, 200)
            self.assertEqual(pause.result(5).status_code, 200)
        self.assertEqual(self.post(path, {"revision": 1, "answers": {}}).status_code, 423)
        self.command("resume_class")
        self.assertEqual(self.post(path, {"revision": 1, "answers": {}}).status_code, 423)
        self.assertEqual(Attempt.objects.get(pk=attempt["id"]).answers, answers)
