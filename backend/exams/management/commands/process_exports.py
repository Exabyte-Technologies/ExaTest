import signal
import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from exams.reporting import run_next


class Command(BaseCommand):
    help = "Render queued private exports and expire old downloads."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")

    def handle(self, *args, **options):
        self.running = True
        signal.signal(signal.SIGTERM, lambda *args: setattr(self, "running", False))
        while self.running:
            close_old_connections()
            worked = run_next()
            if not options["loop"]:
                if worked:
                    continue
                return
            if not worked:
                time.sleep(2)
