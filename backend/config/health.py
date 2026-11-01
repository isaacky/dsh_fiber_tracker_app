"""GET /api/health/ — for uptime monitors and the deploy script. No login needed."""
from django.db import connection
from django.http import JsonResponse
from django.utils import timezone


def health(request):
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        db = "ok"
    except Exception:  # report, don't raise: the monitor wants a status, not a traceback
        db = "down"
    return JsonResponse({"status": "ok" if db == "ok" else "error", "database": db,
                         "time": timezone.now().isoformat()}, status=200 if db == "ok" else 503)
