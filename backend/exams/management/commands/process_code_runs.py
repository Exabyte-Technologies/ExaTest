import signal
import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection, transaction
from django.utils import timezone
from django.conf import settings
from rest_framework.exceptions import ValidationError
from exams.coding import process_run
from exams.models import CodeRun


class Command(BaseCommand):
    help = "Forward queued source to the isolated Judge0 service; never execute code locally."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")

    def handle(self, *args, **options):
        if not settings.CODE_RUNNER_ENABLED:
            self.stdout.write("Code execution is disabled; no jobs were forwarded.")
            return
        running = True

        def stop(*args):
            nonlocal running
            running = False

        signal.signal(signal.SIGTERM, stop)
        while running:
            close_old_connections()
            CodeRun.objects.filter(
                state__in=("queued", "running"),
                created_at__lt=timezone.now() - timezone.timedelta(minutes=3),
            ).update(
                state="failed",
                result={
                    "detail": "This run timed out. Your source is saved; try Run again."
                },
            )
            with transaction.atomic():
                query = CodeRun.objects.filter(state="queued").order_by("created_at")
                query = (
                    query.select_for_update(skip_locked=True)
                    if connection.features.has_select_for_update_skip_locked
                    else query.select_for_update()
                )
                job = query.first()
                if job:
                    job.state, job.claimed_at = "running", timezone.now()
                    job.save(update_fields=["state", "claimed_at", "updated_at"])
            if job:
                try:
                    result = process_run(job)
                    state = result.pop("state")
                except Exception as error:
                    state = "failed"
                    result = {
                        "detail": (
                            str(error.detail)
                            if isinstance(error, ValidationError)
                            else "The isolated runner could not complete this request. Your code remains saved."
                        )
                    }
                CodeRun.objects.filter(pk=job.pk, state="running").update(
                    state=state, result=result
                )
                continue
            if not options["loop"]:
                return
            time.sleep(1)
