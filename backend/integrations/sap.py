"""SAP S/4HANA connector (phase 2).

Until SAP_BASE_URL is configured, materials and stock issues are loaded by CSV
upload. When the connection is ready, `sync_materials` and `sync_goods_issues`
fetch the same data over OData and feed it to the *same* importers used for CSV,
so validation and mapping rules stay in one place.

Planned S/4HANA OData services (confirm names/versions with the SAP Basis team):
  * Material master:  API_PRODUCT_SRV  (A_Product, A_ProductDescription, A_ProductValuation)
  * Goods movements:  API_MATERIAL_DOCUMENT_SRV  (A_MaterialDocumentItem, movement types 201/261/221)
Run from cron / Celery beat:  python manage.py sync_sap --since 2026-10-01
"""
from django.conf import settings

from fieldwork.models import Source

from .importers import run_import
from .models import ImportKind


class SapNotConfigured(Exception):
    pass


class SapClient:
    def __init__(self):
        cfg = settings.SAP
        if not cfg.get("BASE_URL"):
            raise SapNotConfigured("SAP_BASE_URL is not set — use CSV uploads.")
        import requests  # imported lazily so CSV-only installs don't need network access

        self.cfg = cfg
        self.session = requests.Session()
        self.session.auth = (cfg["USER"], cfg["PASSWORD"])
        self.session.headers.update({"Accept": "application/json"})
        if cfg.get("CLIENT"):
            self.session.params = {"sap-client": cfg["CLIENT"]}

    def _get_all(self, path, params):
        url = f"{self.cfg['BASE_URL'].rstrip('/')}/{path}"
        out = []
        while url:
            r = self.session.get(url, params=params, timeout=self.cfg["TIMEOUT"])
            r.raise_for_status()
            d = r.json().get("d", {})
            out.extend(d.get("results", []))
            url, params = d.get("__next"), None
        return out

    def material_rows(self):
        """Map SAP products to the materials CSV row shape. TODO: confirm field mapping with SAP team."""
        raise NotImplementedError("Field mapping to be agreed with the SAP team (see module docstring).")

    def goods_issue_rows(self, since):
        """Map SAP material document items to the stock_issues CSV row shape."""
        raise NotImplementedError("Field mapping to be agreed with the SAP team (see module docstring).")


def is_configured():
    return bool(settings.SAP.get("BASE_URL"))


def sync_materials(user=None):
    return run_import(ImportKind.MATERIALS, SapClient().material_rows(), user=user, file_name="SAP", source=Source.SAP)


def sync_goods_issues(since, user=None):
    return run_import(ImportKind.STOCK_ISSUES, SapClient().goods_issue_rows(since), user=user,
                      file_name=f"SAP since {since}", source=Source.SAP)
