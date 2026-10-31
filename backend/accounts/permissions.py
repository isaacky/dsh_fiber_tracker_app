"""Role-based access.

Every API view declares which roles may read and which may write:

    read_roles = "*"                      # any signed-in user
    write_roles = ("pm",)                 # create / update / delete
    action_roles = {"approve": ("pm", "supervisor")}   # per custom action

Row-level scoping (e.g. a subcontractor only sees its own hubs) is done in each
view's get_queryset via network.scoping.
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission


def role_of(user):
    return user.effective_role


def can_see_costs(user):
    return bool(user and user.is_authenticated and user.can_see_costs)


class RoleAccess(BasePermission):
    message = "Your role does not allow this action."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        role = role_of(user)
        action = getattr(view, "action", None)
        action_roles = getattr(view, "action_roles", None) or {}
        if action in action_roles:
            roles = action_roles[action]
        elif request.method in SAFE_METHODS:
            roles = getattr(view, "read_roles", "*")
        else:
            roles = getattr(view, "write_roles", ("pm",))
        return roles == "*" or role in roles


class CostFieldsMixin:
    """Serializer mixin: drop `cost_fields` for users who may not see internal costs."""

    cost_fields = ()

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request is not None and not can_see_costs(request.user):
            for name in self.cost_fields:
                fields.pop(name, None)
        return fields
