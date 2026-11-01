"""Load reference data needed in every environment (safe to run repeatedly):
47 counties, ICTA administrative and KPLC regions, inspection checklists, the rate card and project settings."""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from billing.models import ProjectSettings, RateItem
from network.models import County, Region
from maintenance.models import MaintenancePlan, SlaPolicy
from quality.models import ChecklistItem, ChecklistTemplate

COUNTIES = [
    "Baringo", "Bomet", "Bungoma", "Busia", "Elgeyo-Marakwet", "Embu", "Garissa", "Homa Bay", "Isiolo", "Kajiado",
    "Kakamega", "Kericho", "Kiambu", "Kilifi", "Kirinyaga", "Kisii", "Kisumu", "Kitui", "Kwale", "Laikipia", "Lamu",
    "Machakos", "Makueni", "Mandera", "Marsabit", "Meru", "Migori", "Mombasa", "Murang'a", "Nairobi", "Nakuru",
    "Nandi", "Narok", "Nyamira", "Nyandarua", "Nyeri", "Samburu", "Siaya", "Taita Taveta", "Tana River",
    "Tharaka-Nithi", "Trans Nzoia", "Turkana", "Uasin Gishu", "Vihiga", "Wajir", "West Pokot",
]

# Starting lists only — rename, add or remove regions in Settings to match ICTA's and KPLC's official lists.
# The county lists are used for demo data and as a suggestion when a hub's region is blank in a CSV import.
ADMIN_REGIONS = {
    "Nairobi & Central": ["Nairobi", "Kiambu", "Kirinyaga", "Murang'a", "Nyandarua", "Nyeri"],
    "Coast": ["Kilifi", "Kwale", "Lamu", "Mombasa", "Taita Taveta", "Tana River"],
    "Eastern": ["Embu", "Isiolo", "Kitui", "Machakos", "Makueni", "Marsabit", "Meru", "Tharaka-Nithi"],
    "North Eastern": ["Garissa", "Mandera", "Wajir"],
    "Nyanza": ["Homa Bay", "Kisii", "Kisumu", "Migori", "Nyamira", "Siaya"],
    "Rift Valley": ["Baringo", "Bomet", "Elgeyo-Marakwet", "Kajiado", "Kericho", "Laikipia", "Nakuru", "Nandi",
                    "Narok", "Samburu", "Trans Nzoia", "Turkana", "Uasin Gishu", "West Pokot"],
    "Western": ["Bungoma", "Busia", "Kakamega", "Vihiga"],
}
KPLC_REGIONS = {
    "Nairobi": ["Nairobi", "Kiambu", "Kajiado", "Machakos", "Makueni", "Kitui"],
    "Mt Kenya": ["Nyeri", "Kirinyaga", "Murang'a", "Nyandarua", "Embu", "Meru", "Tharaka-Nithi", "Laikipia", "Isiolo"],
    "Coast": ["Mombasa", "Kilifi", "Kwale", "Lamu", "Taita Taveta", "Tana River"],
    "North Eastern": ["Garissa", "Wajir", "Mandera", "Marsabit"],
    "Central Rift": ["Nakuru", "Baringo", "Kericho", "Bomet", "Narok", "Samburu"],
    "North Rift": ["Uasin Gishu", "Trans Nzoia", "Elgeyo-Marakwet", "Nandi", "West Pokot", "Turkana"],
    "West Kenya": ["Kakamega", "Bungoma", "Busia", "Vihiga", "Kisumu", "Siaya"],
    "South Nyanza": ["Homa Bay", "Migori", "Kisii", "Nyamira"],
}


def default_region_names(county_name):
    """(admin region name, KPLC region name) suggested for a county."""
    admin = next((r for r, cs in ADMIN_REGIONS.items() if county_name in cs), None)
    kplc = next((r for r, cs in KPLC_REGIONS.items() if county_name in cs), None)
    return admin, kplc


PRE_COMMISSIONING = [
    ("Civil works", "Route built as per approved design and wayleave"),
    ("Civil works", "Trench depth at least 1.2 m (0.9 m in rock) verified at sample points"),
    ("Civil works", "HDPE duct laid with warning tape 300 mm above the duct"),
    ("Civil works", "Manholes / handholes at specified spacing and properly covered"),
    ("Civil works", "Aerial sections: pole spacing, sag and road-crossing clearance within spec"),
    ("Civil works", "Route markers installed at agreed intervals"),
    ("Civil works", "Reinstatement of road reserve and surfaces complete"),
    ("Cable & splicing", "Cable labelled at every manhole, pole and termination point"),
    ("Cable & splicing", "Splice closures sealed, mounted and slack coiled (at least 20 m)"),
    ("Cable & splicing", "ODF terminations complete and port-labelled"),
    ("Optical testing", "Average splice loss at most 0.1 dB"),
    ("Optical testing", "OTDR traces submitted for all cores (1310 / 1550 nm)"),
    ("Optical testing", "End-to-end link loss within the optical budget"),
    ("Documentation", "As-built drawings and GPS coordinates submitted"),
]

COMMISSIONING = [
    ("Hub site", "OLT installed, powered, earthed and rack-labelled"),
    ("Hub site", "OLT uplink to aggregation / core network is up"),
    ("Hub site", "OLT configured with approved VLAN and service profiles"),
    ("Hub site", "UPS / power backup tested"),
    ("Institutions", "ONU installed at every institution on the hub"),
    ("Institutions", "ONU receive power within -8 to -27 dBm"),
    ("Institutions", "WAC configured and all access points online"),
    ("Institutions", "Wi-Fi coverage test passed in agreed areas"),
    ("Service", "Throughput test meets the SLA at sample institutions"),
    ("Service", "Devices visible and alarming in the NMS"),
    ("Handover", "Institution acceptance forms signed"),
    ("Handover", "Handover pack (configurations, passwords, warranties) received"),
    ("Handover", "User training conducted at institutions"),
]

# Preventive-maintenance checklists (edit in the admin site).
PM_HUB_VISIT = [
    ("Site & power", "Hub room clean, dry, secure and access-controlled"),
    ("Site & power", "Mains power and earthing OK; no burn marks or loose cables"),
    ("Site & power", "UPS self-test passed; battery backup time meets the minimum"),
    ("Site & power", "Room temperature within range; ventilation / AC working"),
    ("Active equipment", "OLT alarms reviewed and cleared; firmware at the approved version"),
    ("Active equipment", "OLT and WAC configuration backed up"),
    ("Active equipment", "Uplink optical levels within range"),
    ("Passive", "ODF patching labelled and tidy; dust caps on unused ports"),
    ("Passive", "Spare equipment and consumables counted"),
    ("Institutions", "Sample institutions: ONU receive power within -8 to -27 dBm"),
    ("Institutions", "Sample institutions: access points online, Wi-Fi coverage OK"),
]
PM_ROUTE_PATROL = [
    ("Route", "Route markers present and visible"),
    ("Route", "No third-party works (road, water, power) threatening the route"),
    ("Route", "Manholes / handholes intact, covered and not flooded"),
    ("Aerial", "Aerial cable sag and clearance OK; no damaged or leaning poles"),
    ("Aerial", "No vegetation touching the aerial cable"),
    ("Closures", "Splice closures sealed and fixed; slack coils secured"),
    ("Records", "Changes to the route recorded with GPS points"),
]

# Response = until technician on site; restoration = until service restored. Placeholders — agree internally.
SLA_DEFAULTS = [
    ("p1", 120, 480, "Hub or backbone down"),
    ("p2", 240, 1440, "Several institutions down"),
    ("p3", 480, 2880, "One institution down"),
    ("p4", 1440, 7200, "Degraded or not service-affecting"),
]

# Placeholder supply & install rates (KES, excl. VAT) — replace with the contract BoQ.
RATES = [
    ("CORE_96", "Supply & install 96-core fibre", "km", "420000"),
    ("CORE_48", "Supply & install 48-core fibre", "km", "360000"),
    ("CORE_24", "Supply & install 24-core fibre", "km", "310000"),
    ("CORE_12", "Supply & install 12-core fibre", "km", "270000"),
    ("CORE_2", "Supply & install 2-core drop cable", "km", "85000"),
    ("EQ_OLT", "Supply, install & configure OLT", "pcs", "1850000"),
    ("EQ_WAC", "Supply, install & configure WAC", "pcs", "560000"),
    ("EQ_ONU", "Supply, install & configure ONU", "pcs", "14500"),
    ("EQ_AP", "Supply, install & configure access point", "pcs", "38000"),
]


class Command(BaseCommand):
    help = "Create regions/counties, checklists, rate card and project settings if missing."

    @transaction.atomic
    def handle(self, *args, **opts):
        for c in COUNTIES:
            County.objects.get_or_create(name=c)
        # Only seed a region list when that kind has none yet, so edits made in Settings are kept.
        for kind, regions in (("admin", ADMIN_REGIONS), ("kplc", KPLC_REGIONS)):
            if not Region.objects.filter(kind=kind).exists():
                for name in regions:
                    Region.objects.create(kind=kind, name=name)
        for kind, name, items in (("pre_commissioning", "Pre-commissioning checklist", PRE_COMMISSIONING),
                                  ("commissioning", "Commissioning checklist", COMMISSIONING)):
            if not ChecklistTemplate.objects.filter(kind=kind).exists():
                t = ChecklistTemplate.objects.create(kind=kind, name=name, version=1, active=True)
                ChecklistItem.objects.bulk_create(
                    [ChecklistItem(template=t, order=i + 1, section=s, text=x) for i, (s, x) in enumerate(items)])
        for kind, name, items in (("preventive", "Hub site visit", PM_HUB_VISIT),
                                  ("preventive", "Fibre route patrol", PM_ROUTE_PATROL)):
            if not ChecklistTemplate.objects.filter(kind=kind, name=name).exists():
                t = ChecklistTemplate.objects.create(kind=kind, name=name, version=1, active=True)
                ChecklistItem.objects.bulk_create(
                    [ChecklistItem(template=t, order=i + 1, section=s, text=x) for i, (s, x) in enumerate(items)])
        for priority, resp, restore, notes in SLA_DEFAULTS:
            SlaPolicy.objects.get_or_create(priority=priority, defaults={
                "response_minutes": resp, "restore_minutes": restore, "notes": notes})
        if not MaintenancePlan.objects.exists():
            MaintenancePlan.objects.create(
                name="Quarterly hub site visit", frequency_days=90,
                checklist=ChecklistTemplate.objects.get(kind="preventive", name="Hub site visit"),
                description="Power, UPS, OLT/WAC health, configuration backup, sample institutions.")
            MaintenancePlan.objects.create(
                name="Monthly fibre route patrol", frequency_days=30,
                checklist=ChecklistTemplate.objects.get(kind="preventive", name="Fibre route patrol"),
                description="Walk/drive the route; check markers, manholes, aerial sections and third-party works.")
        for code, desc, unit, rate in RATES:
            RateItem.objects.get_or_create(code=code, defaults={"description": desc, "unit": unit, "rate": Decimal(rate)})
        ProjectSettings.load()
        self.stdout.write(self.style.SUCCESS(
            f"Defaults ready: {County.objects.count()} counties, {Region.objects.count()} regions, {ChecklistTemplate.objects.count()} checklists, "
            f"{RateItem.objects.count()} rate items."))
