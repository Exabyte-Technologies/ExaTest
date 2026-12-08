import hashlib
import io
import shutil
import wave
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from pypdf import PdfWriter
from rest_framework.test import APIClient
from rest_framework.exceptions import ValidationError

from . import coding
from .models import Attempt, AuthorAsset, CodeRun, ResponseAsset
from .test_question_system import examples
from . import tests as fixtures
from . import test_expanded_attempts as attempt_fixtures


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    PUBLIC_ORIGIN="https://exam.example.com",
)
class QuestionAssetTests(TransactionTestCase):
    def setUp(self):
        fixtures.PlatformTests.setUp(self)
        directory = self.enterContext(TemporaryDirectory(prefix="exatest-assets-test-"))
        self.enterContext(override_settings(MEDIA_ROOT=directory))

    post, enter, attempt = (
        fixtures.PlatformTests.post,
        fixtures.PlatformTests.enter,
        fixtures.PlatformTests.attempt,
    )

    def select_question(self, kind):
        q = examples()[kind][0]
        if kind == "file_upload":
            q["config"]["accepted_types"] = ["txt", "pdf"]
        self.version.payload["questions"] = [q]
        self.version.save()
        return q

    def upload_start(self, a, q, content=b"hello", name="answer.txt", source="upload"):
        response = self.post(
            f"/attempts/{a['id']}/uploads",
            {
                "question_id": q["id"],
                "name": name,
                "size": len(content),
                "source": source,
                "control_revision": a["control_revision"],
            },
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def part(self, upload, content, number=0, revision=0, client=None):
        return (client or self.client).post(
            f"/api/v1/uploads/{upload['id']}",
            {
                "part": number,
                "control_revision": revision,
                "sha256": hashlib.sha256(content).hexdigest(),
                "file": SimpleUploadedFile("part", content),
            },
            format="multipart",
        )

    def test_resumable_parts_are_idempotent_private_and_bound_to_the_attempt(self):
        q = self.select_question("file_upload")
        a = self.attempt()
        upload = self.upload_start(a, q)
        self.assertEqual(self.part(upload, b"hello").status_code, 200)
        self.assertEqual(self.part(upload, b"hello").status_code, 200)
        self.assertEqual(ResponseAsset.objects.get(pk=upload["id"]).received, 5)
        self.assertEqual(self.part(upload, b"other").status_code, 400)
        other = APIClient()
        self.assertEqual(self.part(upload, b"hello", client=other).status_code, 403)
        self.assertEqual(other.get(f"/api/v1/uploads/{upload['id']}").status_code, 403)
        completed = self.post(
            f"/uploads/{upload['id']}", {"action": "complete", "control_revision": 0}
        )
        self.assertEqual(completed.data["state"], "processing")
        call_command("process_media")
        completed = self.client.get(f"/api/v1/uploads/{upload['id']}")
        self.assertEqual(completed.data["state"], "ready")
        response = self.client.get(completed.data["url"], HTTP_RANGE="bytes=1-3")
        self.assertEqual(response.status_code, 206)
        self.assertEqual(b"".join(response.streaming_content), b"ell")
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))
        self.assertEqual(self.second.get(completed.data["url"]).status_code, 403)
        saved = self.post(
            f"/attempts/{a['id']}/save",
            {
                "revision": 0,
                "control_revision": 0,
                "answers": {q["id"]: {"kind": "file_upload", "files": [upload["id"]]}},
            },
        )
        self.assertEqual(saved.status_code, 200, saved.data)

    def test_trashed_attempt_loses_student_file_access_and_filenames_are_safe(self):
        q = self.select_question("file_upload")
        a = self.attempt()
        invalid = self.post(
            f"/attempts/{a['id']}/uploads",
            {
                "question_id": q["id"],
                "name": "unsafe\nname.txt",
                "source": "upload",
                "size": 5,
                "control_revision": 0,
            },
        )
        self.assertEqual(invalid.status_code, 400)
        upload = self.upload_start(a, q)
        self.part(upload, b"hello")
        self.post(
            f"/uploads/{upload['id']}", {"action": "complete", "control_revision": 0}
        )
        call_command("process_media")
        asset = ResponseAsset.objects.get(pk=upload["id"])
        path = f"/api/v1/response-assets/{asset.pk}/content"
        self.assertEqual(self.client.get(path).status_code, 200)
        Attempt.all_objects.filter(pk=a["id"]).update(deleted_at=timezone.now())
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(
            self.client.get(f"/api/v1/uploads/{asset.pk}").status_code, 403
        )
        self.assertEqual(self.teacher.get(path).status_code, 200)

    def test_upload_start_retry_is_idempotent_and_bound_to_its_original_response(self):
        from uuid import uuid4

        q = self.select_question("file_upload")
        a = self.attempt()
        identity = str(uuid4())
        body = {
            "upload_id": identity,
            "question_id": q["id"],
            "name": "work.txt",
            "source": "upload",
            "size": 5,
            "control_revision": 0,
        }
        path = f"/attempts/{a['id']}/uploads"
        started = self.post(path, body)
        self.assertEqual(started.status_code, 201, started.data)
        repeated = self.post(path, body)
        self.assertEqual(repeated.status_code, 200, repeated.data)
        self.assertEqual(started.data["id"], repeated.data["id"])
        self.assertEqual(ResponseAsset.objects.count(), 1)
        self.assertEqual(
            self.post(path, {**body, "name": "different.txt"}).status_code, 400
        )
        other = APIClient()
        entered = self.post(
            f"/deliveries/{self.delivery.pk}/enter",
            {"mode": "name", "first_name": "Other", "last_name": "Student"},
            other,
        )
        cross = self.post(f"/attempts/{entered.data['id']}/uploads", body, other)
        self.assertEqual(cross.status_code, 400)
        self.assertEqual(ResponseAsset.objects.count(), 1)

    def test_other_attempt_and_unknown_attachments_cannot_be_bound(self):
        q = self.select_question("file_upload")
        a = self.attempt()
        upload = self.upload_start(a, q)
        self.part(upload, b"hello")
        self.post(
            f"/uploads/{upload['id']}", {"action": "complete", "control_revision": 0}
        )
        other = APIClient()
        entered = self.post(
            f"/deliveries/{self.delivery.pk}/enter",
            {"mode": "name", "first_name": "Other", "last_name": "Student"},
            other,
        ).data
        response = self.post(
            f"/attempts/{entered['id']}/save",
            {
                "revision": 0,
                "control_revision": 0,
                "answers": {q["id"]: {"kind": "file_upload", "files": [upload["id"]]}},
            },
            other,
        )
        self.assertEqual(response.status_code, 400)

    def test_pause_deadline_revision_and_storage_limits_reject_new_bytes(self):
        q = self.select_question("file_upload")
        a = self.attempt()
        upload = self.upload_start(a, q)
        Attempt.objects.filter(pk=a["id"]).update(
            individually_paused=True, paused_at=timezone.now()
        )
        self.assertEqual(self.part(upload, b"hello").status_code, 403)
        Attempt.objects.filter(pk=a["id"]).update(
            individually_paused=False, paused_at=None, control_revision=1
        )
        self.assertEqual(self.part(upload, b"hello").status_code, 400)
        Attempt.objects.filter(pk=a["id"]).update(
            deadline=timezone.now() - timezone.timedelta(seconds=1)
        )
        self.assertEqual(self.part(upload, b"hello", revision=1).status_code, 403)
        self.assertEqual(ResponseAsset.objects.get(pk=upload["id"]).received, 0)
        Attempt.objects.filter(pk=a["id"]).update(
            deadline=timezone.now() + timezone.timedelta(minutes=1)
        )
        with override_settings(ATTEMPT_ASSET_LIMIT=4):
            self.assertEqual(self.part(upload, b"hello", revision=1).status_code, 400)

    def test_bad_file_content_and_incomplete_uploads_never_become_ready(self):
        q = self.select_question("file_upload")
        a = self.attempt()
        upload = self.upload_start(a, q, name="answer.pdf")
        self.part(upload, b"hello")
        response = self.post(
            f"/uploads/{upload['id']}", {"action": "complete", "control_revision": 0}
        )
        self.assertEqual(response.data["state"], "processing")
        call_command("process_media")
        response = self.client.get(f"/api/v1/uploads/{upload['id']}")
        self.assertEqual(response.data["state"], "failed")
        self.assertEqual(self.client.get(response.data["url"]).status_code, 403)
        saved = self.post(
            f"/attempts/{a['id']}/save",
            {
                "revision": 0,
                "control_revision": 0,
                "answers": {q["id"]: {"kind": "file_upload", "files": [upload["id"]]}},
            },
        )
        self.assertEqual(saved.status_code, 400)
        upload = self.upload_start(a, q)
        self.part(upload, b"he")
        self.assertEqual(
            self.post(
                f"/uploads/{upload['id']}",
                {"action": "complete", "control_revision": 0},
            ).status_code,
            400,
        )

    def test_pdf_reference_copy_keeps_private_ownership_and_supports_ranges(self):
        buffer = io.BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.write(buffer)
        uploaded = self.teacher.post(
            f"/api/v1/tests/{self.test.pk}/references",
            {"file": SimpleUploadedFile("reference.pdf", buffer.getvalue())},
            format="multipart",
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.data)
        url = uploaded.data["url"]
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.second.get(url).status_code, 403)
        self.assertEqual(self.teacher.get(url, HTTP_RANGE="bytes=0-4").status_code, 206)
        self.questions[1]["reference_pdf"] = url
        self.test.questions = self.questions
        self.test.save()
        copied = self.teacher.post(f"/api/v1/tests/{self.test.pk}", {}, format="json")
        self.assertEqual(copied.status_code, 201, copied.data)
        clone = copied.data["questions"][1]["reference_pdf"]
        self.assertNotEqual(clone, url)
        self.assertEqual(AuthorAsset.objects.count(), 2)

    @skipUnless(shutil.which("pdftoppm"), "Requires the compatible PDF renderer")
    def test_reference_page_previews_are_rendered_and_protected(self):
        buffer = io.BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.write(buffer)
        uploaded = self.teacher.post(
            f"/api/v1/tests/{self.test.pk}/references",
            {"file": SimpleUploadedFile("reference.pdf", buffer.getvalue())},
            format="multipart",
        ).data
        call_command("process_media")
        info = self.teacher.get(uploaded["url"] + "/info")
        self.assertEqual(info.data["preview_state"], "ready", info.data)
        self.assertEqual(info.data["preview_pages"], 1)
        page = self.teacher.get(uploaded["url"] + "/pages/1")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page["Content-Type"], "image/jpeg")
        self.assertEqual(self.client.get(uploaded["url"] + "/pages/1").status_code, 403)

    def test_reports_render_all_new_types_and_rich_annotation_targets(self):
        from .reporting import report_html
        from .views import attempt_data

        self.attempt()
        a = Attempt.objects.get()
        for kind, (q, answer) in examples().items():
            with self.subTest(kind=kind):
                a.delivery.version.payload["questions"] = [q]
                a.answers = {q["id"]: answer}
                a.annotations = {}
                if kind == "dropdown":
                    item = q["config"]["options"][0]
                    a.annotations = {
                        q["id"]: {
                            "highlights": [
                                {
                                    "id": "sample",
                                    "target": "item:" + item["id"],
                                    "start": 0,
                                    "end": 3,
                                    "color": "yellow",
                                }
                            ]
                        }
                    }
                if kind in ("file_upload", "audio", "video"):
                    a.answers[q["id"]]["files"] = []
                data = attempt_data(a, private=True)
                html = report_html(data, "report")
                self.assertIn(q["prompt"], html)
                self.assertNotIn("<script>", html)
                self.assertNotIn("{'kind':", html)

    @skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"),
        "Requires local media processing binaries",
    )
    def test_real_audio_decoding_generates_private_playback(self):
        q = self.select_question("audio")
        a = self.attempt()
        data = io.BytesIO()
        with wave.open(data, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(8000)
            wav.writeframes(b"\0\0" * 8000)
        blob = data.getvalue()
        upload = self.upload_start(a, q, blob, "response.wav", "recording")
        self.part(upload, blob)
        response = self.post(
            f"/uploads/{upload['id']}", {"action": "complete", "control_revision": 0}
        )
        self.assertEqual(response.data["state"], "processing")
        call_command("process_media")
        asset = ResponseAsset.objects.get(pk=upload["id"])
        self.assertEqual(asset.state, "ready", asset.error)
        self.assertTrue(asset.playback)
        self.assertGreater(asset.duration, 0.9)

    def test_checkpoint_seals_only_acknowledged_recording_and_recovers_same_asset(self):
        command = attempt_fixtures.ExpandedAttemptsTests.command.__get__(self)
        q = self.select_question("audio")
        a = self.attempt()
        upload = self.upload_start(a, q, b"acknowledged", "response.webm", "recording")
        self.part(upload, b"acknowledged")
        self.assertEqual(command(a, "save_later").status_code, 200)
        obj = Attempt.objects.get(pk=a["id"])
        result = self.post(
            f"/attempts/{a['id']}/checkpoint",
            {"revision": 0, "control_revision": obj.control_revision},
        )
        self.assertEqual(result.status_code, 200, result.data)
        obj.refresh_from_db()
        asset = ResponseAsset.objects.get(pk=upload["id"])
        self.assertEqual(obj.status, "saved")
        self.assertEqual(asset.state, "processing")
        self.assertEqual(asset.file.read(), b"acknowledged")
        self.assertEqual(obj.answers[q["id"]]["files"], [str(asset.pk)])
        self.assertEqual(
            self.part(
                upload, b"late", number=1, revision=obj.control_revision
            ).status_code,
            403,
        )
        self.assertEqual(command(a, "release_saved").status_code, 200)
        resumed = self.post(f"/attempts/{a['id']}/resume")
        self.assertEqual(resumed.status_code, 200, resumed.data)
        self.assertEqual(resumed.data["answers"][q["id"]]["files"], [str(asset.pk)])

    def test_bound_failed_recording_does_not_block_unrelated_autosaves_or_count_complete(
        self,
    ):
        q = self.select_question("audio")
        a = self.attempt()
        asset = ResponseAsset.objects.create(
            attempt_id=a["id"],
            question_id=q["id"],
            kind="audio",
            source="recording",
            state="processing",
            byte_limit=1000,
            received=10,
            name="work.webm",
        )
        answer = {q["id"]: {"kind": "audio", "files": [str(asset.pk)]}}
        saved = self.post(
            f"/attempts/{a['id']}/save",
            {"revision": 0, "control_revision": 0, "answers": answer},
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        ResponseAsset.objects.filter(pk=asset.pk).update(
            state="failed", error="Incomplete recording"
        )
        saved = self.post(
            f"/attempts/{a['id']}/save",
            {
                "revision": saved.data["revision"],
                "control_revision": 0,
                "answers": answer,
                "flags": [q["id"]],
            },
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        from .views import completed_attempt_count

        self.assertEqual(
            completed_attempt_count(
                Attempt.objects.select_related("delivery__version").get(pk=a["id"])
            ),
            0,
        )

    def test_expired_code_job_cannot_be_resurrected_by_a_late_worker_result(self):
        from uuid import uuid4

        job = CodeRun.objects.create(
            teacher=self.owner,
            question_id=uuid4(),
            source="print(42)",
            source_hash="test",
            language={"id": 71, "name": "Python", "version": "3.8.1"},
        )

        def delayed(run):
            CodeRun.objects.filter(pk=run.pk).update(
                state="failed", result={"detail": "Expired"}
            )
            return {"state": "finished", "stdout": "late"}

        with patch(
            "exams.management.commands.process_code_runs.process_run",
            side_effect=delayed,
        ):
            call_command("process_code_runs")
        job.refresh_from_db()
        self.assertEqual(job.state, "failed")
        self.assertNotIn("stdout", job.result)

    def test_nested_option_image_copy_and_private_rubric_asset_access(self):
        from .models import Media
        from django.core.files.base import ContentFile
        from PIL import Image

        image = io.BytesIO()
        Image.new("RGB", (12, 12), "white").save(image, "JPEG")
        visible = Media(test=self.test)
        visible.file.save("visible.jpg", ContentFile(image.getvalue()))
        hidden = Media(test=self.test)
        hidden.file.save("hidden.jpg", ContentFile(image.getvalue()))
        q = self.select_question("dropdown")
        q["config"]["options"][0].update(
            image=f"/api/v1/media/{visible.pk}", alt="Visible diagram"
        )
        q["rubric"] = f"/api/v1/media/{hidden.pk}"
        self.version.payload["questions"] = [q]
        self.version.save()
        self.test.questions = [q]
        self.test.save()
        self.attempt()
        self.assertEqual(
            self.client.get(f"/api/v1/media/{visible.pk}").status_code, 200
        )
        self.assertEqual(self.client.get(f"/api/v1/media/{hidden.pk}").status_code, 403)
        clone = self.teacher.post(f"/api/v1/tests/{self.test.pk}", {}, format="json")
        self.assertEqual(clone.status_code, 201, clone.data)
        copied = clone.data["questions"][0]["config"]["options"][0]["image"]
        self.assertNotEqual(copied, q["config"]["options"][0]["image"])
        self.assertEqual(self.second.get(copied).status_code, 403)

    def test_required_seb_capabilities_derive_from_snapshot_and_keep_private_keys_out(
        self,
    ):
        from . import seb
        from .question_system import requirements, public_question

        questions = [
            examples()[kind][0] for kind in ("audio", "video", "file_upload", "coding")
        ]
        self.version.payload["questions"] = questions
        self.version.save()
        self.delivery.version = self.version
        profile, _ = seb.make_settings(
            self.delivery,
            {"settings": {}, "advanced": {}, "blocked_urls": [], "allowed_urls": []},
        )
        self.assertTrue(profile["allowAudioCapture"])
        self.assertTrue(profile["allowVideoCapture"])
        self.assertTrue(profile["allowUploads"])
        self.assertFalse(profile["allowDownloads"])
        self.assertTrue(
            any(
                "code-editor.html" in rule["expression"]
                for rule in profile["URLFilterRules"]
            )
        )
        req = requirements(questions)
        self.assertTrue(req["microphone_required"])
        self.assertFalse(req["camera_required"])
        self.assertTrue(req["coding"])
        for item in questions:
            self.assertNotIn("key", public_question(item))

    @skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"),
        "FFmpeg is required for actual video processing",
    )
    def test_real_video_is_normalized_and_playback_is_private(self):
        q = self.select_question("video")
        a = self.attempt()
        with TemporaryDirectory(prefix="exatest-video-") as temporary:
            output = Path(temporary) / "sample.mp4"
            subprocess.run(
                [
                    shutil.which("ffmpeg"),
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=blue:s=160x120:r=12:d=1",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    str(output),
                ],
                check=True,
                timeout=20,
            )
            blob = output.read_bytes()
        upload = self.upload_start(a, q, blob, "response.mp4", "recording")
        self.assertEqual(self.part(upload, blob).status_code, 200)
        self.post(
            f"/uploads/{upload['id']}", {"action": "complete", "control_revision": 0}
        )
        call_command("process_media")
        asset = ResponseAsset.objects.get(pk=upload["id"])
        self.assertEqual(asset.state, "ready", asset.error)
        self.assertTrue(asset.playback)
        self.assertEqual(
            APIClient()
            .get(f"/api/v1/response-assets/{asset.pk}/content?playback=1")
            .status_code,
            403,
        )
        response = self.client.get(
            f"/api/v1/response-assets/{asset.pk}/content?playback=1",
            HTTP_RANGE="bytes=0-15",
        )
        self.assertEqual(response.status_code, 206)
        self.assertEqual(len(b"".join(response.streaming_content)), 16)

    @skipUnless(
        shutil.which("pdftoppm"),
        "Poppler is required for actual compatible PDF previews",
    )
    def test_response_pdf_preview_is_generated_and_protected(self):
        q = self.select_question("file_upload")
        a = self.attempt()
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        stream = io.BytesIO()
        writer.write(stream)
        blob = stream.getvalue()
        upload = self.upload_start(a, q, blob, "work.pdf")
        self.part(upload, blob)
        result = self.post(
            f"/uploads/{upload['id']}", {"action": "complete", "control_revision": 0}
        )
        self.assertEqual(result.data["state"], "processing")
        call_command("process_media")
        path = f"/api/v1/response-assets/{upload['id']}/content"
        self.assertEqual(self.client.get(path + "/info").data["preview_state"], "ready")
        call_command("process_media")
        self.assertEqual(self.client.get(path + "/info").data["preview_state"], "ready")
        self.assertEqual(self.client.get(path + "/pages/1").status_code, 200)
        self.assertEqual(APIClient().get(path + "/pages/1").status_code, 403)
        self.assertEqual(
            self.client.get(path, HTTP_RANGE="bytes=" + "9" * 5000 + "-").status_code,
            416,
        )

    def test_multipart_seb_proof_is_verified_and_cancelled_upload_cannot_be_sealed(
        self,
    ):
        from . import seb

        q = self.select_question("file_upload")
        self.delivery.seb_required = True
        self.delivery.seb_verification_mode = "config"
        self.delivery.seb_settings, _ = seb.make_settings(self.delivery, {})
        self.delivery.config_key = seb.config_key(self.delivery.seb_settings)
        self.delivery.save()
        self.proof = fixtures.PlatformTests.proof.__get__(self)
        entered = self.enter(seb=self.proof())
        self.assertEqual(entered.status_code, 201, entered.data)
        a = entered.data
        started = self.post(
            f"/attempts/{a['id']}/uploads",
            {
                "question_id": q["id"],
                "name": "answer.txt",
                "source": "upload",
                "size": 5,
                "control_revision": 0,
                "seb": self.proof(),
            },
        )
        self.assertEqual(started.status_code, 201, started.data)
        upload = started.data
        data = {
            "part": 0,
            "control_revision": 0,
            "sha256": hashlib.sha256(b"hello").hexdigest(),
            "seb": json.dumps(self.proof()),
            "file": SimpleUploadedFile("part", b"hello"),
        }
        response = self.client.post(
            f"/api/v1/uploads/{upload['id']}", data, format="multipart"
        )
        self.assertEqual(response.status_code, 200, response.data)
        bad = {**data, "seb": "{}", "file": SimpleUploadedFile("part", b"hello")}
        self.assertEqual(
            self.client.post(
                f"/api/v1/uploads/{upload['id']}", bad, format="multipart"
            ).status_code,
            403,
        )
        cancelled = self.client.delete(
            f"/api/v1/uploads/{upload['id']}",
            {"control_revision": 0, "seb": self.proof()},
            format="json",
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.assertEqual(
            self.post(
                f"/uploads/{upload['id']}",
                {"action": "complete", "control_revision": 0, "seb": self.proof()},
            ).status_code,
            400,
        )


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    PUBLIC_ORIGIN="https://exam.example.com",
)
class CodingEndpointTests(TestCase):
    setUp, post, enter, attempt = (
        fixtures.PlatformTests.setUp,
        fixtures.PlatformTests.post,
        fixtures.PlatformTests.enter,
        fixtures.PlatformTests.attempt,
    )

    def coding_question(self):
        q = examples()["coding"][0]
        self.version.payload["questions"] = [q]
        self.version.save()
        return q

    def test_missing_runner_catalog_returns_a_readable_message(self):
        with override_settings(CODE_RUNNER_URL=""):
            response = self.teacher.get("/api/v1/coding/languages")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["ready"])
        self.assertEqual(
            response.data["detail"], "The installation's code runner is not configured."
        )

    def test_managed_credentials_can_appear_after_core_startup(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "token"
            with override_settings(
                CODE_RUNNER_ENABLED=True,
                CODE_RUNNER_URL="http://runner.test:2358",
                CODE_RUNNER_TOKEN="",
                CODE_RUNNER_TOKEN_FILE=str(file),
            ), patch("exams.coding.urlopen") as opened:
                waiting = self.teacher.get("/api/v1/coding/languages")
                self.assertFalse(waiting.data["ready"])
                opened.assert_not_called()
                file.write_text("managed-late-token\n")
                opened.return_value.__enter__.return_value.read.return_value = b"[]"
                available = self.teacher.get("/api/v1/coding/languages")
                self.assertTrue(available.data["ready"])
                self.assertEqual(
                    opened.call_args.args[0].get_header("X-auth-token"),
                    "managed-late-token",
                )

    @override_settings(CODE_RUNNER_ENABLED=False)
    def test_disabled_execution_keeps_editor_catalog_and_delivery_publishing_offline(
        self,
    ):
        q = self.coding_question()
        self.test.questions = [q]
        self.test.save()
        with patch(
            "exams.coding.urlopen",
            side_effect=AssertionError("Runner must not be contacted"),
        ):
            catalog = self.teacher.get("/api/v1/coding/languages")
            self.assertFalse(catalog.data["ready"])
            self.assertFalse(catalog.data["execution_enabled"])
            self.assertGreater(len(catalog.data["languages"]), 20)
            self.assertTrue(
                any(
                    language["name"] == "Python"
                    for language in catalog.data["languages"]
                )
            )
            response = self.post(
                "/deliveries",
                {
                    "test_id": self.test.pk,
                    "title": "Offline coding",
                    "entry_mode": "name",
                    "seb_required": False,
                },
                self.teacher,
            )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(
            self.client.get("/api/v1/session").data["code_execution_enabled"]
        )

    @override_settings(CODE_RUNNER_ENABLED=False)
    def test_disabled_runs_are_rejected_but_source_submits_and_can_be_marked(self):
        q = self.coding_question()
        a = self.attempt()
        with patch(
            "exams.coding.urlopen",
            side_effect=AssertionError("Runner must not be contacted"),
        ):
            for path, client, data in [
                (
                    f"/attempts/{a['id']}/code-runs",
                    self.client,
                    {
                        "question_id": q["id"],
                        "source": "print(42)",
                        "control_revision": 0,
                    },
                ),
                (
                    f"/tests/{self.test.pk}/code-runs",
                    self.teacher,
                    {"question": q, "source": "print(42)"},
                ),
            ]:
                response = self.post(path, data, client)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn("disabled", str(response.data))
            self.assertFalse(CodeRun.objects.exists())
            source = {q["id"]: {"kind": "coding", "source": "print(42)"}}
            saved = self.post(
                f"/attempts/{a['id']}/save",
                {"revision": a["revision"], "control_revision": 0, "answers": source},
            )
            self.assertEqual(saved.status_code, 200, saved.data)
            submitted = self.post(
                f"/attempts/{a['id']}/submit",
                {
                    "revision": saved.data["revision"],
                    "control_revision": 0,
                    "answers": source,
                },
            )
            self.assertEqual(submitted.status_code, 200, submitted.data)
            marked = self.teacher.patch(
                f"/api/v1/attempts/{a['id']}/manage",
                {
                    "grades": {
                        q["id"]: {
                            "score": q["points"],
                            "feedback": "Teacher reviewed source",
                        }
                    }
                },
                format="json",
            )
            self.assertEqual(marked.status_code, 200, marked.data)
            self.assertEqual(Attempt.objects.get(pk=a["id"]).answers, source)

    @override_settings(CODE_RUNNER_ENABLED=False)
    def test_disabled_worker_and_status_cannot_execute_or_reveal_stale_output(self):
        q = self.coding_question()
        run = CodeRun.objects.create(
            teacher=self.owner,
            question_id=q["id"],
            language=q["config"]["language"],
            source="print(42)",
            source_hash="a" * 64,
            state="queued",
            result={"stdout": "old output"},
        )
        with patch(
            "exams.coding.urlopen",
            side_effect=AssertionError("Runner must not be contacted"),
        ):
            call_command("process_code_runs", "--loop", stdout=io.StringIO())
            with self.assertRaisesMessage(ValidationError, "disabled"):
                coding.process_run(run)
        run.refresh_from_db()
        self.assertEqual(run.state, "queued")
        response = self.teacher.get(f"/api/v1/code-runs/{run.pk}")
        self.assertEqual(response.data["state"], "disabled")
        self.assertNotIn("stdout", response.data)

    def test_runs_require_active_attempt_and_owner_and_output_is_hidden_on_pause(self):
        q = self.coding_question()
        a = self.attempt()
        with patch(
            "exams.coding.language_catalog", return_value=[q["config"]["language"]]
        ):
            started = self.post(
                f"/attempts/{a['id']}/code-runs",
                {
                    "question_id": q["id"],
                    "source": "print(42)",
                    "stdin": "",
                    "control_revision": 0,
                },
            )
        self.assertEqual(started.status_code, 202, started.data)
        run = CodeRun.objects.get(pk=started.data["id"])
        self.assertEqual(run.source, "print(42)")
        self.assertEqual(
            APIClient().get(f"/api/v1/code-runs/{run.pk}").status_code, 403
        )
        run.state, run.result = "finished", {"stdout": "42"}
        run.save()
        Attempt.objects.filter(pk=a["id"]).update(
            individually_paused=True, paused_at=timezone.now(), control_revision=1
        )
        result = self.client.get(f"/api/v1/code-runs/{run.pk}")
        self.assertEqual(result.data["state"], "invalidated")
        self.assertNotIn("stdout", result.data)
        self.assertEqual(
            self.post(
                f"/attempts/{a['id']}/code-runs",
                {"question_id": q["id"], "source": "print(42)", "control_revision": 1},
            ).status_code,
            403,
        )

    def test_adapter_only_sends_bounded_network_disabled_jobs_to_isolated_service(self):
        q = self.coding_question()
        a = self.attempt()
        job = CodeRun.objects.create(
            attempt_id=a["id"],
            question_id=q["id"],
            control_revision=0,
            source="print(42)",
            source_hash="test",
            language=q["config"]["language"],
        )
        responses = [
            {"token": "12345678-1234-1234-1234-123456789012"},
            {
                "status": {"id": 3, "description": "Accepted"},
                "stdout": "NDIK\n",
                "stderr": None,
                "compile_output": None,
            },
        ]
        with patch(
            "exams.coding.language_catalog", return_value=[q["config"]["language"]]
        ), patch("exams.coding.runner_request", side_effect=responses) as runner:
            result = coding.process_run(job)
        self.assertEqual(result["stdout"], "42\n")
        payload = runner.call_args_list[0].args[1]
        self.assertFalse(payload["enable_network"])
        self.assertEqual(payload["cpu_time_limit"], 3)
        self.assertEqual(payload["wall_time_limit"], 10)
        self.assertNotIn("callback_url", payload)
        self.assertNotIn("compiler_options", payload)

    def test_missing_runner_does_not_discard_source_or_pretend_run_succeeded(self):
        q = self.coding_question()
        a = self.attempt()
        with override_settings(CODE_RUNNER_URL=""):
            response = self.post(
                f"/attempts/{a['id']}/code-runs",
                {"question_id": q["id"], "source": "print(42)", "control_revision": 0},
            )
        self.assertEqual(response.status_code, 400)
        saved = self.post(
            f"/attempts/{a['id']}/save",
            {
                "revision": 0,
                "control_revision": 0,
                "answers": {q["id"]: {"kind": "coding", "source": "print(42)"}},
            },
        )
        self.assertEqual(saved.status_code, 200, saved.data)
