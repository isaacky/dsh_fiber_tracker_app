"""Recording an installation from the field app (scanned serial number).

Safe to repeat: sending the same installation twice (an offline retry) returns the unit unchanged.
"""
from datetime import date as Date

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from network.models import Institution
from network.scoping import hubs_for

from .models import INSTALLED_STATUSES, Equipment, EquipmentStatus, EquipmentType
from .serials import clean_serial, serial_key

INSTALL_ROLES = ("pm", "supervisor", "subcontractor")


def _date(value):
    if not value:
        return timezone.localdate()
    try:
        d = value if isinstance(value, Date) else Date.fromisoformat(str(value)[:10])
    except ValueError:
        raise ValidationError({"installed_on": "Use a date like 2026-11-01."})
    if d > timezone.localdate():
        raise ValidationError({"installed_on": "The installation date cannot be in the future."})
    return d


def _coord(v):
    if v in (None, ""):
        return None
    try:
        return round(float(v), 6)
    except (TypeError, ValueError):
        return None


def lookup(user, raw):
    """What the app shows after a scan: is this unit known, where, and can this user install it?"""
    key = serial_key(raw)
    if not key:
        raise ValidationError({"serial": "Scan or type a serial number."})
    e = Equipment.objects.filter(serial_key=key).select_related("hub", "institution").first()
    if not e:
        return {"found": False, "serial": clean_serial(raw)}
    visible = hubs_for(user).filter(pk=e.hub_id).exists()
    out = {"found": True, "visible": visible, "serial": e.serial}
    if visible:
        out.update({"id": e.id, "type": e.type, "type_label": e.get_type_display(), "model": e.model,
                    "status": e.status, "status_label": e.get_status_display(), "hub": e.hub_id,
                    "hub_name": e.hub.name, "institution": e.institution_id,
                    "institution_name": e.institution.name if e.institution_id else None,
                    "installed_on": e.installed_on})
    return out


@transaction.atomic
def install(user, data):
    """data: serial, hub, type, model, institution?, installed_on?, latitude?, longitude?, notes?
    Returns (equipment, created)."""
    serial = clean_serial(data.get("serial"))
    if not serial:
        raise ValidationError({"serial": "Scan or type the serial number."})
    hub = hubs_for(user).filter(pk=data.get("hub")).first()
    if not hub:
        raise ValidationError({"hub": "Choose one of your hubs."})
    inst = None
    if data.get("institution"):
        inst = Institution.objects.filter(pk=data["institution"], hub=hub).first()
        if not inst:
            raise ValidationError({"institution": "That institution is not on this hub."})
    when = _date(data.get("installed_on"))
    lat, lng = _coord(data.get("latitude")), _coord(data.get("longitude"))
    notes = (data.get("notes") or "").strip()[:255]

    e = Equipment.objects.select_for_update().filter(serial_key=serial_key(serial)).first()
    if e:
        if e.status in INSTALLED_STATUSES:
            if e.hub_id == hub.id and e.institution_id == (inst.id if inst else e.institution_id):
                return e, False  # already recorded (e.g. sent twice from the phone)
            where = e.institution.name if e.institution_id else f"hub {e.hub.name}"
            raise ValidationError({"serial": f"{e.serial} is already installed at {where}. If it was moved, "
                                             "record it as a swap on a fault ticket or ask the PM."})
        if e.status in (EquipmentStatus.FAULTY, EquipmentStatus.RMA):
            raise ValidationError({"serial": f"{e.serial} is marked {e.get_status_display().lower()} and "
                                             "cannot be installed."})
        if e.hub_id != hub.id and not hubs_for(user).filter(pk=e.hub_id).exists():
            raise ValidationError({"serial": f"{e.serial} is stock booked to another hub. Ask the PM to move it."})
        etype = e.type
    else:
        etype = data.get("type")
        if etype not in EquipmentType.values:
            raise ValidationError({"type": "New unit: choose what it is (ONU, OLT, …)."})
        if not (data.get("model") or "").strip():
            raise ValidationError({"model": "New unit: enter the model."})
    if etype == EquipmentType.ONU and not inst:
        raise ValidationError({"institution": "Choose the institution this ONU is installed at."})

    created = e is None
    if created:
        e = Equipment(serial=serial, type=etype, model=data["model"].strip()[:120])
    elif (data.get("model") or "").strip() and not e.model:
        e.model = data["model"].strip()[:120]
    e.hub, e.institution = hub, inst
    e.status, e.installed_on, e.installed_by = EquipmentStatus.INSTALLED, when, user
    e.latitude, e.longitude = lat, lng
    if notes:
        e.notes = notes
    e.save()
    return e, created
