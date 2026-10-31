"""Row-level scoping: which hubs a user may see."""
from accounts.models import Role
from accounts.permissions import role_of

from .models import Hub


def hubs_for(user, qs=None):
    qs = Hub.objects.all() if qs is None else qs
    role = role_of(user)
    if role == Role.SUBCONTRACTOR:
        return qs.filter(subcontractor_id=user.subcontractor_id) if user.subcontractor_id else qs.none()
    if role == Role.SUPERVISOR:
        return qs.filter(supervisor=user)
    return qs


def filter_by_hub_scope(user, qs, hub_field="hub"):
    """Restrict any queryset that has a FK to Hub."""
    role = role_of(user)
    if role == Role.SUBCONTRACTOR:
        if not user.subcontractor_id:
            return qs.none()
        return qs.filter(**{f"{hub_field}__subcontractor_id": user.subcontractor_id})
    if role == Role.SUPERVISOR:
        return qs.filter(**{f"{hub_field}__supervisor": user})
    return qs
