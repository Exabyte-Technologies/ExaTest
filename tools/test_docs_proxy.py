#!/usr/bin/env python3
"""Test the actual Compose-mounted Caddy configuration in disposable containers.

Builds the proxy image and checks docs/static routes, scoped headers and upstream
forwarding. Only the API upstream is stubbed; no application/database service or
existing Compose deployment is started or changed. Requires local Docker.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
import uuid

from docs_smoke_test import run as check_docs


ROOT = Path(__file__).resolve().parents[1]


def command(*args, capture=False):
    return subprocess.run(
        args, cwd=ROOT, check=True, text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def compose_config(*files, environment=None):
    # Never read installation secrets or use the user's current Docker context's
    # Compose services. The example env plus explicit dummy values only resolve
    # the source configuration, which is kept in memory and never logged.
    env = dict(os.environ)
    env.update({
        "DOMAIN": "docs-check.invalid", "PUBLIC_ORIGIN": "https://docs-check.invalid",
        "ALLOWED_HOSTS": "docs-check.invalid", "SECRET_KEY": "docs-check-only",
        "POSTGRES_PASSWORD": "docs-check-only", "SMTP_PASSWORD": "docs-check-only",
        "FROM_EMAIL": "docs-check@example.invalid",
    })
    env.update(environment or {})
    args = ["docker", "compose", "--env-file", str(ROOT / ".env.example")]
    for file in files:
        args.extend(["-f", str(ROOT / file)])
    return json.loads(subprocess.run(
        [*args, "config", "--format", "json"], cwd=ROOT, env=env, check=True,
        text=True, stdout=subprocess.PIPE,
    ).stdout)


def check_proxy(image=None):
    production = compose_config("compose.yaml")
    local = compose_config("compose.yaml", "compose.local.yaml")
    proxy = production["services"]["proxy"]
    mounted = next(c for c in proxy["configs"] if c["target"] == "/etc/caddy/Caddyfile")
    source = production["configs"][mounted["source"]]
    config = source.get("content")
    if config is None:
        config = Path(source["file"]).read_text()
    local_proxy = local["services"]["proxy"]
    assert any(
        p.get("host_ip") == "127.0.0.1" and str(p["published"]) == "8080"
        and p["target"] == 80 for p in local_proxy["ports"]
    ), "Local preview must publish localhost:8080 to Caddy's port 80"
    assert local["configs"][mounted["source"]] == source

    identity = "exatest-docs-check-" + uuid.uuid4().hex[:12]
    owned_image = image is None
    image = image or identity
    network, upstream, server = identity + "-net", identity + "-web", identity + "-proxy"
    created_network = False
    with tempfile.TemporaryDirectory(prefix=identity + "-") as temp:
        config_file = Path(temp) / "Caddyfile"
        config_file.write_text(config)
        upstream_file = Path(temp) / "upstream.caddy"
        upstream_file.write_text(''':8000 {
    respond /api/v1/health "ok"
    respond /api/v1/forwarded `{\"proto\":\"{http.request.header.X-Forwarded-Proto}\",\"ip\":\"{http.request.header.X-Real-IP}\"}`
}
''')
        try:
            if owned_image:
                build = proxy["build"]
                command("docker", "build", "--target", build["target"], "-t", image, build["context"])
            command("docker", "run", "--rm", "-v", f"{config_file}:/etc/caddy/Caddyfile:ro",
                    image, "caddy", "validate", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile")
            command("docker", "network", "create", network, capture=True)
            created_network = True
            command("docker", "run", "-d", "--name", upstream, "--network", network,
                    "--network-alias", "web", "-v", f"{upstream_file}:/etc/caddy/Caddyfile:ro", image, capture=True)
            command("docker", "run", "-d", "--name", server, "--network", network,
                    "-p", "127.0.0.1::80", "-v", f"{config_file}:/etc/caddy/Caddyfile:ro", image, capture=True)
            port = json.loads(command("docker", "inspect", server, capture=True))[0]["NetworkSettings"]["Ports"]["80/tcp"][0]["HostPort"]
            origin = "http://127.0.0.1:" + port
            for retry in range(50):
                try:
                    with urlopen(origin + "/", timeout=2):
                        break
                except (OSError, URLError):
                    if retry == 49:
                        raise
                    time.sleep(0.1)
            result = check_docs(origin)
            with urlopen(origin + "/code-editor.html", timeout=5) as response:
                body = response.read().decode()
                policy = response.headers["Content-Security-Policy"]
                assert 'id="code-editor"' in body
                assert "style-src 'self' 'unsafe-inline'" in policy
                assert "script-src 'self'" in policy and "connect-src 'none'" in policy
                assert "frame-ancestors 'self'" in policy
            with urlopen(origin + "/take/example", timeout=5) as response:
                policy = response.headers["Content-Security-Policy"]
                assert "style-src 'self';" in policy and "'unsafe-inline'" not in policy
                assert "worker-src 'self'" in policy and "media-src 'self' blob:" in policy
            result["scoped_code_editor_policy"] = True
            req = Request(origin + "/api/v1/forwarded", headers={
                "X-Forwarded-Proto": "https", "X-Real-IP": "198.51.100.23",
            })
            with urlopen(req, timeout=5) as response:
                assert json.load(response) == {"proto": "https", "ip": "198.51.100.23"}
            result.update({"compose_mounted_config": True, "forwarded_headers": True, "local_port_mapping": True})
            print(json.dumps(result, indent=2))
        except BaseException:
            subprocess.run(["docker", "logs", server], check=False)
            raise
        finally:
            for container in (server, upstream):
                subprocess.run(["docker", "rm", "-f", container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if created_network:
                subprocess.run(["docker", "network", "rm", network], stdout=subprocess.DEVNULL, check=False)
            if owned_image:
                subprocess.run(["docker", "image", "rm", image], stdout=subprocess.DEVNULL, check=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="Use an already-built proxy image instead of building a disposable one")
    check_proxy(parser.parse_args().image)
