from . import recovery
from datetime import timedelta
import base64, copy, gzip, hashlib, json, plistlib
from datetime import datetime, timezone as dt_timezone
from pathlib import Path
from unittest.mock import patch
from django.core import signing
from django.test import TestCase, TransactionTestCase, override_settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.exceptions import ValidationError
from .tests import PlatformTests
from .models import Delivery, Attempt
from .seb_schema import normalize_options, SCHEMA, PROTECTED
from . import seb


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    PUBLIC_ORIGIN="https://exam.example.com",
)
class WebsiteSebTests(TestCase):
    setUp = PlatformTests.setUp
    post = PlatformTests.post
    enter = PlatformTests.enter
    attempt = PlatformTests.attempt
    proof = PlatformTests.proof

    def profile(self, mode="config", options=None):
        d = self.delivery
        d.seb_required = True
        d.seb_verification_mode = mode
        d.seb_options = normalize_options(options or {})
        d.seb_settings, _ = seb.make_settings(d, d.seb_options)
        d.config_key = seb.config_key(d.seb_settings)
        d.browser_keys = ["a" * 64] if mode == "strict" else []
        d.save()
        return d

    def update(self, body, client=None, revision=None):
        return (client or self.teacher).patch(
            "/api/v1/deliveries/" + str(self.delivery.pk),
            {
                **body,
                "seb_config_revision": (
                    self.delivery.seb_config_revision if revision is None else revision
                ),
            },
            format="json",
        )

    @override_settings(PUBLIC_ORIGIN="http://localhost:8080")
    def test_local_http_launch_uses_seb_instead_of_https_only_sebs(self):
        d = self.profile()
        response = self.post(f"/deliveries/{d.pk}/launch", {})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["seb_url"].startswith("seb://localhost:8080/"))
        self.assertTrue(response.data["config_url"].startswith("http://localhost:8080/"))

    def test_api_creates_automatic_delivery_ready_without_browser_keys(self):
        r = self.post(
            "/deliveries", {"test_id": self.test.pk, "entry_mode": "name"}, self.teacher
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["seb_verification_mode"], "config")
        self.assertTrue(r.data["ready"])
        self.assertEqual(r.data["browser_keys"], [])
        d = Delivery.objects.get(pk=r.data["id"])
        self.assertEqual(d.config_key, seb.config_key(d.seb_settings))

    def test_creation_with_advanced_overrides_and_web_rules(self):
        options = {
            "settings": {"allowSpellCheck": False},
            "advanced": {
                "allowSpellCheck": True,
                "logLevel": 4,
                "browserWindowShowURL": 2,
            },
            "allowed_urls": ["https://reference.example.com/*"],
            "blocked_urls": ["https://reference.example.com/answers/*"],
        }
        r = self.post(
            "/deliveries",
            {"test_id": self.test.pk, "entry_mode": "name", "seb_options": options},
            self.teacher,
        )
        self.assertEqual(r.status_code, 201, r.data)
        d = Delivery.objects.get(pk=r.data["id"])
        self.assertTrue(d.seb_settings["allowSpellCheck"])
        self.assertEqual(d.seb_settings["browserWindowShowURL"], 2)
        rules = d.seb_settings["URLFilterRules"]
        self.assertEqual(rules[0]["action"], 0)
        self.assertTrue(any(rule["expression"].endswith("/assets/*") for rule in rules))

    def test_automatic_entry_save_submit_and_recovery_ignore_browser_exam_key(self):
        d = self.profile()
        proof = self.proof()
        proof.pop("browserExamKey")
        a = self.enter(seb=proof).data
        self.assertNotIn("recovery_code", a)
        r = self.post(
            f"/attempts/{a['id']}/save",
            {
                "revision": 0,
                "answers": {self.questions[0]["id"]: [0]},
                "seb": {**proof, "browserExamKey": "wrong"},
            },
        )
        self.assertEqual(r.status_code, 200, r.data)
        code = recovery.code(Attempt.objects.get(pk=a["id"]))
        self.client = APIClient()
        r = self.post(
            f"/deliveries/{d.pk}/recover", {"recovery_code": code, "seb": proof}
        )
        self.assertEqual(r.status_code, 200, r.data)
        r = self.post(
            f"/attempts/{a['id']}/submit",
            {"revision": r.data["revision"], "seb": proof},
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["status"], "submitted")

    def test_missing_wrong_or_nonstring_config_proof_is_rejected(self):
        self.profile()
        for key in ("", "a" * 64, None, [], True):
            with self.subTest(key=key):
                self.assertEqual(
                    self.enter(seb={**self.proof(), "configKey": key}).status_code, 403
                )
        self.assertEqual(self.enter(seb=[]).status_code, 403)

    def test_changed_proof_during_automatic_attempt_blocks_and_keeps_saved_answers(
        self,
    ):
        self.profile()
        a = self.enter(seb=self.proof()).data
        self.post(
            f"/attempts/{a['id']}/save",
            {
                "revision": 0,
                "answers": {self.questions[0]["id"]: [0]},
                "seb": self.proof(),
            },
        )
        self.assertEqual(
            self.post(
                f"/attempts/{a['id']}/save", {"revision": 1, "seb": {}}
            ).status_code,
            403,
        )
        a = Attempt.objects.get(pk=a["id"])
        self.assertTrue(a.blocked)
        self.assertEqual(a.answers[self.questions[0]["id"]], [0])

    def test_strict_still_requires_both_proofs(self):
        self.profile("strict")
        proof = self.proof()
        proof.pop("browserExamKey")
        self.assertEqual(self.enter(seb=proof).status_code, 403)
        self.assertEqual(self.enter(seb=self.proof()).status_code, 201)

    def test_header_fallback_checks_request_url_not_document_url(self):
        d = self.profile("strict")
        path = f"/api/v1/deliveries/{d.pk}/verify"
        url = "https://exam.example.com" + path
        headers = {
            "HTTP_X_SAFEEXAMBROWSER_CONFIGKEYHASH": hashlib.sha256(
                (url + d.config_key).encode()
            ).hexdigest(),
            "HTTP_X_SAFEEXAMBROWSER_REQUESTHASH": hashlib.sha256(
                (url + "a" * 64).encode()
            ).hexdigest(),
        }
        r = self.client.post(
            path, {"seb": {"url": self.proof()["url"]}}, format="json", **headers
        )
        self.assertEqual(r.status_code, 200, r.data)
        headers["HTTP_X_SAFEEXAMBROWSER_CONFIGKEYHASH"] = self.proof()["configKey"]
        self.assertEqual(
            self.client.post(
                path, {"seb": {"url": self.proof()["url"]}}, format="json", **headers
            ).status_code,
            403,
        )

    def test_strict_readiness_and_key_registration(self):
        d = self.profile("strict")
        d.browser_keys = []
        d.save()
        self.assertFalse(self.client.get(f"/api/v1/deliveries/{d.pk}").data["ready"])
        self.assertEqual(self.post(f"/deliveries/{d.pk}/launch").status_code, 403)
        r = self.update({"browser_keys": ["a" * 64]})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["ready"])
        self.assertEqual(r.data["seb_config_revision"], 2)

    def test_key_updates_also_use_revision_conflict_protection(self):
        self.profile("strict")
        self.assertEqual(self.update({"browser_keys": ["b" * 64]}).status_code, 200)
        self.assertEqual(
            self.update({"browser_keys": ["c" * 64]}, revision=1).status_code, 409
        )

    def test_owner_schema_and_profile_privacy(self):
        self.profile()
        r = self.teacher.get("/api/v1/seb/settings-schema")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(len(r.data["settings"]), 40)
        self.assertEqual(
            self.client.get("/api/v1/seb/settings-schema").status_code, 403
        )
        for client in (self.client, self.second):
            data = client.get(f"/api/v1/deliveries/{self.delivery.pk}").data
            for key in (
                "seb_options",
                "seb_effective_settings",
                "seb_config_revision",
                "config_key",
                "browser_keys",
            ):
                self.assertNotIn(key, data)
        data = self.teacher.get(f"/api/v1/deliveries/{self.delivery.pk}").data
        self.assertEqual(
            data["seb_effective_settings"]["hashedQuitPassword"], "[managed by ExaTest]"
        )

    def test_only_owner_can_change_configuration(self):
        self.profile()
        self.assertEqual(self.update({"seb_options": {}}, self.second).status_code, 403)

    def test_profile_update_regenerates_key_and_invalidates_download_token(self):
        d = self.profile()
        old_key = d.config_key
        old_token = seb.launch_token(d)
        old_password = d.seb_settings["hashedQuitPassword"]
        r = self.update({"seb_options": {"advanced": {"enableZoomPage": False}}})
        self.assertEqual(r.status_code, 200, r.data)
        d.refresh_from_db()
        self.assertNotEqual(d.config_key, old_key)
        self.assertEqual(d.seb_config_revision, 2)
        self.assertEqual(d.seb_settings["hashedQuitPassword"], old_password)
        self.assertEqual(
            self.client.get(
                f"/api/v1/deliveries/{d.pk}/config?token={old_token}"
            ).status_code,
            403,
        )
        token = seb.launch_token(d)
        download = self.client.get(f"/api/v1/deliveries/{d.pk}/config?token={token}")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(
            self.enter(
                seb={
                    **self.proof(),
                    "configKey": hashlib.sha256(
                        (self.proof()["url"] + old_key).encode()
                    ).hexdigest(),
                }
            ).status_code,
            403,
        )

    def test_stale_or_missing_revision_never_changes_settings(self):
        self.profile()
        before = copy.deepcopy(self.delivery.seb_settings)
        self.assertEqual(
            self.update(
                {"seb_options": {"advanced": {"showTime": False}}}, revision=99
            ).status_code,
            409,
        )
        self.assertEqual(
            self.teacher.patch(
                f"/api/v1/deliveries/{self.delivery.pk}",
                {"seb_options": {}},
                format="json",
            ).status_code,
            409,
        )
        self.delivery.refresh_from_db()
        self.assertEqual(self.delivery.seb_settings, before)

    def test_strict_setting_changes_clear_old_browser_keys(self):
        self.profile("strict")
        r = self.update({"seb_options": {"advanced": {"enableZoomPage": False}}})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["ready"])
        self.assertEqual(r.data["browser_keys"], [])
        self.delivery.refresh_from_db()
        self.assertEqual(self.update({"browser_keys": ["b" * 64]}).status_code, 200)

    def test_noop_save_preserves_existing_file_key_and_revision(self):
        d = self.profile("strict")
        before = copy.deepcopy(d.seb_settings)
        key = d.config_key
        r = self.update(
            {"seb_options": d.seb_options, "seb_verification_mode": "strict"}
        )
        self.assertEqual(r.status_code, 200, r.data)
        d.refresh_from_db()
        self.assertEqual(d.seb_settings, before)
        self.assertEqual(d.config_key, key)
        self.assertEqual(d.seb_config_revision, 1)
        self.assertEqual(d.browser_keys, ["a" * 64])

    def test_mode_switch_regenerates_and_clears_keys(self):
        d = self.profile("strict")
        old = d.config_key
        r = self.update({"seb_verification_mode": "config"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["ready"])
        self.assertEqual(r.data["browser_keys"], [])
        d.refresh_from_db()
        self.assertNotEqual(d.config_key, old)
        r = self.update({"seb_verification_mode": "strict"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["ready"])

    def test_all_configuration_writes_freeze_after_first_attempt(self):
        d = self.profile()
        self.enter(seb=self.proof())
        before = copy.deepcopy(d.seb_settings)
        for body in (
            {"seb_options": {}},
            {"seb_verification_mode": "strict"},
            {"reset_quit_password": True},
            {"browser_keys": []},
        ):
            self.assertEqual(self.update(body).status_code, 400)
        r = self.update({"released": True})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["seb_locked"])
        d.refresh_from_db()
        self.assertEqual(d.seb_settings, before)

    def test_quit_password_reset_updates_both_hashes_and_revision(self):
        d = self.profile("strict")
        old = d.config_key
        r = self.update({"reset_quit_password": True})
        self.assertEqual(r.status_code, 200, r.data)
        digest = hashlib.sha256(r.data["quit_password"].encode()).hexdigest()
        d.refresh_from_db()
        self.assertEqual(d.seb_settings["hashedAdminPassword"], digest)
        self.assertEqual(d.seb_settings["hashedQuitPassword"], digest)
        self.assertNotEqual(d.config_key, old)
        self.assertEqual(d.browser_keys, [])

    def test_protected_unknown_and_invalid_types_are_rejected(self):
        for key in PROTECTED:
            with self.subTest(key=key), self.assertRaises(ValidationError):
                normalize_options({"advanced": {key: False}})
        for options in (
            [],
            None,
            {"unknown": {}},
            {"advanced": []},
            {"advanced": {"madeUpSetting": True}},
            {"settings": {"logLevel": 2}},
            {"advanced": {"showTime": 1}},
            {"advanced": {"allowedDisplaysMaxNumber": True}},
            {"advanced": {"browserWindowShowURL": True}},
            {"advanced": {"logLevel": 9}},
            {"advanced": {"mainBrowserWindowWidth": "101%"}},
        ):
            with self.subTest(options=options), self.assertRaises(ValidationError):
                normalize_options(options)

    def test_every_registered_setting_accepts_its_typed_default(self):
        for key, spec in SCHEMA.items():
            with self.subTest(key=key):
                self.assertEqual(
                    normalize_options({"advanced": {key: spec["default"]}})["advanced"][
                        key
                    ],
                    spec["default"],
                )

    def test_url_validation_protects_required_resources(self):
        for url in (
            "javascript:alert(1)",
            "file:///etc/passwd",
            "https://user:pass@example.com/",
            "https://example.com/#x",
            "https://example.com/\\evil",
            "https://example.com/\n",
        ):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                normalize_options({"allowed_urls": [url]})
        for url in (
            "https://exam.example.com/*",
            "https://*.example.com/*",
            "https://*/*",
        ):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                normalize_options({"blocked_urls": [url]})
        result = normalize_options(
            {
                "allowed_urls": [
                    "https://参考.example/学习/*",
                    "https://reference.example.com/*",
                    "https://reference.example.com/*",
                ]
            }
        )
        self.assertEqual(len(result["allowed_urls"]), 2)

    def test_invalid_creation_is_atomic(self):
        count = Delivery.objects.count()
        versions = self.test.versions.count()
        r = self.post(
            "/deliveries",
            {
                "test_id": self.test.pk,
                "entry_mode": "name",
                "seb_options": {"advanced": {"startURL": "https://evil.example/"}},
            },
            self.teacher,
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Delivery.objects.count(), count)
        self.assertEqual(self.test.versions.count(), versions)

    def test_changing_settings_and_registering_keys_in_same_request_is_rejected(self):
        self.profile("strict")
        r = self.update(
            {
                "seb_options": {"advanced": {"enableZoomPage": False}},
                "browser_keys": ["a" * 64],
            }
        )
        self.assertEqual(r.status_code, 400)

    def test_automatic_mode_rejects_manual_key_entry(self):
        self.profile()
        self.assertEqual(self.update({"browser_keys": ["a" * 64]}).status_code, 400)

    def test_invalid_modes_and_boolean_flags_are_rejected(self):
        self.profile()
        self.assertEqual(
            self.update({"seb_verification_mode": "fake"}).status_code, 400
        )
        self.assertEqual(self.update({"reset_quit_password": "false"}).status_code, 400)
        self.assertEqual(
            self.post(
                "/deliveries",
                {
                    "test_id": self.test.pk,
                    "entry_mode": "name",
                    "seb_required": "false",
                },
                self.teacher,
            ).status_code,
            400,
        )

    def test_website_changes_round_trip_to_native_plist_with_binary_salt(self):
        d = self.profile(
            options={
                "advanced": {
                    "browserWindowShowURL": 3,
                    "additionalResources": [
                        {"title": "Reference", "URL": "https://ref.example.com"}
                    ],
                }
            }
        )
        outer = gzip.decompress(seb.config_bytes(d))
        self.assertEqual(outer[:4], b"plnd")
        values = plistlib.loads(gzip.decompress(outer[4:]))
        self.assertIsInstance(values["examKeySalt"], bytes)
        self.assertIs(type(values["browserWindowShowURL"]), int)
        self.assertEqual(values["additionalResources"][0]["identifier"], "0")
        self.assertEqual(seb.config_key(values), d.config_key)

    def test_independent_seb_json_fixture_preserves_mixed_case_unicode_and_raw_strings(
        self,
    ):
        # Expected bytes are manually transcribed from the official SEB-JSON rules;
        # see the native serializer link in docs/SEB.md. They intentionally are not valid JSON.
        values = {
            "URLFilterRules": [
                {
                    "regex": False,
                    "expression": 'https://参考.example/"a"\\b',
                    "active": True,
                    "action": 1,
                }
            ],
            "showTime": True,
            "originatorVersion": "ignored",
            "allowQuit": False,
            "empty": {},
        }
        expected = '{"allowQuit":false,"showTime":true,"URLFilterRules":[{"action":1,"active":true,"expression":"https://参考.example/"a"\\b","regex":false}]}'
        self.assertEqual(seb.canonical_settings(values), expected)
        self.assertEqual(
            seb.config_key(values), hashlib.sha256(expected.encode("utf-8")).hexdigest()
        )

    def test_generated_profile_matches_official_windows_serializer(self):
        fixture = json.loads((Path(__file__).parent / "fixtures" / "seb_windows_reference.json").read_text())
        self.assertEqual(seb.canonical_settings(fixture["settings"]), fixture["canonical"])
        self.assertEqual(seb.config_key(fixture["settings"]), fixture["config_key"])
        binary = dict(fixture["settings"])
        binary["examKeySalt"] = base64.b64decode(binary["examKeySalt"])
        self.assertEqual(seb.config_key(binary), fixture["config_key"])

    def test_binary_dates_and_nested_dictionaries_canonicalize(self):
        values = {
            "z": [{"B": True, "a": 1}],
            "data": b"\x00\x01",
            "when": datetime(2026, 1, 1, tzinfo=dt_timezone.utc),
        }
        expected = (
            '{"data":"AAE=","when":"2026-01-01T00:00:00Z","z":[{"a":1,"B":true}]}'
        )
        self.assertEqual(seb.canonical_settings(values), expected)
        with self.assertRaises(ValueError):
            seb.canonical_settings({"Name": True, "name": False})
        with self.assertRaises(ValueError):
            seb.canonical_settings({"x": float("nan")})


class MigrationPreservationTests(TransactionTestCase):
    def test_existing_delivery_bytes_and_policy_are_preserved(self):
        old = ("exams", "0002_alter_teacher_username")
        executor = MigrationExecutor(connection)
        executor.migrate([old])
        try:
            apps = executor.loader.project_state([old]).apps
            teacher = apps.get_model("exams", "Teacher").objects.create(
                username="migration@example.com",
                email="migration@example.com",
                password="not-a-login",
            )
            test = apps.get_model("exams", "Test").objects.create(
                owner=teacher, title="Existing", questions=[]
            )
            version = apps.get_model("exams", "TestVersion").objects.create(
                test=test, number=1, payload={"questions": []}
            )
            previous = {
                "startURL": "https://old.example/exam",
                "examKeySalt": "AAE=",
                "hashedQuitPassword": "a" * 64,
            }
            delivery = apps.get_model("exams", "Delivery").objects.create(
                owner=teacher,
                version=version,
                title="Existing",
                seb_settings=previous,
                config_key="b" * 64,
                browser_keys=["c" * 64],
            )
            deadline = timezone.now() + timedelta(minutes=45)
            attempt = apps.get_model("exams", "Attempt").objects.create(
                delivery=delivery, first_name="Existing", last_name="Student",
                session_key="existing-session", recovery_hash="a" * 64,
                deadline=deadline, answers={"example": "Existing answer"},
                revision=2,
            )
            executor = MigrationExecutor(connection)
            latest = executor.loader.graph.leaf_nodes()
            executor.migrate(latest)
            new_apps = executor.loader.project_state(latest).apps
            result = new_apps.get_model("exams", "Delivery").objects.get(pk=delivery.pk)
            self.assertEqual(result.seb_verification_mode, "strict")
            self.assertEqual(result.seb_options, {})
            self.assertEqual(result.seb_config_revision, 1)
            self.assertEqual(result.seb_settings, previous)
            self.assertEqual(result.config_key, "b" * 64)
            self.assertEqual(result.browser_keys, ["c" * 64])
            self.assertEqual(result.start_mode, "independent")
            updated = new_apps.get_model("exams", "Attempt").objects.get(pk=attempt.pk)
            self.assertEqual(updated.deadline, deadline)
            self.assertEqual(updated.answers, {"example": "Existing answer"})
            self.assertEqual(updated.revision, 2)
            self.assertEqual(updated.control_revision, 0)
            self.assertEqual(updated.status, "running")
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
