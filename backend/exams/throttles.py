import hashlib
from datetime import timedelta
from django.db import transaction
from django.conf import settings
from django.utils import timezone
from rest_framework.throttling import BaseThrottle
from .models import RateBucket


class DatabaseThrottle(BaseThrottle):
    def allow_request(self, request, view):
        # Persist limits in PostgreSQL so all web workers share the same counters.
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        sensitive = any(
            x in request.path for x in ("/auth/", "/enter", "/recover", "/results")
        )
        limit = (
            20
            if "/auth/" in request.path
            or "/recover" in request.path
            or "/results" in request.path
            else 600
        )
        ip = (
            request.headers.get("X-Real-IP", request.META.get("REMOTE_ADDR", "unknown"))
            if settings.TRUST_PROXY
            else request.META.get("REMOTE_ADDR", "unknown")
        )
        identity = (
            ip
            if sensitive
            else (
                str(request.user.pk)
                if request.user.is_authenticated
                else request.session.session_key or ip
            )
        )
        category = request.path.rsplit("/", 1)[-1] if sensitive else "write"
        key = hashlib.sha256(f"{identity}:{category}".encode()).hexdigest()
        now = timezone.now()
        with transaction.atomic():
            bucket, _ = RateBucket.objects.get_or_create(
                key=key, defaults={"started_at": now}
            )
            bucket = RateBucket.objects.select_for_update().get(pk=key)
            if bucket.started_at < now - timedelta(minutes=1):
                bucket.started_at, bucket.count = now, 0
            bucket.count += 1
            bucket.save()
            return bucket.count <= limit

    def wait(self):
        return 60
