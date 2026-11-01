"""Every notification the system sends, who can receive it and the default channels.

In-app notifications are always on. Email and SMS can be switched per event by each user
(Notifications page); these are the defaults. SMS is kept for things that need action today.
"""

EVENTS = {
    # build
    "log_rejected": {"label": "My daily build log was rejected", "roles": ("pm", "supervisor", "subcontractor"),
                     "email": True, "sms": True},
    "logs_pending": {"label": "Daily summary: build logs waiting for my approval", "roles": ("pm", "supervisor"),
                     "email": True, "sms": False},
    # quality
    "hub_ready_precommissioning": {"label": "Hub fully built — ready for pre-commissioning",
                                   "roles": ("pm", "inspector", "supervisor"), "email": True, "sms": True},
    "hub_ready_commissioning": {"label": "Hub pre-commissioned — ready for commissioning",
                                "roles": ("pm", "inspector"), "email": True, "sms": True},
    "inspection_failed": {"label": "An inspection on my hub failed", "roles": ("pm", "supervisor", "subcontractor"),
                          "email": True, "sms": True},
    # money
    "hub_ready_invoice": {"label": "Hub commissioned — ready to invoice", "roles": ("pm", "finance"),
                          "email": True, "sms": False},
    "invoice_submitted": {"label": "Invoice submitted for approval", "roles": ("icta", "pm"), "email": True, "sms": False},
    "invoice_approved": {"label": "Invoice approved by ICTA", "roles": ("pm", "finance"), "email": True, "sms": True},
    "invoice_rejected": {"label": "Invoice rejected by ICTA", "roles": ("pm", "finance"), "email": True, "sms": True},
    "invoice_paid": {"label": "Invoice marked as paid", "roles": ("pm", "finance"), "email": True, "sms": False},
    # maintenance
    "ticket_urgent": {"label": "P1 / P2 fault ticket raised", "roles": ("pm", "noc"), "email": True, "sms": True,
                      "urgent": True},
    "ticket_assigned": {"label": "Fault ticket assigned to me",
                        "roles": ("technician", "supervisor", "subcontractor", "pm", "noc"),
                        "email": True, "sms": True, "urgent": True},
    "ticket_resolved": {"label": "Fault ticket restored — waiting to be closed", "roles": ("pm", "noc"),
                        "email": True, "sms": False},
    "sla_warning": {"label": "Fault ticket close to or past its SLA target",
                    "roles": ("pm", "noc", "technician", "supervisor", "subcontractor"),
                    "email": True, "sms": True, "urgent": True},
    # other
    "test": {"label": "Test message", "roles": "*", "email": True, "sms": True, "urgent": True, "hidden": True},
}


def events_for_role(role):
    return [(code, e) for code, e in EVENTS.items()
            if not e.get("hidden") and (e["roles"] == "*" or role in e["roles"])]
