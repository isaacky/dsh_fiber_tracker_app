from django.core.management.base import BaseCommand

from maintenance.services import generate_visits


class Command(BaseCommand):
    help = "Schedule preventive-maintenance visits that fall due within the horizon. Run daily (cron)."

    def add_arguments(self, parser):
        parser.add_argument("--horizon", type=int, default=30, help="Days ahead to schedule (default 30)")

    def handle(self, *args, **opts):
        n = generate_visits(horizon_days=opts["horizon"])
        self.stdout.write(self.style.SUCCESS(f"{n} visit(s) scheduled."))
