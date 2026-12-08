#!/usr/bin/env python3
"""Validate both deployment profiles and Docker's actual build plans without deploying."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from test_docs_proxy import compose_config

CORE = {"db", "migrate", "web", "worker", "export-worker", "media-worker", "proxy"}
RUNNER = {
    "code-worker",
    "runner-init",
    "runner-api",
    "runner-worker",
    "runner-db",
    "runner-redis",
}


def main():
    for files in [("compose.yaml",), ("compose.yaml", "compose.local.yaml")]:
        for profile in ["", "code-runner"]:
            config = compose_config(
                *files,
                environment={
                    "COMPOSE_PROFILES": profile,
                    "RUNNER_IMAGE": "unused.invalid/exatest-profile-check:x",
                }
            )
            services = config["services"]
            assert set(services) == CORE | (RUNNER if profile else set()), set(services)
            assert set(services["web"]["depends_on"]) == {"migrate"}
            assert services["web"]["environment"]["COMPOSE_PROFILES"] == profile
            if profile:
                assert (
                    "build" in services["runner-api"]
                    and "build" not in services["runner-worker"]
                )
                assert services["runner-worker"]["pull_policy"] == "never"
            with tempfile.TemporaryDirectory(prefix="exatest-profile-plan-") as root:
                file = Path(root) / "compose.json"
                file.write_text(json.dumps(config))
                result = subprocess.run(
                    ["docker", "compose", "--dry-run", "-f", str(file), "build"],
                    capture_output=True,
                    text=True,
                    check=True,
                    env={**os.environ, "COMPOSE_PROFILES": profile},
                )
                output = result.stdout + result.stderr
                if not profile:
                    assert (
                        "unused.invalid" not in output
                        and "runner-init" not in output
                        and "code-worker" not in output
                    ), output
                else:
                    assert (
                        "runner-api" in output and "runner-worker ==>" not in output
                    ), output
            print(
                (" + ".join(files))
                + ": "
                + (
                    "execution enabled; runner image built once"
                    if profile
                    else "execution disabled; runner image/services absent"
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
