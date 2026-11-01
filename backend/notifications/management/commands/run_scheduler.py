"""Background jobs, for the `scheduler` container (or run it under systemd):

    python manage.py run_scheduler

- every 5 minutes: run_notifications (retries, held SMS, SLA warnings, the 17:00 approvals digest)
- once a day at 01:30: generate_pm_visits (preventive-maintenance visits for the next 30 days)

Each job runs in its own try/except, so one failure never stops the others. Ctrl+C / SIGTERM stops cleanly.
"""
import signal
import time
from datetime import time as Time

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

EVERY = 300
DAILY = [("generate_pm_visits", Time(1, 30))]


class Command(BaseCommand):
    help = "Run the scheduled jobs forever (notifications every 5 minutes, daily jobs at night)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run every job once and exit (for testing)")

    def handle(self, *args, **opts):
        stop = {"now": False}
        signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
        last_daily = {}
        self.stdout.write("Scheduler started")
        while not stop["now"]:
            started = time.monotonic()
            self.run("run_notifications")
            now = timezone.localtime()
            for name, at in DAILY:
                due = now.time() >= at and last_daily.get(name) != now.date()
                if opts["once"] or due or name not in last_daily:  # also once at start-up
                    if self.run(name):
                        last_daily[name] = now.date()
            if opts["once"]:
                return
            while not stop["now"] and time.monotonic() - started < EVERY:
                time.sleep(2)
        self.stdout.write("Scheduler stopped")

    def run(self, name):
        close_old_connections()
        try:
            call_command(name, stdout=self.stdout)
            return True
        except Exception as e:  # keep the loop alive; the error is in the container log
            self.stderr.write(f"{timezone.localtime():%Y-%m-%d %H:%M} {name} failed: {e!r}")
            return False
        finally:
            close_old_connections()
