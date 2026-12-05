from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from . import recovery
from .models import Attempt, RecoveryTicket
from .test_proctor import ProctorTests
from .tests import PlatformTests


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PUBLIC_ORIGIN="https://exam.example.com",
)
class ChatRecoveryTests(TestCase):
    setUp = PlatformTests.setUp
    post = PlatformTests.post
    enter = PlatformTests.enter
    attempt = PlatformTests.attempt
    command = ProctorTests.command

    def recovery_request(self, a, action, body=None, client=None):
        return self.post(f"/attempts/{a['id']}/recovery/{action}", body or {}, client)

    def test_recovery_is_hidden_until_submission_and_owner_can_retrieve(self):
        a = self.attempt()
        self.assertNotIn("recovery_code", a)
        self.assertEqual(self.recovery_request(a, "code").status_code, 403)
        self.assertEqual(self.recovery_request(a, "code", client=self.second).status_code, 403)
        code = self.recovery_request(a, "code", client=self.teacher).data["recovery_code"]
        self.assertTrue(recovery.valid(Attempt.objects.get(pk=a["id"]), code.split(".")[1]))
        receipt = self.post(f"/attempts/{a['id']}/submit", {"revision": 0})
        self.assertEqual(receipt.data["recovery_code"], code)
        self.assertEqual(self.recovery_request(a, "code").data["recovery_code"], code)

    def test_disable_early_submit_is_enforced_and_expiry_automatically_submits(self):
        a = self.attempt()
        self.assertEqual(self.command("submission_policy", allowed=False).status_code, 200)
        self.assertEqual(self.post(f"/attempts/{a['id']}/submit", {"revision": 0}).status_code, 423)
        self.assertEqual(self.post(f"/attempts/{a['id']}/save", {"revision": 0}).status_code, 200)
        Attempt.objects.filter(pk=a["id"]).update(deadline=timezone.now() - timedelta(seconds=1))
        receipt = self.post(f"/attempts/{a['id']}/live")
        self.assertEqual(receipt.data["status"], "submitted")
        self.assertIn("recovery_code", self.post(f"/attempts/{a['id']}/read").data)

    def test_announcement_delta_and_deletion_are_scoped_to_the_owner(self):
        self.command("announce", text="First")
        messages = self.teacher.get(f"/api/v1/deliveries/{self.delivery.pk}/proctor").data["announcements"]
        first = messages["items"][0]["id"]
        self.command("announce", text="Second")
        self.assertEqual(self.command("delete_announcement", message_id=first, client=self.second).status_code, 404)
        self.assertEqual(self.command("delete_announcement", message_id=first).status_code, 200)
        a = self.attempt()
        delta = self.post(f"/attempts/{a['id']}/live", {"after": first}).data["chat"]["items"]
        self.assertTrue(next(m for m in delta if m["id"] == first)["deleted"])
        self.assertEqual(next(m for m in delta if m["text"] == "Second")["kind"], "announce")

    def test_email_is_submitted_session_only_limited_and_reports_failure(self):
        a = self.attempt()
        self.assertEqual(self.recovery_request(a, "email", {"email": "student@example.com"}).status_code, 403)
        self.post(f"/attempts/{a['id']}/submit", {"revision": 0})
        self.assertEqual(self.recovery_request(a, "email", {"email": "invalid"}).status_code, 400)
        for _ in range(3):
            self.assertEqual(self.recovery_request(a, "email", {"email": "student@example.com"}).status_code, 200)
        self.assertEqual(len(mail.outbox), 3)
        self.assertIn(recovery.code(Attempt.objects.get(pk=a["id"])), mail.outbox[0].body)
        self.assertEqual(self.recovery_request(a, "email", {"email": "student@example.com"}).status_code, 400)
        self.assertEqual(self.recovery_request(a, "email", {"email": "student@example.com"}, self.teacher).status_code, 403)

    def test_qr_uses_one_time_expiring_ticket_and_rebinds_the_attempt(self):
        a = self.attempt()
        issued = self.recovery_request(a, "qr", client=self.teacher)
        self.assertEqual(issued.status_code, 200, issued.data)
        self.assertTrue(issued.data["image"].startswith("data:image/svg+xml;base64,"))
        ticket = issued.data["url"].split("recovery_ticket=")[1]
        other = APIClient()
        path = f"/deliveries/{self.delivery.pk}/redeem"
        resumed = self.post(path, {"ticket": ticket}, other)
        self.assertEqual(resumed.data["id"], a["id"])
        self.assertEqual(self.post(path, {"ticket": ticket}, other).status_code, 403)
        self.assertEqual(self.post(f"/attempts/{a['id']}/read").status_code, 403)
        fresh = self.recovery_request(a, "qr", client=self.teacher).data["url"].split("recovery_ticket=")[1]
        RecoveryTicket.objects.filter(consumed_at=None).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post(path, {"ticket": fresh}, other).status_code, 403)

    def test_email_transport_failure_is_reported_without_claiming_sent(self):
        a = self.attempt()
        self.post(f"/attempts/{a['id']}/submit", {"revision": 0})
        with patch("exams.views.send_mail", side_effect=OSError("unavailable")):
            result = self.recovery_request(a, "email", {"email": "student@example.com"})
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("sent", result.data)

    def test_monitor_never_broadcasts_recovery_codes_even_after_submission(self):
        a = self.attempt()
        self.post(f"/attempts/{a['id']}/submit", {"revision": 0})
        monitor = self.teacher.get(f"/api/v1/deliveries/{self.delivery.pk}/monitor")
        self.assertNotIn("recovery_code", monitor.data["attempts"][0])

    def test_native_recovery_requires_valid_seb_and_preserves_ticket_on_rejection(self):
        self.enable_seb = PlatformTests.enable_seb.__get__(self)
        self.proof = PlatformTests.proof.__get__(self)
        self.enable_seb()
        a = self.enter(seb=self.proof()).data
        issued = self.recovery_request(a, "qr", client=self.teacher).data
        ticket = issued["url"].split("recovery_ticket=")[1]
        path = f"/deliveries/{self.delivery.pk}/redeem"
        other = APIClient()
        self.assertEqual(self.post(path, {"ticket": ticket}, other).status_code, 403)
        self.assertFalse(RecoveryTicket.objects.get(attempt_id=a["id"]).consumed_at)
        Attempt.objects.filter(pk=a["id"]).update(blocked=True)
        self.assertEqual(self.post(path, {"ticket": ticket, "seb": self.proof()}, other).status_code, 403)
        Attempt.objects.filter(pk=a["id"]).update(blocked=False)
        self.assertEqual(self.post(path, {"ticket": ticket, "seb": self.proof()}, other).status_code, 200)

    def test_legacy_recovery_tokens_and_rotated_signing_key_remain_valid(self):
        import hashlib
        a = Attempt.objects.get(pk=self.attempt()["id"])
        a.recovery_hash = hashlib.sha256(b"original-token").hexdigest()
        a.save(update_fields=["recovery_hash"])
        self.assertTrue(recovery.valid(a, "original-token"))
        self.assertFalse(recovery.valid(a, "wrong-token"))
        old = recovery.token(a)
        from django.conf import settings
        with override_settings(SECRET_KEY="rotated", SECRET_KEY_FALLBACKS=[settings.SECRET_KEY]):
            self.assertTrue(recovery.valid(a, old))

    def test_burst_deltas_do_not_skip_messages_and_history_pages_end(self):
        from .models import ProctorEvent
        from .proctor import message_page
        for i in range(125):
            ProctorEvent.objects.create(delivery=self.delivery, kind="announce", request_id=uuid4(), payload={"text": str(i)})
        initial = message_page(self.delivery)
        self.assertEqual(len(initial["items"]), 50)
        older = message_page(self.delivery, before=initial["older_before"])
        oldest = message_page(self.delivery, before=older["older_before"])
        self.assertEqual(len(oldest["items"]), 25)
        self.assertIsNone(oldest["older_before"])
        cursor = 0
        seen = []
        for _ in range(3):
            page = message_page(self.delivery, after=cursor)
            seen += [m["text"] for m in page["items"]]
            cursor = page["cursor"]
        self.assertEqual(seen, [str(i) for i in range(125)])
        self.assertEqual(message_page(self.delivery, after=cursor)["items"], [])


from django.test import TransactionTestCase, skipUnlessDBFeature


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    PUBLIC_ORIGIN="https://exam.example.com",
)
class ChatCursorConcurrencyTests(TransactionTestCase):
    setUp = PlatformTests.setUp
    post = PlatformTests.post
    enter = PlatformTests.enter
    attempt = PlatformTests.attempt
    command = ProctorTests.command

    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_messages_commit_in_cursor_order(self):
        from concurrent.futures import ThreadPoolExecutor, TimeoutError
        from threading import Event
        from django.db import close_old_connections, connections
        from . import proctor

        a = self.attempt()
        created = Event()
        release = Event()
        second_started = Event()
        remember = proctor.remember

        def hold_first(*args):
            result = remember(*args)
            if args[3] == "announce":
                created.set()
                if not release.wait(5):
                    raise RuntimeError("First message was not released.")
            return result

        def call(fn, *args):
            close_old_connections()
            try:
                return fn(*args)
            finally:
                connections.close_all()

        def student_message():
            second_started.set()
            return self.post(f"/attempts/{a['id']}/assistance", {
                "action": "message", "text": "Second", "request_id": str(uuid4()),
            })

        with patch.object(proctor, "remember", side_effect=hold_first), ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(call, lambda: self.command("announce", text="First"))
            self.assertTrue(created.wait(3))
            second = pool.submit(call, student_message)
            try:
                self.assertTrue(second_started.wait(3))
                with self.assertRaises(TimeoutError):
                    second.result(timeout=0.2)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=3).status_code, 200)
            self.assertEqual(second.result(timeout=3).status_code, 200)
        page = proctor.message_page(self.delivery, Attempt.objects.get(pk=a["id"]), after=0)
        self.assertEqual([m["text"] for m in page["items"]], ["First", "Second"])
