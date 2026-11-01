"""Demo data for trying the system: subcontractors, ~30 hubs, institutions, 90 days of
logs, stock issues, equipment, inspections and invoices. All names are fictional.

    python manage.py seed_demo            # refuses if hubs already exist
    python manage.py seed_demo --wipe     # deletes operational data and regions first
Demo logins (password demo1234): pm, finance, inspector, icta, noc, tech1-3, supervisor1-3, sub1-5.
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
from network.management.commands.setup_defaults import default_region_names
from network.geo import line_length_km
from network.models import CORES, County, Hub, HubPlan, Institution, InstitutionCategory, Region, Route, RouteMarker, Subcontractor
from quality.models import ChecklistTemplate, Inspection, InspectionResult
from attachments.models import Attachment
from maintenance import services as maint
from maintenance.models import (
    EquipmentSwap, MaintenancePlan, MaintenanceVisit, SlaPolicy, Ticket, TicketEvent, TicketMaterial, VisitResult,
)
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
# admin region -> index of the subcontractor working there
REGION_SUB = {"Nairobi & Central": 0, "Coast": 2, "Eastern": 4, "North Eastern": 1, "Nyanza": 3,
              "Rift Valley": 1, "Western": 3}
# county -> [(town, latitude, longitude)] (approximate town centres)
TOWNS = {
    "Nairobi": [("Kasarani", -1.2210, 36.8980), ("Embakasi", -1.3190, 36.8950)],
    "Kiambu": [("Thika", -1.0333, 37.0693), ("Ruiru", -1.1460, 36.9610)],
    "Murang'a": [("Kangema", -0.6840, 36.9640)], "Nyeri": [("Othaya", -0.5460, 36.9430)],
    "Kirinyaga": [("Kerugoya", -0.4980, 37.2820)], "Mombasa": [("Likoni", -4.0900, 39.6600)],
    "Kilifi": [("Malindi", -3.2190, 40.1170), ("Mariakani", -3.8630, 39.4730)], "Kwale": [("Ukunda", -4.2840, 39.5670)],
    "Taita Taveta": [("Voi", -3.3960, 38.5560)],
    "Machakos": [("Athi River", -1.4560, 36.9780), ("Kangundo", -1.3000, 37.3500)],
    "Makueni": [("Wote", -1.7800, 37.6300)], "Kitui": [("Mwingi", -0.9340, 38.0600)],
    "Meru": [("Maua", 0.2330, 37.9400)], "Embu": [("Runyenjes", -0.4200, 37.5700)],
    "Garissa": [("Dadaab", 0.0600, 40.3100)], "Wajir": [("Habaswein", 1.0100, 39.4900)],
    "Mandera": [("Elwak", 2.8000, 40.9300)],
    "Kisumu": [("Ahero", -0.1700, 34.9200), ("Maseno", -0.0040, 34.6000)], "Siaya": [("Bondo", -0.1000, 34.2700)],
    "Homa Bay": [("Mbita", -0.4300, 34.2100)], "Migori": [("Awendo", -0.9000, 34.5300)],
    "Kisii": [("Ogembo", -0.8000, 34.7200)],
    "Nakuru": [("Naivasha", -0.7170, 36.4330), ("Molo", -0.2500, 35.7300)],
    "Uasin Gishu": [("Turbo", 0.6300, 35.0500)], "Kericho": [("Litein", -0.5800, 35.1900)],
    "Narok": [("Kilgoris", -1.0000, 34.8800)],
    "Kajiado": [("Kitengela", -1.4750, 36.9600), ("Loitokitok", -2.9300, 37.5100)],
    "Kakamega": [("Mumias", 0.3360, 34.4900)], "Bungoma": [("Webuye", 0.6100, 34.7700)],
    "Busia": [("Malaba", 0.6300, 34.2800)],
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
        self.R = random.Random(opts["seed"])
        with transaction.atomic():
            if opts["wipe"]:
                self.wipe()
            call_command("setup_defaults")
            self.build()

    def wipe(self):
        for model in (Attachment, VisitResult, MaintenanceVisit, EquipmentSwap, TicketMaterial, TicketEvent, Ticket,
                      InvoiceLine, Invoice, InspectionResult, Inspection, LogMaterial, DailyLog, StockIssue,
                      ImportBatch, Equipment, Institution, HubPlan, Hub, Material):
            model.objects.all().delete()
        User.objects.filter(is_superuser=False).delete()
        Subcontractor.objects.all().delete()
        Region.objects.all().delete()  # demo resets regions to the default lists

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
        self.noc = self.user("noc", Role.NOC, "Nelly", "Kamau")
        self.techs = [self.user(f"tech{i + 1}", Role.TECHNICIAN, n, "Technician")
                      for i, n in enumerate(["Kevin", "Lucy", "Omar"])]
        self.sub_users = {}
        for i, s in enumerate(subs):
            self.sub_users[s.id] = self.user(f"sub{i + 1}", Role.SUBCONTRACTOR, s.contact_person.split()[0],
                                             s.contact_person.split()[-1], sub=s)
        regions = {(r.kind, r.name): r for r in Region.objects.all()}

        mats = {}
        for code, name, unit, cat, core, cost in MATERIALS:
            mats[code] = Material.objects.create(code=code, name=name, unit=unit, category=cat, core=core,
                                                 unit_cost=D(cost), cost_updated_at=timezone.now())
        cable = {c: mats[f"100{c:03d}"] for c in CORES}

        hubs, n = [], 0
        for county_name, towns in TOWNS.items():
            county = County.objects.get(name=county_name)
            admin_name, kplc_name = default_region_names(county_name)
            admin_region, kplc_region = regions.get(("admin", admin_name)), regions.get(("kplc", kplc_name))
            town_names = [t for t, _, _ in towns]
            for town, lat, lng in towns:
                n += 1
                sub = subs[REGION_SUB.get(admin_name, 0)]
                hub = Hub.objects.create(
                    code=f"HUB-{county_name[:3].upper().replace(chr(39), '')}-{n:02d}", name=f"{town} Hub",
                    county=county, admin_region=admin_region, kplc_region=kplc_region, subcontractor=sub,
                    supervisor=supervisors[n % 3], latitude=D(str(lat)), longitude=D(str(lng)))
                n_inst = R.randint(8, 22)
                plan = {96: R.randint(15, 60) if R.random() > .3 else 0, 48: R.randint(20, 70), 24: R.randint(10, 45),
                        12: R.randint(8, 30), 2: round(n_inst * R.uniform(.25, .6), 1)}
                for core, km in plan.items():
                    if km:
                        HubPlan.objects.create(hub=hub, core=core, planned_km=D(str(km)))
                used = set()
                for _ in range(n_inst):
                    cat = R.choice(INST_CATS)
                    name = f"{R.choice(town_names + [town + ' ' + R.choice(['Central', 'Township', 'Market', 'Hill'])])} {INST_WORDS[cat]}"
                    if name in used:
                        name += f" {len(used) + 1}"
                    used.add(name)
                    Institution.objects.create(
                        hub=hub, name=name, category=cat,
                        latitude=D(str(round(lat + R.uniform(-.08, .08), 6))), longitude=D(str(round(lng + R.uniform(-.08, .08), 6))))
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

        self.maintenance_demo(today)
        self.routes_demo()

        self.stdout.write(self.style.SUCCESS(
            f"Demo data: {Hub.objects.count()} hubs, {Institution.objects.count()} institutions, "
            f"{Ticket.objects.count()} maintenance tickets, {MaintenanceVisit.objects.count()} PM visits, "
            f"{DailyLog.objects.count()} logs, {Equipment.objects.count()} equipment, "
            f"{Inspection.objects.count()} inspections, {Invoice.objects.count()} invoices. "
            f"Log in as pm / {PASSWORD}"))

    def log(self, hub, date, activity, core, method, km, casuals, staff, items, today, consumption, reviewer):
        age = (today - date).days
        status = LogStatus.APPROVED if age > 3 else LogStatus.SUBMITTED
        # Trench digging is mostly unskilled; stringing and splicing need more skilled hands.
        share = {"trenching": .1, "splicing": 1}.get(activity, .3)
        skilled = min(casuals, round(casuals * share * self.R.uniform(.7, 1.3)))
        log = DailyLog.objects.create(
            date=date, hub=hub, activity=activity, core=core, km=D(str(round(km, 3))),
            created_by=self.sub_users.get(hub.subcontractor_id),
            casuals_skilled=skilled, casuals_unskilled=casuals - skilled, staff=staff, status=status, reviewed_by=reviewer if status == LogStatus.APPROVED else None,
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

    # ------------------------------------------------------------------ maintenance demo
    def maintenance_demo(self, today):
        from datetime import datetime, time

        R = self.R
        tz = timezone.get_current_timezone()
        plans = list(MaintenancePlan.objects.filter(active=True))
        hubs = list(maint.maintained_hubs(plans[0])) if plans else []
        if not hubs:
            return
        # preventive: one completed visit in the past, the next one scheduled (some overdue)
        for plan in plans:
            items = list(plan.checklist.items.all())
            for i, hub in enumerate(hubs):
                tech = self.techs[i % len(self.techs)]
                done_on = today - timedelta(days=plan.frequency_days - R.randint(-12, 25))
                v = MaintenanceVisit.objects.create(plan=plan, hub=hub, due_date=done_on, assigned_to=tech)
                fail = R.random() < .2
                maint.complete_visit(
                    v, tech, [{"item": it.id, "result": "fail" if (fail and k == 1) else "pass",
                               "remark": "UPS battery backup only 40 minutes" if (fail and k == 1) else ""}
                              for k, it in enumerate(items)],
                    remarks="Routine visit", at=datetime.combine(done_on, time(10, 30), tzinfo=tz))
                MaintenanceVisit.objects.create(plan=plan, hub=hub, due_date=done_on + timedelta(days=plan.frequency_days),
                                                assigned_to=tech)
        # corrective tickets over the last 45 days
        sla = {p.priority: p for p in SlaPolicy.objects.all()}
        faults = [
            ("fibre_cut", "p1", "Backbone fibre cut near {town} — hub isolated", "third_party"),
            ("fibre_cut", "p2", "Distribution cable damaged, several schools down", "third_party"),
            ("equipment", "p3", "ONU not powering at {inst}", "equipment_failure"),
            ("power", "p2", "Hub on battery — mains failure", "power_outage"),
            ("config", "p3", "{inst} has link but no internet", "configuration"),
            ("vandalism", "p2", "Aerial cable stolen on access route", "vandalism"),
            ("equipment", "p4", "Access point intermittently offline at {inst}", "equipment_failure"),
        ]
        for n in range(28):
            hub = R.choice(hubs)
            insts = list(hub.institutions.all())
            inst = R.choice(insts) if insts else None
            cat, prio, title, cause = R.choice(faults)
            reported = timezone.now() - timedelta(days=R.uniform(0, 45), minutes=R.randint(0, 600))
            onu = hub.equipment.filter(type="onu", institution=inst).first() if inst else None
            t = maint.create_ticket(self.noc, title=title.format(town=hub.name.replace(" Hub", ""), inst=getattr(inst, "name", "an institution")),
                                    description="Reported by NOC monitoring." if R.random() < .6 else "Caller reported outage.",
                                    category=cat, priority=prio, source=R.choice(["monitoring", "phone"]), hub=hub,
                                    institution=inst if prio in ("p3", "p4") else None,
                                    equipment=onu if cat == "equipment" else None, reported_at=reported)
            age_h = (timezone.now() - reported).total_seconds() / 3600
            if age_h < 3 and R.random() < .5:
                continue  # still unassigned
            tech = self.techs[n % len(self.techs)]
            maint.assign(t, tech, self.noc)
            p = sla[prio]
            late = R.random() < .2
            resp = timedelta(minutes=p.response_minutes * (R.uniform(1.1, 1.6) if late else R.uniform(.3, .9)))
            rest = timedelta(minutes=p.restore_minutes * (R.uniform(1.05, 1.5) if late else R.uniform(.35, .95)))
            steps = [("en_route", reported + resp * .4), ("on_site", reported + resp), ("resolved", reported + max(rest, resp * 1.2))]
            for to, when in steps:
                if when > timezone.now():
                    break
                kw = {"resolution": "Spliced damaged section and tested end to end." if cat == "fibre_cut"
                      else "Fault cleared and service tested with the institution.", "root_cause": cause} if to == "resolved" else {}
                if to == "resolved" and cat == "equipment" and onu:
                    maint.swap_equipment(t, tech, onu.id, f"ONU-{R.getrandbits(32):08X}", notes="Dead power supply")
                if to == "resolved" and cat == "fibre_cut":
                    maint.add_material(t, tech, Material.objects.get(code="400010"), D(1))
                    maint.add_material(t, tech, Material.objects.get(code="100048"), D(R.randint(60, 400)))
                maint.move(t, to, tech, at=when, note="", latitude=hub.latitude, longitude=hub.longitude, **kw)
            t.refresh_from_db()
            if t.status == "resolved" and (timezone.now() - t.resolved_at).days >= 1:
                maint.move(t, "closed", self.noc, at=t.resolved_at + timedelta(hours=R.randint(2, 20)))

    # ------------------------------------------------------------------ route lines demo
    def routes_demo(self):
        """Meandering demo routes per core from each hub, drops to institutions, closures along the way."""
        import math

        from network.services import hub_summaries

        R = self.R
        hubs = [h for h in Hub.objects.prefetch_related("plans", "institutions") if h.latitude is not None]
        sums = hub_summaries([h.id for h in hubs])

        def walk(lng, lat, km, heading):
            pts, done = [[lng, lat]], 0.0
            while done < km:
                step = min(0.25, km - done)
                heading += R.uniform(-0.35, 0.35)
                lat += step / 111.0 * math.cos(heading)
                lng += step / (111.0 * max(0.2, math.cos(math.radians(lat)))) * math.sin(heading)
                pts.append([round(lng, 7), round(lat, 7)])
                done += step
            return pts

        routes, markers = [], []
        for h in hubs:
            lng0, lat0 = float(h.longitude), float(h.latitude)
            prog = sums[h.id]["progress"]
            markers.append(RouteMarker(hub=h, name=f"{h.code} ODF", kind="odf", latitude=h.latitude, longitude=h.longitude))
            for k, plan in enumerate(p for p in h.plans.all() if p.core != 2):
                km = min(float(plan.planned_km), 25.0)  # keep demo files small
                path = walk(lng0, lat0, km, R.uniform(0, 2 * math.pi) + k)
                built_n = max(2, int(len(path) * prog)) if prog > 0 else 0
                if prog < 0.999:
                    routes.append(Route(hub=h, name=f"{h.code} {plan.core}C design", kind="design", core=plan.core,
                                        coordinates=path, length_km=D(str(round(line_length_km(path), 3))), source_file="demo"))
                if built_n:
                    seg = path[:built_n]
                    routes.append(Route(hub=h, name=f"{h.code} {plan.core}C as-built", kind="as_built", core=plan.core,
                                        coordinates=seg, length_km=D(str(round(line_length_km(seg), 3))), source_file="demo"))
                    for i in range(12, len(seg), 12):  # a closure about every 3 km
                        markers.append(RouteMarker(hub=h, name=f"JC-{plan.core}-{i // 12}", kind="closure",
                                                   latitude=D(str(round(seg[i][1], 6))), longitude=D(str(round(seg[i][0], 6)))))
            for inst in h.institutions.all():
                if inst.latitude is None:
                    continue
                a, b = [lng0, lat0], [float(inst.longitude), float(inst.latitude)]
                mid = [(a[0] + b[0]) / 2 + R.uniform(-.004, .004), (a[1] + b[1]) / 2 + R.uniform(-.004, .004)]
                path = [a, [round(mid[0], 7), round(mid[1], 7)], b]
                routes.append(Route(hub=h, name=f"Drop — {inst.name}", kind="as_built" if inst.connected else "design", core=2,
                                    coordinates=path, length_km=D(str(round(line_length_km(path), 3))), source_file="demo"))
        Route.objects.bulk_create(routes)
        RouteMarker.objects.bulk_create(markers)
