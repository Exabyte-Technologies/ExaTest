#!/usr/bin/env python3
"""Actual controlled Judge0 probes. Requires an isolated test runner, never Django execution."""
import argparse
import base64
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:2358")
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Private generated judge0.conf; values are never printed",
    )
    args = parser.parse_args()
    values = dict(
        line.split("=", 1)
        for line in args.config.read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    token = values["AUTHN_TOKEN"].strip('"')

    def request(path, body=None, authenticated=True):
        headers = {"Content-Type": "application/json"}
        if authenticated:
            headers["X-Auth-Token"] = token
        with urlopen(
            Request(
                args.origin + path,
                data=json.dumps(body).encode() if body is not None else None,
                headers=headers,
            ),
            timeout=20,
        ) as response:
            return json.loads(response.read(2 * 1024 * 1024))

    try:
        request("/languages", authenticated=False)
        raise AssertionError("Runner accepted unauthenticated access")
    except HTTPError as error:
        assert error.code in (401, 403), error.code
    catalog = request("/languages")

    def language(prefix):
        return next(v["id"] for v in catalog if v["name"].startswith(prefix))

    encode = lambda s: base64.b64encode(s.encode()).decode()

    def run(name, source, prefix="Python (3", **overrides):
        body = dict(
            language_id=language(prefix),
            source_code=encode(source),
            stdin=encode(""),
            cpu_time_limit=1,
            cpu_extra_time=0,
            wall_time_limit=5,
            memory_limit=128000,
            stack_limit=64000,
            max_processes_and_or_threads=30,
            max_file_size=1024,
            enable_network=False,
            number_of_runs=1,
            **overrides,
        )
        submitted = request("/submissions?base64_encoded=true&wait=false", body)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            result = request(
                "/submissions/" + submitted["token"] + "?base64_encoded=true"
            )
            if result["status"]["id"] not in (1, 2):
                break
            time.sleep(0.5)
        else:
            raise AssertionError(f"{name}: job did not finish")
        for field in ("stdout", "stderr", "compile_output", "message"):
            value = result.get(field)
            if value:
                try:
                    result[field] = base64.b64decode(value).decode(errors="replace")
                except Exception:
                    pass
        print(name + ": " + result["status"]["description"], flush=True)
        if result["status"]["id"] == 13:
            raise AssertionError(name + ": " + str(result.get("message")))
        return result

    success = run("python success", "print(6 * 7)")
    assert success["status"]["id"] == 3 and success["stdout"].strip() == "42", success
    compiled = run(
        "C++ compile and run",
        "#include <iostream>\nint main(){std::cout << 42;}",
        "C++ (GCC 9",
    )
    assert (
        compiled["status"]["id"] == 3 and compiled["stdout"].strip() == "42"
    ), compiled
    bad = run("compile error", "int main( {", "C++ (GCC 9")
    assert bad["status"]["id"] == 6 and bad.get("compile_output"), bad
    failure = run("runtime error", 'raise RuntimeError("expected")')
    assert failure["status"]["id"] != 3 and "expected" in failure.get(
        "stderr", ""
    ), failure
    timeout = run("CPU limit", "while True: pass")
    assert timeout["status"]["id"] == 5, timeout
    memory = run("memory limit", 'a=bytearray(512*1024*1024); print("UNBOUNDED")')
    assert (
        "UNBOUNDED" not in (memory.get("stdout") or "") and memory["status"]["id"] != 3
    ), memory
    output = run("output limit", 'print("x" * (2*1024*1024))')
    assert (
        len(output.get("stdout") or "") <= 1024 * 1024 and output["status"]["id"] != 3
    ), {k: v for k, v in output.items() if k != "stdout"}
    isolation = run(
        "network, filesystem and environment isolation",
        """import os, socket
for path in ["/judge0.conf", "/api", "/var/run/docker.sock", "/proc/1/root/judge0.conf"]:
    assert not os.path.exists(path), path
assert not any(k in os.environ for k in ["AUTHN_TOKEN", "POSTGRES_PASSWORD", "REDIS_PASSWORD"])
s=socket.socket(); s.settimeout(1)
try:
    s.connect(("127.0.0.1",2358))
    raise AssertionError("runner network reachable")
except OSError: pass
print("ISOLATED")
""",
    )
    assert isolation["status"]["id"] == 3 and "ISOLATED" in isolation.get(
        "stdout", ""
    ), isolation
    print(
        f"Passed 9 controlled probes; {len(catalog)} installed runtime entries (not all individually accepted)."
    )


if __name__ == "__main__":
    main()
