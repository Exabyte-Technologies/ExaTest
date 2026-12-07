#!/usr/bin/env python3
"""Create private runner credentials locally; never print their values."""
import argparse
import os
from pathlib import Path
import secrets


def initialize(destination):
    destination.mkdir(parents=True, exist_ok=True)
    env, config = destination / ".env", destination / "judge0.conf"
    if env.exists() or config.exists():
        raise SystemExit(
            "Private runner configuration already exists; it was not overwritten."
        )
    token, database, redis, secret = [secrets.token_hex(32) for _ in range(4)]
    values = {
        "AUTHN_HEADER": "X-Auth-Token",
        "AUTHN_TOKEN": token,
        "AUTHZ_TOKEN": secrets.token_hex(32),
        "POSTGRES_HOST": "db",
        "POSTGRES_USER": "judge0",
        "POSTGRES_DB": "judge0",
        "POSTGRES_PASSWORD": database,
        "REDIS_HOST": "redis",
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
        "COUNT": "2",
        "MAX_QUEUE_SIZE": "100",
        "RAILS_MAX_THREADS": "2",
        "RAILS_SERVER_PROCESSES": "1",
    }
    old = os.umask(0o077)
    try:
        with config.open("x") as stream:
            stream.write(
                "\n".join(f'{key}="{value}"' for key, value in values.items()) + "\n"
            )
        with env.open("x") as stream:
            stream.write(
                f"RUNNER_DB_PASSWORD={database}\nRUNNER_REDIS_PASSWORD={redis}\nRUNNER_CONFIG={config.resolve()}\nRUNNER_PORT=2358\nRUNNER_BIND=127.0.0.1\n"
            )
    finally:
        os.umask(old)
    print(
        "Created private .env and judge0.conf (credentials omitted). Set the app's CODE_RUNNER_TOKEN from AUTHN_TOKEN in judge0.conf."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--directory", type=Path, default=Path(__file__).resolve().parent
    )
    initialize(parser.parse_args().directory)
