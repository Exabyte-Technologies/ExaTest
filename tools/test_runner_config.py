#!/usr/bin/env python3
"""Exercise automatic runner credentials without Docker or an installation database."""
import importlib.util
import io
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "runner_initializer", ROOT / "deploy/runner/init.py"
)
initializer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(initializer)


class ManagedRunnerConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="exatest-runner-config-")
        self.addCleanup(self.directory.cleanup)
        self.config = Path(self.directory.name) / "config"
        self.client = Path(self.directory.name) / "client"

    def initialize(self, workers=1):
        output = io.StringIO()
        with redirect_stdout(output):
            initializer.initialize_managed(self.config, self.client, workers)
        return output.getvalue()

    def test_generated_credentials_are_consistent_private_and_not_logged(self):
        output = self.initialize()
        token = (self.client / "token").read_text().strip()
        config = (self.config / "judge0.conf").read_text()
        self.assertIn('AUTHN_TOKEN="' + token + '"', config)
        self.assertIn('POSTGRES_HOST="runner-db"', config)
        self.assertIn('REDIS_HOST="runner-redis"', config)
        self.assertIn('COUNT="1"', config)
        self.assertIn('ENABLE_NETWORK="false"', config)
        self.assertNotIn(token, output)
        self.assertEqual(
            (self.config / "credentials.json").stat().st_mode & 0o777, 0o600
        )
        self.assertEqual((self.client / "token").stat().st_mode & 0o777, 0o444)
        password = (self.config / "database-password").read_text().strip()
        self.assertIn('POSTGRES_PASSWORD="' + password + '"', config)
        redis = (self.config / "redis-password").read_text().strip()
        self.assertIn(
            'requirepass "' + redis + '"', (self.config / "redis.conf").read_text()
        )

    def test_restart_preserves_credentials_and_updates_concurrency(self):
        self.initialize()
        before = {
            name: (self.config / name).read_bytes()
            for name in ["credentials.json", "database-password", "redis-password"]
        }
        token = (self.client / "token").read_bytes()
        self.initialize(workers=2)
        self.assertEqual(token, (self.client / "token").read_bytes())
        for name, content in before.items():
            self.assertEqual(content, (self.config / name).read_bytes())
        self.assertIn('COUNT="2"', (self.config / "judge0.conf").read_text())

    def test_partial_initialization_repairs_derived_files_without_rotating_passwords(
        self,
    ):
        self.initialize()
        password = (self.config / "database-password").read_text()
        (self.config / "judge0.conf").unlink()
        (self.client / "token").unlink()
        self.initialize()
        self.assertEqual(password, (self.config / "database-password").read_text())
        self.assertTrue((self.client / "token").read_text().strip())

    def test_lost_or_corrupt_state_fails_without_overwriting_database_password(self):
        self.initialize()
        password = (self.config / "database-password").read_text()
        (self.config / "credentials.json").write_text('["corrupt"]')
        with self.assertRaises(ValueError):
            self.initialize()
        (self.config / "credentials.json").unlink()
        with self.assertRaises(ValueError):
            self.initialize()
        self.assertEqual(password, (self.config / "database-password").read_text())

    def test_invalid_worker_count_does_not_create_credentials(self):
        for count in [0, -1, 5, True, "2"]:
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.initialize(workers=count)
        self.assertFalse(self.config.exists())

    def test_standalone_setup_remains_compatible_and_refuses_overwrite(self):
        with redirect_stdout(io.StringIO()):
            initializer.initialize(self.config)
        self.assertIn('POSTGRES_HOST="db"', (self.config / "judge0.conf").read_text())
        self.assertTrue((self.config / ".env").exists())
        with self.assertRaises(SystemExit):
            initializer.initialize(self.config)


if __name__ == "__main__":
    unittest.main()
