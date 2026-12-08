from pathlib import Path
from tempfile import TemporaryDirectory
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase
from config.runner_credentials import runner_token


class RunnerCredentialTests(SimpleTestCase):
    def test_explicit_external_token_takes_precedence(self):
        self.assertEqual(
            runner_token(
                {
                    "CODE_RUNNER_TOKEN": "external-token",
                    "CODE_RUNNER_TOKEN_FILE": "/absent",
                }
            ),
            "external-token",
        )

    def test_unconfigured_host_development_remains_supported(self):
        self.assertEqual(runner_token({}), "")

    def test_managed_file_is_read_and_trimmed(self):
        with TemporaryDirectory() as root:
            file = Path(root) / "token"
            file.write_text("managed-token\n")
            self.assertEqual(
                runner_token(
                    {"CODE_RUNNER_TOKEN": "", "CODE_RUNNER_TOKEN_FILE": str(file)}
                ),
                "managed-token",
            )

    def test_bad_file_fails_without_exposing_credentials(self):
        with TemporaryDirectory() as root:
            file = Path(root) / "token"
            for content in ["", "SECRET\rHEADER", "PRIVATE\x00VALUE", "a" * 4097]:
                file.write_text(content)
                with self.assertRaises(ImproperlyConfigured) as error:
                    runner_token({"CODE_RUNNER_TOKEN_FILE": str(file)})
                self.assertNotIn(content or "sentinel", str(error.exception))
            file.unlink()
            with self.assertRaises(ImproperlyConfigured):
                runner_token({"CODE_RUNNER_TOKEN_FILE": str(file)})
