from datetime import timedelta
from uuid import uuid4
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .tests import PlatformTests
from .models import Attempt, AuditEvent
from . import lifecycle, recovery


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"], PUBLIC_ORIGIN="https://exam.example.com")
class ExpandedAttemptsTests(TestCase):
    setUp = PlatformTests.setUp
    post = PlatformTests.post
    enter = PlatformTests.enter
    attempt = PlatformTests.attempt

    def command(self, a, action, params=None, **extra):
        obj = Attempt.all_objects.get(pk=a["id"])
        return self.post(f"/deliveries/{self.delivery.pk}/commands", {
            "request_id": str(uuid4()), "attempt_ids": [a["id"]], "action": action,
            "params": params or {}, "expected": {str(a["id"]): obj.control_revision}, **extra,
        }, self.teacher)

    def test_checkpoint_freezes_and_resumes_same_attempt_with_working_documents(self):
        a = self.attempt()
        answer = {self.questions[0]["id"]: [0]}
        self.assertEqual(self.command(a, "save_later").status_code, 200)
        obj = Attempt.objects.get(pk=a["id"])
        self.assertEqual(obj.status, "saving")
        remaining = obj.saved_remaining
        checkpoint = self.post(f"/attempts/{a['id']}/checkpoint", {
            "revision": 0, "control_revision": obj.control_revision, "answers": answer,
        })
        self.assertEqual(checkpoint.status_code, 200, checkpoint.data)
        self.assertEqual(checkpoint.data["status"], "saved")
        self.assertEqual(checkpoint.data["questions"], [])
        self.assertEqual(len(checkpoint.data["resume_code"]), 6)
        self.assertIn("recovery_code", checkpoint.data)
        self.assertEqual(self.post(f"/attempts/{a['id']}/resume").status_code, 403)
        self.assertEqual(self.command(a, "release_saved").status_code, 200)
        resumed = self.post(f"/attempts/{a['id']}/resume")
        self.assertEqual(resumed.status_code, 200, resumed.data)
        self.assertEqual(resumed.data["answers"], answer)
        self.assertEqual(resumed.data["status"], "running")
        obj.refresh_from_db()
        self.assertLess(abs((obj.deadline - timezone.now() - remaining).total_seconds()), 2)
        self.assertFalse(obj.resume_digest)
        self.assertEqual(Attempt.objects.count(), 1)

    def test_checkpoint_timeout_preserves_acknowledged_work_and_rejects_late_upload(self):
        a = self.attempt()
        self.command(a, "save_later")
        Attempt.objects.filter(pk=a["id"]).update(checkpoint_due_at=timezone.now() - timedelta(seconds=1))
        live = self.post(f"/attempts/{a['id']}/live").data
        self.assertEqual(live["status"], "saved")
        self.assertFalse(live["checkpoint_confirmed"])
        late = self.post(f"/attempts/{a['id']}/checkpoint", {"revision": 0})
        self.assertEqual(late.status_code, 409)
        self.assertEqual(Attempt.objects.get(pk=a["id"]).answers, {})

    def saved(self):
        a = self.attempt()
        self.command(a, "save_later")
        obj = Attempt.objects.get(pk=a["id"])
        self.post(f"/attempts/{a['id']}/checkpoint", {"revision": 0, "control_revision": obj.control_revision})
        return a

    def test_numeric_code_release_expiry_replacement_and_recovery_rebinding(self):
        a = self.saved()
        obj = Attempt.objects.get(pk=a["id"])
        code = lifecycle.numeric_code(obj)
        path = f"/deliveries/{self.delivery.pk}/resume-code"
        other = APIClient()
        self.assertEqual(self.post(path, {"code": code}, other).status_code, 403)
        self.command(a, "release_saved")
        self.assertEqual(self.post(path, {"code": code}, other).status_code, 200)
        self.assertEqual(self.post(f"/attempts/{a['id']}/read").status_code, 403)
        self.command(a, "replace_code")
        self.assertEqual(self.post(path, {"code": code}, other).status_code, 403)
        obj.refresh_from_db()
        replacement = lifecycle.numeric_code(obj)
        Attempt.objects.filter(pk=obj.pk).update(resume_expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post(path, {"code": replacement}, other).status_code, 403)
        # Expired short codes do not invalidate the long recovery code.
        recovered = self.post(f"/deliveries/{self.delivery.pk}/recover", {"recovery_code": recovery.code(obj)}, other)
        self.assertEqual(recovered.status_code, 200)

    def test_trash_hides_attempt_and_invalidates_recovery_then_restores_locked(self):
        a = self.attempt()
        obj = Attempt.objects.get(pk=a["id"])
        code = recovery.code(obj)
        self.assertEqual(self.command(a, "trash").status_code, 200)
        self.assertFalse(Attempt.objects.filter(pk=obj.pk).exists())
        self.assertEqual(self.post(f"/attempts/{obj.pk}/read").status_code, 404)
        self.assertEqual(self.post(f"/deliveries/{self.delivery.pk}/recover", {"recovery_code": code}).status_code, 404)
        self.assertEqual(self.teacher.get(f"/api/v1/deliveries/{self.delivery.pk}/monitor").data["attempts"], [])
        trash = self.teacher.get(f"/api/v1/deliveries/{self.delivery.pk}/monitor?trash=1").data["attempts"]
        self.assertEqual(len(trash), 1)
        self.assertEqual(self.command(a, "restore").status_code, 200)
        obj.refresh_from_db()
        self.assertEqual(obj.status, "saved")
        self.assertFalse(obj.resume_released)

    def test_bulk_authorization_stale_controls_and_request_id_are_enforced(self):
        a = self.attempt()
        request_id = str(uuid4())
        body = {"request_id": request_id, "attempt_ids": [a["id"]], "action": "pause", "params": {}, "expected": {str(a["id"]): 0}}
        path = f"/deliveries/{self.delivery.pk}/commands"
        self.assertEqual(self.post(path, body, self.second).status_code, 404)
        self.assertEqual(self.post(path, body, self.teacher).status_code, 200)
        self.assertEqual(self.post(path, body, self.teacher).status_code, 200)
        self.assertEqual(AuditEvent.objects.filter(action="attempt.pause").count(), 1)
        body["request_id"] = str(uuid4())
        self.assertEqual(self.post(path, body, self.teacher).status_code, 409)

    def test_untimed_pause_resume_submission_and_hard_closing_time(self):
        self.delivery.timing_mode = "untimed"
        self.delivery.allow_early_submission = False
        self.delivery.save()
        a = self.attempt()
        self.assertIsNone(a["deadline"])
        self.assertTrue(a["allow_early_submission"])
        self.command(a, "pause")
        self.assertEqual(self.post(f"/attempts/{a['id']}/live").data["live_state"], "paused")
        self.command(a, "resume")
        self.assertEqual(self.post(f"/attempts/{a['id']}/live").data["live_state"], "running")
        a = self.post(f"/attempts/{a['id']}/read").data
        result = self.post(f"/attempts/{a['id']}/submit", {"revision": a["revision"], "control_revision": a["control_revision"]})
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["status"], "submitted")

    def test_time_removal_ends_attempt_and_saved_submission_is_supported(self):
        a = self.attempt()
        self.assertTrue(self.command(a, "remove_time", {"minutes": 1440}).data["outcomes"][0]["applied"])
        self.assertEqual(Attempt.objects.get(pk=a["id"]).status, "submitted")

    def test_notes_are_validated_saved_and_visible_to_owner(self):
        a = self.attempt()
        qid = self.questions[0]["id"]
        annotations = {qid: {"note": "Review this", "eliminated": [1], "highlights": [{"id": "one", "target": "prompt", "start": 0, "end": 2, "color": "pink"}]}}
        saved = self.post(f"/attempts/{a['id']}/save", {"revision": 0, "annotations": annotations})
        self.assertEqual(saved.status_code, 200, saved.data)
        detail = self.teacher.get(f"/api/v1/attempts/{a['id']}/information")
        self.assertEqual(detail.data["annotations"], annotations)
        annotations[qid]["highlights"][0]["end"] = 999999
        self.assertEqual(self.post(f"/attempts/{a['id']}/save", {"revision": 1, "annotations": annotations}).status_code, 400)

    def test_structured_essay_rejects_scripts_and_derives_plain_text(self):
        from .working_tools import essay_text
        from rest_framework.exceptions import ValidationError
        document = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "An essay", "marks": [{"type": "strong"}]}]}]}
        self.assertEqual(essay_text(document), "An essay")
        document["content"][0]["content"][0]["marks"] = [{"type": "link", "attrs": {"href": "javascript:alert(1)"}}]
        with self.assertRaises(ValidationError):
            essay_text(document)

    def test_unified_untimed_start_and_closing_time_expiry(self):
        from .test_proctor import ProctorTests
        self.delivery.timing_mode = "untimed"
        self.delivery.start_mode = "unified"
        self.delivery.closes_at = timezone.now() + timedelta(minutes=10)
        self.delivery.save()
        a = self.attempt()
        self.assertEqual(a["status"], "waiting")
        ProctorTests.command(self, "start")
        live = self.post(f"/attempts/{a['id']}/live").data
        self.assertEqual(live["live_state"], "running")
        self.assertEqual(live["deadline"], self.delivery.closes_at)
        Attempt.objects.filter(pk=a["id"]).update(deadline=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post(f"/attempts/{a['id']}/live").data["status"], "submitted")

    def test_bulk_mixed_states_skip_ineligible_and_force_submission_fences_checkpoint(self):
        a = self.saved()
        result = self.command(a, "force_submit")
        self.assertTrue(result.data["outcomes"][0]["applied"])
        self.assertEqual(self.post(f"/attempts/{a['id']}/checkpoint", {"revision": 0}).status_code, 409)
        other = APIClient()
        b = self.post(f"/deliveries/{self.delivery.pk}/enter", {"mode": "name", "first_name": "Other", "last_name": "Student"}, other)
        ids = [str(a["id"]), str(b.data["id"])]
        controls = {str(obj.pk): obj.control_revision for obj in Attempt.objects.filter(pk__in=ids)}
        result = self.post(f"/deliveries/{self.delivery.pk}/commands", {"request_id": str(uuid4()), "action": "pause", "attempt_ids": ids, "expected": controls}, self.teacher)
        self.assertEqual(sum(item["applied"] for item in result.data["outcomes"]), 1)

    def test_restore_conflict_does_not_overwrite_new_attempt(self):
        a = self.attempt()
        self.command(a, "trash")
        newer = self.attempt()
        outcome = self.command(a, "restore").data["outcomes"][0]
        self.assertFalse(outcome["applied"])
        self.assertNotEqual(newer["id"], a["id"])
        self.assertFalse(Attempt.objects.filter(pk=a["id"]).exists())

    def test_scheduled_release_blocks_all_reentry_methods_until_available(self):
        a = self.saved()
        available = timezone.now() + timedelta(days=1)
        self.command(a, "release_saved", {"available_at": available.isoformat()})
        self.assertEqual(self.post(f"/attempts/{a['id']}/resume").status_code, 403)
        obj = Attempt.objects.get(pk=a["id"])
        self.assertEqual(self.post(f"/deliveries/{self.delivery.pk}/resume-code", {"code": lifecycle.numeric_code(obj)}).status_code, 403)
        # Existing account credentials recover the saved page without starting its clock.
        self.assertEqual(self.enter().data["status"], "saved")
        self.command(a, "revoke_release")
        obj.refresh_from_db()
        self.assertFalse(obj.resume_digest)

    def test_short_code_failed_attempt_limits_survive_a_new_api_client(self):
        path = f"/deliveries/{self.delivery.pk}/resume-code"
        for _ in range(5):
            self.assertEqual(self.post(path, {"code": "000000"}).status_code, 403)
        result = self.post(path, {"code": "000000"})
        self.assertIn("Too many", str(result.data))

    def test_checkpoint_includes_rich_essay_notes_and_flags(self):
        a = self.attempt()
        qid = self.questions[1]["id"]
        doc = {"type": "doc", "content": [{"type": "paragraph", "attrs": {"textAlign": "center"}, "content": [{"type": "text", "text": "Reasoning", "marks": [{"type": "underline"}]}]}]}
        self.command(a, "save_later")
        obj = Attempt.objects.get(pk=a["id"])
        checkpoint = self.post(f"/attempts/{a['id']}/checkpoint", {"revision": 0, "control_revision": obj.control_revision, "essay_documents": {qid: doc}, "annotations": {qid: {"note": "Draft note"}}, "flags": [qid]})
        self.assertEqual(checkpoint.status_code, 200, checkpoint.data)
        self.assertEqual(checkpoint.data["answers"][qid], "Reasoning")
        self.assertEqual(checkpoint.data["essay_documents"][qid], doc)
        self.assertEqual(checkpoint.data["annotations"][qid]["note"], "Draft note")

    def test_control_actions_do_not_claim_an_answer_upload(self):
        a = self.attempt()
        before = Attempt.objects.get(pk=a["id"]).last_seen
        self.command(a, "add_time", {"minutes": 5})
        self.assertEqual(Attempt.objects.get(pk=a["id"]).last_seen, before)

    def test_trash_never_unlocks_frozen_seb_settings(self):
        a = self.attempt()
        self.command(a, "trash")
        detail = self.teacher.get(f"/api/v1/deliveries/{self.delivery.pk}")
        self.assertTrue(detail.data["seb_locked"])
        changed = self.teacher.patch(f"/api/v1/deliveries/{self.delivery.pk}", {"seb_options": {}, "seb_config_revision": self.delivery.seb_config_revision}, format="json")
        self.assertEqual(changed.status_code, 400)

    def test_name_entry_retake_credit_is_consumed_once(self):
        a = self.enter(mode="name").data
        self.post(f"/attempts/{a['id']}/submit", {"revision": 0})
        self.assertEqual(self.enter(mode="name").status_code, 403)
        self.command(a, "retake")
        next_attempt = self.enter(mode="name")
        self.assertEqual(next_attempt.status_code, 201, next_attempt.data)
        self.assertNotEqual(next_attempt.data["id"], a["id"])
        self.assertEqual(Attempt.objects.get(pk=a["id"]).retake_credits, 0)

    def test_saved_numeric_reentry_requires_seb_before_binding_and_resumption(self):
        PlatformTests.enable_seb(self)
        proof = PlatformTests.proof(self)
        a = self.enter(seb=proof).data
        self.command(a, "save_later")
        current = Attempt.objects.get(pk=a["id"])
        saved = self.post(f"/attempts/{a['id']}/checkpoint", {"revision": 0, "control_revision": current.control_revision, "seb": proof})
        self.assertEqual(saved.status_code, 200)
        self.command(a, "release_saved")
        other = APIClient()
        path = f"/deliveries/{self.delivery.pk}/resume-code"
        self.assertEqual(self.post(path, {"code": saved.data["resume_code"]}, other).status_code, 403)
        current.refresh_from_db()
        self.assertTrue(current.resume_digest)
        recovered = self.post(path, {"code": saved.data["resume_code"], "seb": proof}, other)
        self.assertEqual(recovered.status_code, 200, recovered.data)
        resumed = self.post(f"/attempts/{a['id']}/resume", {"seb": proof}, other)
        self.assertEqual(resumed.status_code, 200, resumed.data)
        self.assertEqual(resumed.data["status"], "running")

    def test_long_unicode_essay_obeys_visible_text_limit(self):
        from .working_tools import essay_text
        text = "文" * 40000
        document = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}]}
        self.assertEqual(essay_text(document), text)
