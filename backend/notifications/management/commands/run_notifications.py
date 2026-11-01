"""Run every 5 minutes (cron / systemd timer / Windows Task Scheduler):

    python manage.py run_notifications

- sends email/SMS that failed earlier or were held back by SMS quiet hours,
- warns about fault tickets close to or past their SLA targets,
- after NOTIFY_DIGEST_HOUR (default 17:00), sends reviewers the daily list of logs awaiting approval (once a day).
"""
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from notifications.dispatch import send_deliveries
from notifications.hooks import check_sla, logs_pending_digest


class Command(BaseCommand):
    help = "Send due notifications, SLA warnings and the daily approvals digest."

    def add_arguments(self, parser):
        parser.add_argument("--digest-now", action="store_true", help="Send today's approvals digest now")

    def handle(self, *args, **opts):
        sla = check_sla()
        digest = 0
        if opts["digest_now"] or timezone.localtime().hour >= getattr(settings, "NOTIFY_DIGEST_HOUR", 17):
            digest = logs_pending_digest()
        result = send_deliveries()
        self.stdout.write(f"SLA warnings: {sla} · digests: {digest} · sent: {result['sent']} · failed: {result['failed']}")
