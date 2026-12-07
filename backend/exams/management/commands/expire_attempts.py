import signal, time
from django.core.management.base import BaseCommand
from django.db import transaction, connection, close_old_connections
from django.db.models import Q
from django.utils import timezone
from exams.models import Attempt, RateBucket
from exams.proctor import ACTIVE, expire


class Command(BaseCommand):
    help = "Finalize expired attempts, with optional continuous polling."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")

    def handle(self, *args, **options):
        self.running = True
        signal.signal(signal.SIGTERM, lambda *args: setattr(self, "running", False))
        last_notifications = 0
        while self.running:
            close_old_connections()
            while True:
                with transaction.atomic():
                    rows = (
                        Attempt.objects.filter(
                            Q(status__in=ACTIVE, deadline__lte=timezone.now()) |
                            Q(status="saving", checkpoint_due_at__lte=timezone.now())
                        )
                        .select_related("delivery__version")
                        .order_by("deadline")
                    )
                    rows = (
                        rows.select_for_update(skip_locked=True, of=("self",))
                        if connection.features.has_select_for_update_skip_locked
                        else rows.select_for_update()
                    )
                    batch = list(rows[:100])
                    for attempt in batch:
                        expire(attempt, timezone.now())
                if len(batch) < 100:
                    break
            if time.monotonic() - last_notifications >= 30:
                from exams.notifications import scan
                scan()
                last_notifications = time.monotonic()
            RateBucket.objects.filter(
                started_at__lt=timezone.now() - timezone.timedelta(minutes=5)
            ).delete()
            if not options["loop"]:
                return
            time.sleep(5)
