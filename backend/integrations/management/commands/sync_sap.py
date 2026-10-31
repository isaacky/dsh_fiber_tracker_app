from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from integrations import sap


class Command(BaseCommand):
    help = "Pull material master/costs and goods issues from SAP (requires SAP_* settings)."

    def add_arguments(self, parser):
        parser.add_argument("--since", help="Goods issues from this date (YYYY-MM-DD). Default: 7 days ago.")
        parser.add_argument("--materials-only", action="store_true")

    def handle(self, *args, **opts):
        if not sap.is_configured():
            raise CommandError("SAP is not configured (set SAP_BASE_URL). Use CSV uploads in the meantime.")
        b = sap.sync_materials()
        self.stdout.write(f"Materials: {b.rows_created} new, {b.rows_updated} updated, {b.rows_failed} failed")
        if not opts["materials_only"]:
            since = date.fromisoformat(opts["since"]) if opts["since"] else date.today() - timedelta(days=7)
            b = sap.sync_goods_issues(since)
            self.stdout.write(f"Goods issues: {b.rows_created} new, {b.rows_updated} updated, {b.rows_failed} failed")
