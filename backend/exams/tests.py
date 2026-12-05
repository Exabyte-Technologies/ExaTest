from . import recovery
import base64, gzip, hashlib, json, plistlib, uuid
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password
from django.core import mail
from rest_framework.test import APIClient
from .models import (
    Teacher,
    Test,
    TestShare,
    Roster,
    RosterShare,
    Student,
    Delivery,
    TestVersion,
    Attempt,
    Allowance,
)
from .domain import validate_questions, grade, finish
from . import seb


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PUBLIC_ORIGIN="https://exam.example.com",
)
class PlatformTests(TestCase):
    def setUp(self):
        self.owner = Teacher.objects.create_user(
            username="owner@example.com",
            email="owner@example.com",
            password="GoodPassword!28",
            verified=True,
        )
        self.other = Teacher.objects.create_user(
            username="other@example.com",
            email="other@example.com",
            password="GoodPassword!28",
            verified=True,
        )
        self.teacher = APIClient()
        self.teacher.force_login(self.owner)
        self.second = APIClient()
        self.second.force_login(self.other)
        self.client = APIClient()
        self.questions = [
            {
                "id": str(uuid.uuid4()),
                "type": "mcq",
                "prompt": "Which planet is closest to the Sun?",
                "points": 2,
                "options": ["Mercury", "Venus"],
                "correct": [0],
            },
            {
                "id": str(uuid.uuid4()),
                "type": "essay",
                "prompt": "Explain your reasoning.",
                "points": 3,
                "rubric": "A clear explanation.",
            },
        ]
        self.test = Test.objects.create(
            owner=self.owner, title="Example science test", questions=self.questions
        )
        self.roster = Roster.objects.create(owner=self.owner, title="Example class")
        self.student = Student.objects.create(
            username="alex-123",
            password=make_password("StudentPass!"),
            first_name="Alex",
            last_name="Chen",
        )
        self.roster.students.add(self.student)
        self.version = TestVersion.objects.create(
            test=self.test,
            number=1,
            payload={"questions": self.questions, "description": "Test instructions"},
        )
        self.delivery = Delivery.objects.create(
            owner=self.owner,
            version=self.version,
            title="Example delivery",
            entry_mode="both",
            roster=self.roster,
            seb_required=False,
        )

    def post(self, path, data=None, client=None):
        return (client or self.client).post("/api/v1" + path, data or {}, format="json")

    def enter(self, mode="account", **extra):
        return self.post(
            f"/deliveries/{self.delivery.pk}/enter",
            {
                "mode": mode,
                "username": self.student.username,
                "password": "StudentPass!",
                "first_name": "Sam",
                "last_name": "Taylor",
                **extra,
            },
        )

    def attempt(self):
        r = self.enter()
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def test_registration_requires_verification_and_sends_email(self):
        r = self.post(
            "/auth/register",
            {
                "email": "new@example.com",
                "password": "VeryDistinct!29",
                "name": "New Teacher",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertFalse(Teacher.objects.get(email="new@example.com").verified)
        self.assertEqual(
            self.post(
                "/auth/login",
                {"email": "new@example.com", "password": "VeryDistinct!29"},
            ).status_code,
            400,
        )
        token = mail.outbox[0].body.split("token=")[1].split()[0]
        self.assertEqual(self.post("/auth/verify", {"token": token}).status_code, 200)
        self.assertEqual(
            self.post(
                "/auth/login",
                {"email": "new@example.com", "password": "VeryDistinct!29"},
            ).status_code,
            200,
        )

    def test_guest_posts_require_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        url = f"/api/v1/deliveries/{self.delivery.pk}/enter"
        self.assertEqual(
            client.post(
                url,
                {"mode": "name", "first_name": "A", "last_name": "B"},
                format="json",
            ).status_code,
            403,
        )
        client.get("/api/v1/session")
        token = client.cookies["csrftoken"].value
        self.assertEqual(
            client.post(
                url,
                {"mode": "name", "first_name": "A", "last_name": "B"},
                format="json",
                HTTP_X_CSRFTOKEN=token,
            ).status_code,
            201,
        )

    def test_test_sharing_does_not_share_results_or_rosters(self):
        TestShare.objects.create(test=self.test, teacher=self.other, role="view")
        self.assertEqual(
            self.second.get(f"/api/v1/tests/{self.test.pk}").status_code, 200
        )
        self.assertEqual(
            self.second.patch(
                f"/api/v1/tests/{self.test.pk}", {"title": "No"}, format="json"
            ).status_code,
            403,
        )
        self.assertEqual(
            self.second.get(f"/api/v1/rosters/{self.roster.pk}").status_code, 403
        )
        self.assertEqual(
            self.second.get(
                f"/api/v1/deliveries/{self.delivery.pk}/monitor"
            ).status_code,
            404,
        )

    def test_editor_can_edit_but_cannot_publish_original(self):
        TestShare.objects.create(test=self.test, teacher=self.other, role="edit")
        self.assertEqual(
            self.second.patch(
                f"/api/v1/tests/{self.test.pk}", {"title": "Edited"}, format="json"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post(
                "/deliveries",
                {"test_id": self.test.pk, "entry_mode": "name"},
                self.second,
            ).status_code,
            403,
        )

    def test_copy_is_independent(self):
        TestShare.objects.create(test=self.test, teacher=self.other, role="view")
        r = self.post(f"/tests/{self.test.pk}", {}, self.second)
        self.assertEqual(r.status_code, 201)
        copied = Test.objects.get(pk=r.data["id"])
        self.assertEqual(copied.owner, self.other)
        copied.questions[0]["prompt"] = "Changed"
        copied.save()
        self.test.refresh_from_db()
        self.assertNotEqual(copied.questions, self.test.questions)

    def test_credentials_are_hashed_and_reusable_across_shared_rosters(self):
        r = self.post(
            f"/rosters/{self.roster.pk}",
            {"students": [{"first_name": "Jamie", "last_name": "Lee"}]},
            self.teacher,
        )
        self.assertEqual(r.status_code, 201)
        row = r.data["credentials"][0]
        s = Student.objects.get(pk=row["id"])
        self.assertNotEqual(s.password, row["password"])
        self.assertTrue(check_password(row["password"], s.password))
        RosterShare.objects.create(roster=self.roster, teacher=self.other, role="view")
        d = Delivery.objects.create(
            owner=self.other,
            version=self.version,
            title="Other test",
            roster=self.roster,
            seb_required=False,
            entry_mode="account",
        )
        for delivery in (self.delivery, d):
            r = self.post(
                f"/deliveries/{delivery.pk}/enter",
                {
                    "mode": "account",
                    "username": row["username"],
                    "password": row["password"],
                },
            )
            self.assertEqual(r.status_code, 201, r.data)
        result = self.second.get(f"/api/v1/rosters/{self.roster.pk}").data
        self.assertNotIn("password", json.dumps(result, default=str))

    def test_viewer_cannot_reset_student_password(self):
        RosterShare.objects.create(roster=self.roster, teacher=self.other, role="view")
        self.assertEqual(
            self.post(
                f"/rosters/{self.roster.pk}/students/{self.student.pk}/reset",
                {},
                self.second,
            ).status_code,
            403,
        )

    def test_names_required_and_duplicate_names_not_merged(self):
        self.assertEqual(self.enter(mode="name", last_name="").status_code, 400)
        a = self.enter(mode="name")
        self.assertEqual(a.status_code, 201)
        self.client = APIClient()
        b = self.enter(mode="name")
        self.assertEqual(b.status_code, 201)
        self.assertNotEqual(a.data["id"], b.data["id"])

    def test_optional_fields_are_validated(self):
        fid = str(uuid.uuid4())
        self.delivery.fields = [
            {"id": fid, "label": "Class", "type": "select", "options": ["A", "B"]}
        ]
        self.delivery.save()
        self.assertEqual(
            self.enter(mode="name", information={fid: "C"}).status_code, 400
        )
        self.assertEqual(self.enter(mode="name").status_code, 201)

    def test_credentials_must_belong_to_delivery_roster(self):
        self.roster.students.clear()
        self.assertEqual(self.enter().status_code, 400)

    def test_entry_mode_cannot_be_bypassed(self):
        self.delivery.entry_mode = "account"
        self.delivery.save()
        self.assertEqual(self.enter(mode="name").status_code, 403)

    def test_answer_keys_and_rubrics_never_leak_before_release(self):
        a = self.attempt()
        question = a["questions"][0]
        self.assertNotIn("correct", question)
        self.assertNotIn("rubric", a["questions"][1])
        self.assertNotIn("grades", a)
        public = self.client.get(f"/api/v1/deliveries/{self.delivery.pk}").data
        self.assertNotIn("questions", public)
        self.assertNotIn("browser_keys", public)

    def test_resume_reuses_attempt_and_retakes_need_allowance(self):
        a = self.attempt()
        r = self.enter()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(a["id"], r.data["id"])
        self.post(f"/attempts/{a['id']}/submit", {"revision": 0})
        self.assertEqual(self.enter().status_code, 403)
        Allowance.objects.create(
            delivery=self.delivery, student=self.student, max_attempts=2
        )
        r = self.enter()
        self.assertEqual(r.status_code, 201)
        self.assertNotEqual(r.data["id"], a["id"])

    def test_stale_save_does_not_overwrite_newer_answers(self):
        a = self.attempt()
        qid = self.questions[0]["id"]
        self.assertEqual(
            self.post(
                f"/attempts/{a['id']}/save", {"revision": 0, "answers": {qid: [0]}}
            ).status_code,
            200,
        )
        r = self.post(
            f"/attempts/{a['id']}/save", {"revision": 0, "answers": {qid: [1]}}
        )
        self.assertEqual(r.status_code, 409)
        self.assertEqual(Attempt.objects.get(pk=a["id"]).answers[qid], [0])

    def test_submission_is_idempotent(self):
        a = self.attempt()
        path = f"/attempts/{a['id']}/submit"
        r = self.post(path, {"revision": 0, "answers": {self.questions[0]["id"]: [0]}})
        self.assertEqual(r.status_code, 200)
        revision = r.data["revision"]
        r = self.post(path, {"revision": 0})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["revision"], revision)
        self.assertEqual(
            self.post(f"/attempts/{a['id']}/save", {"revision": revision}).status_code,
            409,
        )

    def test_expired_attempt_rejects_late_answers(self):
        a = self.attempt()
        obj = Attempt.objects.get(pk=a["id"])
        obj.deadline = timezone.now() - timedelta(seconds=1)
        obj.save()
        r = self.post(
            f"/attempts/{a['id']}/save",
            {"revision": 0, "answers": {self.questions[0]["id"]: [0]}},
        )
        self.assertEqual(r.status_code, 409)
        obj.refresh_from_db()
        self.assertEqual(obj.status, "submitted")
        self.assertEqual(obj.answers, {})

    def test_recovery_rebinds_session_and_invalidates_previous_browser(self):
        a = self.attempt()
        previous = self.client
        self.client = APIClient()
        r = self.post(
            f"/deliveries/{self.delivery.pk}/recover",
            {"recovery_code": recovery.code(Attempt.objects.get(pk=a["id"]))},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            self.post(f"/attempts/{a['id']}/read", {}, previous).status_code, 403
        )
        self.assertEqual(self.post(f"/attempts/{a['id']}/read").status_code, 200)

    def test_stranger_cannot_read_attempt(self):
        a = self.attempt()
        self.client = APIClient()
        self.assertEqual(self.post(f"/attempts/{a['id']}/read").status_code, 403)

    def test_results_release_hides_correct_answers_by_default(self):
        a = self.attempt()
        self.post(
            f"/attempts/{a['id']}/submit",
            {"revision": 0, "answers": {self.questions[0]["id"]: [0]}},
        )
        self.delivery.released = True
        self.delivery.save()
        r = self.post(f"/attempts/{a['id']}/read")
        self.assertEqual(r.data["score"], 2)
        self.assertFalse(r.data["grading_complete"])
        self.assertNotIn("correct", r.data["questions"][0])
        self.delivery.show_answers = True
        self.delivery.save()
        r = self.post(f"/attempts/{a['id']}/read")
        self.assertEqual(r.data["questions"][0]["correct"], [0])

    def test_manual_grades_validate_bounds_and_require_delivery_owner(self):
        a = self.attempt()
        self.post(f"/attempts/{a['id']}/submit", {"revision": 0})
        path = f"/api/v1/attempts/{a['id']}/manage"
        qid = self.questions[1]["id"]
        self.assertEqual(
            self.teacher.patch(
                path, {"grades": {qid: {"score": 4}}}, format="json"
            ).status_code,
            400,
        )
        self.assertEqual(
            self.second.patch(
                path, {"grades": {qid: {"score": 2}}}, format="json"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.teacher.patch(
                path, {"grades": {qid: {"score": 2, "feedback": "Good"}}}, format="json"
            ).status_code,
            200,
        )

    def test_publishing_freezes_questions_and_rejects_incomplete_test(self):
        r = self.post(
            "/deliveries",
            {"test_id": self.test.pk, "entry_mode": "name", "seb_required": False},
            self.teacher,
        )
        self.assertEqual(r.status_code, 201, r.data)
        d = Delivery.objects.get(pk=r.data["id"])
        self.test.questions[0]["prompt"] = "Edited draft"
        self.test.save()
        self.assertNotEqual(d.version.payload["questions"][0]["prompt"], "Edited draft")
        self.test.questions[0]["correct"] = []
        self.test.save()
        self.assertEqual(
            self.post(
                "/deliveries",
                {"test_id": self.test.pk, "entry_mode": "name"},
                self.teacher,
            ).status_code,
            400,
        )

    def test_schedules_and_accommodations(self):
        self.delivery.opens_at = timezone.now() + timedelta(hours=1)
        self.delivery.save()
        self.assertEqual(self.enter().status_code, 403)
        self.delivery.opens_at = None
        self.delivery.save()
        Allowance.objects.create(
            delivery=self.delivery, student=self.student, extra_minutes=15
        )
        a = self.attempt()
        obj = Attempt.objects.get(pk=a["id"])
        self.assertGreater(obj.deadline, timezone.now() + timedelta(minutes=59))

    def test_closed_delivery_blocks_new_starts_but_not_running_saves(self):
        a = self.attempt()
        self.delivery.closed = True
        self.delivery.save()
        self.assertEqual(
            self.post(f"/attempts/{a['id']}/save", {"revision": 0}).status_code, 200
        )
        self.client = APIClient()
        self.assertEqual(self.enter(mode="name").status_code, 403)

    def enable_seb(self):
        self.delivery.seb_required = True
        self.delivery.seb_settings, _ = seb.make_settings(self.delivery)
        self.delivery.config_key = seb.config_key(self.delivery.seb_settings)
        self.delivery.browser_keys = ["a" * 64]
        self.delivery.save()

    def proof(self):
        page = f"https://exam.example.com/take/{self.delivery.pk}"
        return {
            "url": page,
            "configKey": hashlib.sha256(
                (page + self.delivery.config_key).encode()
            ).hexdigest(),
            "browserExamKey": hashlib.sha256((page + "a" * 64).encode()).hexdigest(),
        }

    def test_seb_checks_config_and_client_keys_not_user_agent(self):
        self.enable_seb()
        self.client.credentials(HTTP_USER_AGENT="SEB")
        self.assertEqual(self.enter().status_code, 403)
        self.assertEqual(self.enter(seb=self.proof()).status_code, 201)

    def test_seb_wrong_origin_or_key_is_rejected(self):
        self.enable_seb()
        proof = self.proof()
        proof["url"] = "https://evil.example.com/"
        self.assertEqual(self.enter(seb=proof).status_code, 403)
        proof = self.proof()
        proof["browserExamKey"] = "a" * 64
        self.assertEqual(self.enter(seb=proof).status_code, 403)

    def test_failed_mid_exam_verification_blocks_and_preserves_answers(self):
        self.enable_seb()
        a = self.enter(seb=self.proof()).data
        r = self.post(
            f"/attempts/{a['id']}/save",
            {
                "revision": 0,
                "answers": {self.questions[0]["id"]: [0]},
                "seb": self.proof(),
            },
        )
        self.assertEqual(r.status_code, 200)
        r = self.post(f"/attempts/{a['id']}/save", {"revision": 1, "seb": {}})
        self.assertEqual(r.status_code, 403)
        obj = Attempt.objects.get(pk=a["id"])
        self.assertTrue(obj.blocked)
        self.assertEqual(obj.answers[self.questions[0]["id"]], [0])
        r = self.teacher.patch(
            f"/api/v1/attempts/{a['id']}/manage", {"unblock": True}, format="json"
        )
        self.assertEqual(r.status_code, 200)

    def test_config_format_and_canonical_key(self):
        self.enable_seb()
        body = gzip.decompress(seb.config_bytes(self.delivery))
        self.assertEqual(body[:4], b"plnd")
        values = plistlib.loads(gzip.decompress(body[4:]))
        self.assertIsInstance(values["examKeySalt"], bytes)
        values["examKeySalt"] = base64.b64encode(values["examKeySalt"]).decode()
        self.assertEqual(values, self.delivery.seb_settings)
        self.assertEqual(
            seb.config_key({"b": True, "a": {"z": 1, "a": "test"}}),
            hashlib.sha256(b'{"a":{"a":"test","z":1},"b":true}').hexdigest(),
        )

    def test_launch_token_expires_and_config_has_no_questions(self):
        self.enable_seb()
        r = self.post(f"/deliveries/{self.delivery.pk}/launch")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["seb_url"].startswith("sebs://"))
        url = r.data["config_url"].split("https://exam.example.com")[1]
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(b"Mercury", r.content)
        self.assertEqual(
            self.client.get(
                f"/api/v1/deliveries/{self.delivery.pk}/config?token=bad"
            ).status_code,
            403,
        )

    def test_all_objective_grading_rules_and_nonfinite_numbers(self):
        qs = [
            {"id": "multi", "type": "multiple_select", "points": 2, "correct": [0, 1]},
            {"id": "blank", "type": "blank", "points": 1, "accepted": ["Mercury"]},
            {
                "id": "number",
                "type": "numerical",
                "points": 3,
                "answer": "20",
                "tolerance": "0.2",
            },
        ]
        self.version.payload = {"questions": qs}
        self.version.save()
        a = Attempt(
            delivery=self.delivery,
            answers={"multi": [0], "blank": " mercury ", "number": "20.1"},
        )
        result = grade(a)
        self.assertEqual([v["score"] for v in result.values()], [0, 1, 3])
        a.answers["number"] = "NaN"
        self.assertEqual(grade(a)["number"]["score"], 0)

    def test_numerical_and_choice_validation(self):
        for q in [
            {
                "id": "a",
                "type": "numerical",
                "prompt": "?",
                "points": 1,
                "answer": "NaN",
            },
            {
                "id": "a",
                "type": "mcq",
                "prompt": "?",
                "points": 1,
                "options": ["a", "b"],
                "correct": [True],
            },
        ]:
            with self.assertRaises(Exception):
                validate_questions([q], True)

    def test_csv_export_is_private_and_formula_safe(self):
        a = self.enter(mode="name", first_name="=SUM(A1)", last_name="Chen").data
        self.assertEqual(
            self.client.get(
                f"/api/v1/deliveries/{self.delivery.pk}/export"
            ).status_code,
            403,
        )
        result = self.teacher.get(f"/api/v1/deliveries/{self.delivery.pk}/export")
        self.assertEqual(result.status_code, 200)
        self.assertIn("'=SUM(A1)", result.content.decode())

    def test_submitted_results_access_after_delivery_closes(self):
        a = self.attempt()
        self.post(f"/attempts/{a['id']}/submit", {"revision": 0})
        self.delivery.closed = True
        self.delivery.released = True
        self.delivery.show_answers = True
        self.delivery.save()
        self.client = APIClient()
        r = self.post(
            f"/deliveries/{self.delivery.pk}/results",
            {"username": self.student.username, "password": "StudentPass!"},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["id"], a["id"])
        self.assertNotIn("rubric", r.data["questions"][1])

    def test_submitted_recovery_does_not_require_seb_to_view_released_results(self):
        self.enable_seb()
        a = self.enter(seb=self.proof()).data
        self.post(f"/attempts/{a['id']}/submit", {"revision": 0, "seb": self.proof()})
        self.delivery.closed = True
        self.delivery.save()
        self.client = APIClient()
        r = self.post(
            f"/deliveries/{self.delivery.pk}/recover",
            {"recovery_code": recovery.code(Attempt.objects.get(pk=a["id"]))},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status"], "submitted")

    def test_malformed_json_and_roster_rows_return_validation_errors(self):
        r = self.teacher.post("/api/v1/tests", [], format="json")
        self.assertEqual(r.status_code, 400)
        r = self.post(f"/rosters/{self.roster.pk}", {"students": [42]}, self.teacher)
        self.assertEqual(r.status_code, 400)

    def test_test_copy_owns_its_images_after_original_sharing_is_revoked(self):
        import tempfile
        from django.core.files.base import ContentFile
        from .models import Media

        with tempfile.TemporaryDirectory() as directory, self.settings(
            MEDIA_ROOT=directory
        ):
            image = Media.objects.create(test=self.test)
            image.file.save("example.jpg", ContentFile(b"example image bytes"))
            self.test.questions[0]["image"] = f"/api/v1/media/{image.pk}"
            self.test.save()
            TestShare.objects.create(test=self.test, teacher=self.other, role="view")
            result = self.post(f"/tests/{self.test.pk}", {}, self.second)
            self.assertEqual(result.status_code, 201)
            copied = Test.objects.get(pk=result.data["id"])
            copied_url = copied.questions[0]["image"]
            self.assertNotEqual(copied_url, self.test.questions[0]["image"])
            TestShare.objects.filter(test=self.test, teacher=self.other).delete()
            response = self.second.get(copied_url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                b"".join(response.streaming_content), b"example image bytes"
            )
            self.assertEqual(
                self.second.get(f"/api/v1/media/{image.pk}").status_code, 403
            )

    def test_question_edit_cannot_reference_another_tests_private_image(self):
        import tempfile
        from django.core.files.base import ContentFile
        from .models import Media

        with tempfile.TemporaryDirectory() as directory, self.settings(
            MEDIA_ROOT=directory
        ):
            image = Media.objects.create(test=self.test)
            image.file.save("private.jpg", ContentFile(b"private image bytes"))
            other_test = Test.objects.create(
                owner=self.other, title="Other", questions=[]
            )
            questions = [dict(self.questions[0], image=f"/api/v1/media/{image.pk}")]
            response = self.second.patch(
                f"/api/v1/tests/{other_test.pk}",
                {"questions": questions},
                format="json",
            )
            self.assertEqual(response.status_code, 400)
