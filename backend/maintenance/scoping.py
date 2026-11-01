from django.db.models import Q

from accounts.permissions import role_of

MAINT_ADMIN = ("pm", "noc")
FIELD_ROLES = ("technician", "supervisor", "subcontractor")
ASSIGNABLE_ROLES = ("technician", "supervisor", "subcontractor", "noc", "pm")


def tickets_for(user):
    from .models import Ticket

    qs = Ticket.objects.all()
    if role_of(user) in MAINT_ADMIN:
        return qs
    if role_of(user) in FIELD_ROLES:
        return qs.filter(assigned_to=user)
    return qs.none()


def visits_for(user):
    from .models import MaintenanceVisit

    qs = MaintenanceVisit.objects.all()
    if role_of(user) in MAINT_ADMIN:
        return qs
    if role_of(user) in FIELD_ROLES:
        return qs.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True, hub__supervisor=user))
    return qs.none()
