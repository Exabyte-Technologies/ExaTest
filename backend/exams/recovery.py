import hashlib
import hmac
import secrets

from django.conf import settings


def token(attempt, key=None):
    return hmac.new(
        (key or settings.SECRET_KEY).encode(),
        ("exatest-recovery-v1:" + str(attempt.pk)).encode(),
        hashlib.sha256,
    ).hexdigest()


def code(attempt):
    return f"{attempt.pk}.{token(attempt)}"


def valid(attempt, value):
    legacy = secrets.compare_digest(hashlib.sha256(value.encode()).hexdigest(), attempt.recovery_hash)
    keys = [settings.SECRET_KEY, *getattr(settings, "SECRET_KEY_FALLBACKS", [])]
    return legacy or any(secrets.compare_digest(value, token(attempt, key)) for key in keys)
