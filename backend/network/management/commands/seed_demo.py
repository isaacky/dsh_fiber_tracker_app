"""Demo data for trying the system: subcontractors, ~30 hubs, institutions, 90 days of
logs, stock issues, equipment, inspections and invoices. All names are fictional.

    python manage.py seed_demo            # refuses if hubs already exist
    python manage.py seed_demo --wipe     # deletes operational data first
Demo logins (password demo1234): pm, finance, inspector, icta, supervisor1-3, sub1-5.
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import Role, User
from billing.models import Invoice, InvoiceLine, InvoiceStatus
from billing.services import generate_invoice, transition
from fieldwork.models import DailyLog, Equipment, LogMaterial, LogStatus, Material, StockIssue
from integrations.models import ImportBatch
from network.models import CORES, County, Hub, HubPlan, Institution, InstitutionCategory, Subcontractor
from quality.models import ChecklistTemplate, Inspection, InspectionResult
from quality.serializers import mark_institutions_connected

D = Decimal
PASSWORD = "demo1234"

SUBCONTRACTORS = [
    ("Savanna Fibre Works Ltd", "Jane Wanjiru", "+254 711 000 101"),
    ("Rift Telecom Builders", "Peter Kiprono", "+254 722 000 202"),
    ("Pwani Networks Ltd", "Amina Said", "+254 733 000 303"),
    ("Lakeside Infra Co.", "George Otieno", "+254 744 000 404"),
    ("Highlands Civil & Fibre", "Mary Njeri", "+254 755 000 505"),
]
REGION_SUB = {"Nairobi": 0, "Central": 4, "Coast": 2, "Eastern": 0, "North Eastern": 1, "Nyanza": 3,
              "Rift Valley": 1, "Western": 3}
TOWNS = {
    "Nairobi": ["Kasarani", "Embakasi"], "Kiambu": ["Thika", "Ruiru"], "Murang'a": ["Kangema"], "Nyeri": ["Othaya"],
    "Kirinyaga": ["Kerugoya"], "Mombasa": ["Likoni"], "Kilifi": ["Malindi", "Mariakani"], "Kwale": ["Ukunda"],
    "Taita Taveta": ["Voi"], "Machakos": ["Athi River", "Kangundo"], "Makueni": ["Wote"], "Kitui": ["Mwingi"],
    "Meru": ["Maua"], "Embu": ["Runyenjes"], "Garissa": ["Dadaab"], "Wajir": ["Habaswein"], "Mandera": ["Elwak"],
    "Kisumu": ["Ahero", "Maseno"], "Siaya": ["Bondo"], "Homa Bay": ["Mbita"], "Migori": ["Awendo"],
    "Kisii": ["Ogembo"], "Nakuru": ["Naivasha", "Molo"], "Uasin Gishu": ["Turbo"], "Kericho": ["Litein"],
    "Narok": ["Kilgoris"], "Kajiado": ["Kitengela", "Loitokitok"], "Kakamega": ["Mumias"], "Bungoma": ["Webuye"],
    "Busia": ["Malaba"],
}
MATERIALS = [  # code, name, unit, category, core, unit cost KES
    ("100096", "Fibre cable 96-core", "m", "cable", 96, "210"),
    ("100048", "Fibre cable 48-core", "m", "cable", 48, "150"),
    ("100024", "Fibre cable 24-core", "m", "cable", 24, "110"),
    ("100012", "Fibre cable 12-core", "m", "cable", 12, "85"),
    ("100002", "Drop cable 2-core", "m", "cable", 2, "28"),
    ("200040", "HDPE duct 40 mm", "m", "duct", None, "95"),
    ("200100", "Warning tape", "m", "duct", None, "8"),
    ("300010", "Manhole (precast)", "pcs", "civil", None, "38000"),
    ("300020", "Handhole", "pcs", "civil", None, "14500"),
    ("300030", "Treated pole 9 m", "pcs", "civil", None, "6500"),
    ("300040", "Route marker", "pcs", "civil", None, "1800"),
    ("400010", "Splice closure", "pcs", "closure", None, "9500"),
    ("500010", "ODF 24-port", "pcs", "termination", None, "18000"),
    ("500020", "Patch cord SC/APC", "pcs", "termination", None, "450"),
    ("500030", "PLC splitter 1:8", "pcs", "termination", None, "2600"),
]
INST_CATS = [c for c, _ in InstitutionCategory.choices if c != "other"]
INST_WORDS = {"primary_school": "Primary School", "secondary_school": "Secondary School", "tvet": "TVET College",
              "university": "University Campus", "hospital": "Sub-County Hospital", "health_centre": "Health Centre",
              "dispensary": "Dispensary", "police": "Police Station", "huduma": "Huduma Centre",
              "county_office": "Sub-County Office", "chief_office": "Chief's Office"}


class Command(BaseCommand):
    help = "Load fictional demo data."

    def add_arguments(self, parser):
        parser.add_argument("--wipe", action="store_true", help="Delete existing operational data first")
        parser.add_argument("--seed", type=int, default=2026)

    def handle(self, *args, **opts):
        if Hub.objects.exists() and not opts["wipe"]:
            raise CommandError("Hubs already exist. Use --wipe to delete operational data and reseed.")
        call_command("setup_defaults")
        self.R = random.Random(opts["seed"])
        with transaction.atomic():
            if opts["wipe"]:
                self.wipe()
            self.build()

    def wipe(self):
        for model in (InvoiceLine, Invoice, InspectionResult, Inspection, LogMaterial, DailyLog, StockIssue,
                      ImportBatch, Equipment, Institution, HubPlan, Hub, Material):
            model.objects.all().delete()
        User.objects.filter(is_superuser=False).delete()
        Subcontractor.objects.all().delete()

    def user(self, username, role, first, last, sub=None, staff=False):
        u = User.objects.create(username=username, role=role, first_name=first, last_name=last, subcontractor=sub,
                                is_staff=staff)
        u.set_password(PASSWORD)
        u.save()
        return u

    def build(self):
        R = self.R
        today = timezone.localdate()
        ago = lambda n: today - timedelta(days=n)  # noqa: E731

        subs = [Subcontractor.objects.create(name=n, contact_person=c, phone=p) for n, c, p in SUBCONTRACTORS]
        pm = self.user("pm", Role.PM, "Grace", "Mwangi", staff=True)
        self.user("finance", Role.FINANCE, "Daniel", "Ouma")
        inspector = self.user("inspector", Role.INSPECTOR, "Faith", "Achieng")
        self.user("icta", Role.ICTA, "ICTA", "Project Office")
        supervisors = [self.user(f"supervisor{i + 1}", Role.SUPERVISOR, n, "Supervisor")
                       for i, n in enumerate(["Brian", "Esther", "Hassan"])]
        for i, s in enumerate(subs):
            self.user(f"sub{i + 1}", Role.SUBCONTRACTOR, s.contact_person.split()[0], s.contact_person.split()[-1], sub=s)

        mats = {}
        for code, name, unit, cat, core, cost in MATERIALS:
            mats[code] = Material.objects.create(code=code, name=name, unit=unit, category=cat, core=core,
                                                 unit_cost=D(cost), cost_updated_at=timezone.now())
        cable = {c: mats[f"100{c:03d}"] for c in CORES}

        hubs, n = [], 0
        for county_name, towns in TOWNS.items():
            county = County.objects.select_related("region").get(name=county_name)
            for town in towns:
                n += 1
                sub = subs[REGION_SUB[county.region.name]]
                hub = Hub.objects.create(
                    code=f"HUB-{county_name[:3].upper().replace(chr(39), '')}-{n:02d}", name=f"{town} Hub",
                    county=county, subcontractor=sub, supervisor=supervisors[n % 3])
                n_inst = R.randint(8, 22)
                plan = {96: R.randint(15, 60) if R.random() > .3 else 0, 48: R.randint(20, 70), 24: R.randint(10, 45),
                        12: R.randint(8, 30), 2: round(n_inst * R.uniform(.25, .6), 1)}
                for core, km in plan.items():
                    if km:
                        HubPlan.objects.create(hub=hub, core=core, planned_km=D(str(km)))
                used = set()
                for _ in range(n_inst):
                    cat = R.choice(INST_CATS)
                    name = f"{R.choice(towns + [town + ' ' + R.choice(['Central', 'Township', 'Market', 'Hill'])])} {INST_WORDS[cat]}"
                    if name in used:
                        name += f" {len(used) + 1}"
                    used.add(name)
                    Institution.objects.create(hub=hub, name=name, category=cat)
                hubs.append((hub, plan))

        pre_t = ChecklistTemplate.objects.get(kind="pre_commissioning", active=True)
        com_t = ChecklistTemplate.objects.get(kind="commissioning", active=True)
        done_count = 0
        consumption = {}
        for hub, plan in hubs:
            r = R.random()
            f = 1.0 if r < .42 else R.uniform(.25, .95) if r < .8 else R.uniform(.02, .25) if r < .92 else 0.0
            if f == 0:
                continue
            start = R.randint(85, 120)
            hub.start_date = ago(start)
            hub.save(update_fields=["start_date"])
            end_ago = R.randint(8, 40) if f == 1 else 0
            span = start - end_ago
            for core, km_plan in plan.items():
                if not km_plan:
                    continue
                remaining = round(km_plan * f, 3)
                aerial_share = 0 if core == 96 else .7 if core == 2 else R.random() * .4
                trench = round(km_plan * (1 - aerial_share) * min(1, f + .08), 3)
                while trench > .05:
                    km = min(trench, round(R.uniform(.4, 2.6), 2))
                    trench = round(trench - km, 3)
                    self.log(hub, ago(min(start, end_ago + R.randint(3, span + 3))), "trenching", core, "underground",
                             km, round(km * R.uniform(8, 14)), R.randint(2, 5),
                             [(mats["200040"], km * 1020), (mats["200100"], km * 1000)]
                             + ([(mats["300020"], max(1, round(km * 1.5)))] if R.random() < .5 else []),
                             today, consumption, pm)
                while remaining > .05:
                    km = min(remaining, round(R.uniform(.3, 1.2 if core == 2 else 3.4), 2))
                    remaining = round(remaining - km, 3)
                    aerial = R.random() < aerial_share
                    items = [(cable[core], km * 1040)]
                    if aerial:
                        items.append((mats["300030"], round(km * 20)))
                    if R.random() < .4:
                        items.append((mats["400010"], 1))
                    if R.random() < .3:
                        items.append((mats["300040"], round(km * 4) or 1))
                    self.log(hub, ago(end_ago + R.randint(0, span)), "aerial_stringing" if aerial else "cable_installation",
                             core, "aerial" if aerial else "underground", km, round(km * R.uniform(3, 7)),
                             R.randint(3, 6), items, today, consumption, pm)
                if f > .5:
                    self.log(hub, ago(end_ago + R.randint(0, 10)), "splicing", core, "underground", 0, 1, 3,
                             [(mats["400010"], R.randint(1, 3)), (mats["500020"], R.randint(4, 16))]
                             + ([(mats["500010"], 1)] if core >= 24 else []), today, consumption, pm)

            # equipment
            insts = list(hub.institutions.all())
            status = "online" if f == 1 else "installed" if f > .6 else "in_store"
            ser = lambda p: f"{p}-{R.getrandbits(32):08X}"  # noqa: E731
            Equipment.objects.create(type="olt", model="GPON OLT 16-port", serial=ser("OLT"), hub=hub, status=status)
            Equipment.objects.create(type="wac", model="Wireless controller 128-AP", serial=ser("WAC"), hub=hub, status=status)
            Equipment.objects.create(type="ups", model="Online UPS 3 kVA", serial=ser("UPS"), hub=hub,
                                     status="installed" if f > .6 else "in_store")
            for i, inst in enumerate(insts):
                done = i < int(len(insts) * f)
                st = ("online" if f == 1 else "installed") if done else "in_store"
                Equipment.objects.create(type="onu", model="GPON ONU 4GE + Wi-Fi", serial=ser("ONU"), hub=hub,
                                         institution=inst, status=st)
                for _ in range(R.randint(1, 3)):
                    Equipment.objects.create(type="ap", model="Wi-Fi 6 indoor AP", serial=ser("AP"), hub=hub,
                                             institution=inst, status=st)
            if R.random() < .1:
                e = hub.equipment.filter(type="ap").exclude(status="in_store").first()
                if e:
                    e.status = "faulty"
                    e.save()

            # inspections
            if f == 1:
                done_count += 1
                if done_count % 5 == 2:
                    continue  # built, awaiting pre-commissioning
                self.inspect(hub, pre_t, ago(max(1, end_ago - 2)), inspector, passed=True)
                if done_count % 4 != 3:
                    passed = done_count % 6 != 5
                    self.inspect(hub, com_t, ago(max(0, end_ago - 6)), inspector, passed=passed)
                    if passed:
                        mark_institutions_connected(hub, ago(max(0, end_ago - 6)))

        # stock issues: what stores issued to each subcontractor (consumption + buffer)
        for (sub_id, mat_id), q in consumption.items():
            m = Material.objects.get(pk=mat_id)
            buf = R.uniform(1.05, 1.25)
            qty = (int(q * buf / 500) + 1) * 500 if m.unit == "m" else int(q * buf) + 1
            StockIssue.objects.create(date=ago(R.randint(90, 125)), reference=f"49{R.randint(10000000, 99999999)}",
                                      material=m, quantity=D(qty), subcontractor_id=sub_id)

        # invoices for some commissioned hubs
        from network.services import HubStatus, hub_summaries
        sums = hub_summaries([h.id for h, _ in hubs])
        k = 0
        for hub, _ in hubs:
            if sums[hub.id]["status"] != HubStatus.COMMISSIONED:
                continue
            k += 1
            if k % 3 == 0:
                continue  # leave some ready to invoice
            inv = generate_invoice(hub, pm)
            inv.date = ago(R.randint(1, 10))
            inv.save(update_fields=["date"])
            transition(inv, "submit", pm)
            if k % 3 == 1:
                transition(inv, "approve", pm)
                transition(inv, "mark_paid", pm, {"payment_reference": f"EFT-{R.randint(100000, 999999)}"})

        self.stdout.write(self.style.SUCCESS(
            f"Demo data: {Hub.objects.count()} hubs, {Institution.objects.count()} institutions, "
            f"{DailyLog.objects.count()} logs, {Equipment.objects.count()} equipment, "
            f"{Inspection.objects.count()} inspections, {Invoice.objects.count()} invoices. "
            f"Log in as pm / {PASSWORD}"))

    def log(self, hub, date, activity, core, method, km, casuals, staff, items, today, consumption, reviewer):
        age = (today - date).days
        status = LogStatus.APPROVED if age > 3 else LogStatus.SUBMITTED
        log = DailyLog.objects.create(
            date=date, hub=hub, activity=activity, core=core, method=method, km=D(str(round(km, 3))),
            casuals=casuals, staff=staff, status=status, reviewed_by=reviewer if status == LogStatus.APPROVED else None,
            reviewed_at=timezone.now() if status == LogStatus.APPROVED else None)
        LogMaterial.objects.bulk_create([
            LogMaterial(log=log, material=m, quantity=D(str(round(q, 3))), unit_cost=m.unit_cost) for m, q in items if q > 0])
        for m, q in items:
            key = (hub.subcontractor_id, m.id)
            consumption[key] = consumption.get(key, 0) + q

    def inspect(self, hub, template, date, inspector, passed):
        outcome = "passed" if passed else "failed"
        ins = Inspection.objects.create(hub=hub, kind=template.kind, template=template, date=date, inspector=inspector,
                                        inspector_name=str(inspector), client_representative="ICTA Regional Engineer",
                                        outcome=outcome)
        items = list(template.items.all())
        fails = set() if passed else {self.R.choice(items).id}
        InspectionResult.objects.bulk_create([
            InspectionResult(inspection=ins, item=it, result="fail" if it.id in fails else "pass",
                             remark="Splice loss above 0.1 dB on 3 joints" if it.id in fails else "")
            for it in items])
