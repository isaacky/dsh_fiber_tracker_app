"""Things the server setup relies on: the health check and the scheduler."""
import io

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


def test_health_needs_no_login():
    r = APIClient().get("/api/health/")
    assert r.status_code == 200 and r.json()["database"] == "ok"


def test_scheduler_runs_every_job_once(settings):
    settings.NOTIFICATIONS_ASYNC = False
    call_command("setup_defaults", verbosity=0)
    out = io.StringIO()
    call_command("run_scheduler", "--once", stdout=out, stderr=out)
    text = out.getvalue()
    assert "failed" not in text, text
    assert "SLA warnings" in text  # run_notifications ran
