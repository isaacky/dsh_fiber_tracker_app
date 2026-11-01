from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    PM = "pm", "Project manager"
    SUPERVISOR = "supervisor", "Site supervisor"
    SUBCONTRACTOR = "subcontractor", "Subcontractor"
    INSPECTOR = "inspector", "Inspector (QA)"
    FINANCE = "finance", "Finance"
    ICTA = "icta", "ICTA (client)"
    NOC = "noc", "NOC / helpdesk"
    TECHNICIAN = "technician", "Maintenance technician"


# Roles that may see internal costs (material unit costs, labour rates, margins).
COST_ROLES = (Role.PM, Role.FINANCE)


class User(AbstractUser):
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.SUPERVISOR)
    subcontractor = models.ForeignKey(
        "network.Subcontractor",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="users",
        help_text="Required for users with the Subcontractor role.",
    )
    phone = models.CharField(max_length=30, blank=True)

    @property
    def effective_role(self):
        return Role.PM if self.is_superuser else self.role

    @property
    def can_see_costs(self):
        return self.effective_role in COST_ROLES

    def __str__(self):
        return self.get_full_name() or self.username
