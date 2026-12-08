"""Load the managed Docker credential without embedding it in Compose metadata."""

from pathlib import Path
from django.core.exceptions import ImproperlyConfigured


def runner_token(environment):
    explicit = environment.get("CODE_RUNNER_TOKEN", "")
    if explicit:
        return explicit
    filename = environment.get("CODE_RUNNER_TOKEN_FILE", "")
    if not filename:
        return ""
    try:
        token = Path(filename).read_text().strip()
    except (OSError, UnicodeError):
        raise ImproperlyConfigured(
            "The code runner credential file could not be read."
        ) from None
    if (
        not token
        or len(token) > 4096
        or any(ord(c) < 33 or ord(c) > 126 for c in token)
    ):
        raise ImproperlyConfigured("The code runner credential file is invalid.")
    return token
