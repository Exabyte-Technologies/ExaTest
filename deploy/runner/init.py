#!/usr/bin/env python3
"""Create private runner credentials locally; never print their values."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import secrets
import tempfile


def configuration(credentials, database_host="db", redis_host="redis", workers=1):
    token, database, redis, secret, authorization = credentials
    values = {
        "AUTHN_HEADER": "X-Auth-Token",
        "AUTHN_TOKEN": token,
        "AUTHZ_TOKEN": authorization,
        "POSTGRES_HOST": database_host,
        "POSTGRES_USER": "judge0",
        "POSTGRES_DB": "judge0",
        "POSTGRES_PASSWORD": database,
        "REDIS_HOST": redis_host,
        "REDIS_PASSWORD": redis,
        "SECRET_KEY_BASE": secret,
        "ENABLE_NETWORK": "false",
        "ALLOW_ENABLE_NETWORK": "false",
        "ENABLE_COMPILER_OPTIONS": "false",
        "ENABLE_COMMAND_LINE_ARGUMENTS": "false",
        "ENABLE_CALLBACKS": "false",
        "ENABLE_ADDITIONAL_FILES": "false",
        "ENABLE_BATCHED_SUBMISSIONS": "false",
        "ENABLE_SUBMISSION_DELETE": "false",
        "ENABLE_WAIT_RESULT": "false",
        "SUBMISSION_CACHE_DURATION": "0",
        "CPU_TIME_LIMIT": "3",
        "MAX_CPU_TIME_LIMIT": "10",
        "CPU_EXTRA_TIME": "0",
        "MAX_CPU_EXTRA_TIME": "0",
        "WALL_TIME_LIMIT": "10",
        "MAX_WALL_TIME_LIMIT": "30",
        "MEMORY_LIMIT": "512000",
        "MAX_MEMORY_LIMIT": "512000",
        "STACK_LIMIT": "64000",
        "MAX_STACK_LIMIT": "64000",
        "MAX_PROCESSES_AND_OR_THREADS": "60",
        "MAX_MAX_PROCESSES_AND_OR_THREADS": "60",
        "MAX_FILE_SIZE": "1024",
        "MAX_MAX_FILE_SIZE": "1024",
        "NUMBER_OF_RUNS": "1",
        "MAX_NUMBER_OF_RUNS": "1",
        "ENABLE_PER_PROCESS_AND_THREAD_TIME_LIMIT": "false",
        "ALLOW_ENABLE_PER_PROCESS_AND_THREAD_TIME_LIMIT": "false",
        "ENABLE_PER_PROCESS_AND_THREAD_MEMORY_LIMIT": "false",
        "ALLOW_ENABLE_PER_PROCESS_AND_THREAD_MEMORY_LIMIT": "false",
        "JUDGE0_TELEMETRY_ENABLE": "false",
        "COUNT": str(workers),
        "MAX_QUEUE_SIZE": "100",
        "RAILS_MAX_THREADS": "2",
        "RAILS_SERVER_PROCESSES": "1",
    }
    return "\n".join(f'{key}="{value}"' for key, value in values.items()) + "\n"


def initialize(destination):
    destination.mkdir(parents=True, exist_ok=True)
    env, config = destination / ".env", destination / "judge0.conf"
    if env.exists() or config.exists():
        raise SystemExit(
            "Private runner configuration already exists; it was not overwritten."
        )
    credentials = [secrets.token_hex(32) for _ in range(5)]
    _, database, redis, _, _ = credentials
    old = os.umask(0o077)
    try:
        with config.open("x") as stream:
            stream.write(configuration(credentials))
        with env.open("x") as stream:
            stream.write(
                f"RUNNER_DB_PASSWORD={database}\nRUNNER_REDIS_PASSWORD={redis}\nRUNNER_CONFIG={config.resolve()}\nRUNNER_PORT=2358\nRUNNER_BIND=127.0.0.1\n"
            )
    finally:
        os.umask(old)
    print(
        "Created private .env and judge0.conf (credentials omitted). Set the app's CODE_RUNNER_TOKEN from AUTHN_TOKEN in judge0.conf."
    )


def write_private(path, value, mode=0o444):
    """Replace atomically; credentials never appear in logs or Compose metadata."""
    fd, name = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), mode)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def initialize_managed(destination, client_directory, workers=1):
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError("RUNNER_CONCURRENCY must be between 1 and 4.")
    for directory in (destination, client_directory):
        directory.mkdir(parents=True, exist_ok=True)
        directory.chmod(0o755)
    # Concurrent/repeated deployments reuse credentials. A partial initialization
    # can regenerate derived files without changing an existing database password.
    with (destination / ".initialize.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = destination / "credentials.json"
        if state.exists():
            credentials = json.loads(state.read_text())
            if (
                not isinstance(credentials, list)
                or len(credentials) != 5
                or any(
                    not isinstance(value, str)
                    or len(value) != 64
                    or any(c not in "0123456789abcdef" for c in value)
                    for value in credentials
                )
            ):
                raise ValueError(
                    "Stored runner credentials are invalid; restore the runner configuration volume."
                )
        else:
            # Never silently rotate credentials for a previously initialized DB.
            if (
                any(
                    (destination / name).exists()
                    for name in ("judge0.conf", "database-password", "redis.conf")
                )
                or (client_directory / "token").exists()
            ):
                raise ValueError(
                    "Runner credential state is missing; restore its configuration volume."
                )
            credentials = [secrets.token_hex(32) for _ in range(5)]
            write_private(state, json.dumps(credentials) + "\n", 0o600)
        token, database, redis, _, _ = credentials
        write_private(
            destination / "judge0.conf",
            configuration(credentials, "runner-db", "runner-redis", workers),
        )
        write_private(destination / "database-password", database + "\n")
        write_private(destination / "redis-password", redis + "\n")
        write_private(
            destination / "redis.conf",
            'bind 0.0.0.0\nprotected-mode yes\nrequirepass "'
            + redis
            + '"\nsave ""\nappendonly no\n',
        )
        write_private(client_directory / "token", token + "\n")
    print("Managed runner configuration is ready (credentials omitted).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--directory", type=Path, default=Path(__file__).resolve().parent
    )
    parser.add_argument("--managed", action="store_true")
    parser.add_argument("--client-directory", type=Path, default=Path("/runner/client"))
    parser.add_argument(
        "--workers", type=int, default=os.environ.get("RUNNER_CONCURRENCY", "1")
    )
    args = parser.parse_args()
    if args.managed:
        initialize_managed(args.directory, args.client_directory, args.workers)
    else:
        initialize(args.directory)
