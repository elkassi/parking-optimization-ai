"""Catalogue en lecture seule du studio Parkform."""

from importlib.util import find_spec
from typing import Literal

from fastapi import APIRouter, Query

from . import catalog, history
from .dvc_status import dataset_status
from .suivi_application import EXPERIMENT, _disabled

router = APIRouter()


@router.get("/catalog")
def catalog_page(
    section: Literal["studies", "plans", "versions"] = "studies",
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0, le=2**63 - 1),
):
    """Consulter une page sans créer de base ni charger la géométrie des études."""
    try:
        db = catalog.counts()
        db["status"] = "disponible" if history.database_path().is_file() else "vide"
        total = db[{"studies": "analyses", "plans": "plans", "versions": "jeux"}[section]]
        items = []
        if offset < total:
            if section == "studies":
                items = history.list_analyses(limit, offset)
            elif section == "plans":
                items = catalog.list_plans(limit, offset)
            else:
                items = catalog.list_versions(limit, offset)
                for version in items:
                    version["plans"] = catalog.version_plans(version["version_dvc"])
    except history.HistoryError:
        # Le diagnostic DVC doit rester lisible même si SQLite est indisponible.
        db = dict(status="indisponible", plans=None, jeux=None, analyses=None, variantes=None)
        total, items = None, []
    page = dict(section=section, offset=offset, limit=limit, total=total, items=items, sqlite=db)
    if section == "versions":
        status = "disponible" if find_spec("mlflow") else "indisponible"
        page["mlflow"] = dict(status="désactivé" if _disabled() else status, experiment=EXPERIMENT)
        page["dvc"] = dataset_status()
    return page
