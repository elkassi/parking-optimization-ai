from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from shapely.geometry import GeometryCollection

from parking import view as parking_view
from parking.cad import load_plan
from parking.models import Settings


@dataclass(frozen=True)
class VueComparaison:
    titre: str
    mode: str
    bornes: tuple[float, float, float, float]
    legende: list[dict[str, str]]
    totaux: dict[str, int]
    alertes_manuelles: int
    annotations_disponibles: bool
    objet_vue: object


def _bornes_communes(geometries: Iterable) -> tuple[float, float, float, float]:
    bounds = [g.bounds for g in geometries if g is not None and not g.is_empty]
    if not bounds:
        return (0.0, 0.0, 1.0, 1.0)
    return (
        min(b[0] for b in bounds),
        min(b[1] for b in bounds),
        max(b[2] for b in bounds),
        max(b[3] for b in bounds),
    )


def construire_vues_avant_apres(
    plan_name: str,
    raw_dxf: bytes,
    base_settings: Settings,
    annotations: list | None = None,
    disposition: str = "cote_a_cote",
) -> dict:
    """Prepare sans/avec detection views with shared bounds and no mutation."""
    if disposition not in {"cote_a_cote", "bascule"}:
        raise ValueError(f"Disposition non supportee : {disposition}")

    s_sans = Settings(
        vision=False,
        variants=base_settings.variants,
        min_pmr=base_settings.min_pmr,
    )
    s_avec = Settings(
        vision=True,
        variants=base_settings.variants,
        min_pmr=base_settings.min_pmr,
    )

    plan_sans = load_plan(plan_name, raw_dxf, s_sans)
    plan_avec = load_plan(plan_name, raw_dxf, s_avec)

    geoms = [plan_sans.boundary, plan_avec.boundary]
    geoms.extend(f.geometry for f in plan_sans.features)
    geoms.extend(f.geometry for f in plan_avec.features)
    bornes = _bornes_communes(geoms)

    legende = [
        {"categorie": "calque_explicite", "style": "plein-trait-hachure-45"},
        {"categorie": "detection_opencv", "style": "pointille-croix"},
        {"categorie": "zone_a_verifier", "style": "double-contour-alerte"},
        {"categorie": "ecart_ou_omission", "style": "losange-marqueur"},
    ]

    def _vue(plan, mode: str) -> VueComparaison:
        inferees = [f for f in plan.features if getattr(f, "inferred", False)]
        explicites = [f for f in plan.features if not getattr(f, "inferred", False)]
        collection = GeometryCollection(
            [f.geometry for f in plan.features if not f.geometry.is_empty]
        )
        builder = getattr(parking_view, "build_scene", None) or getattr(
            parking_view, "make_figure", None
        )
        objet_vue = builder(collection, bounds=bornes) if callable(builder) else collection
        return VueComparaison(
            titre=f"{plan_name} — {mode}",
            mode=mode,
            bornes=bornes,
            legende=legende,
            totaux={
                "calques_explicites": len(explicites),
                "detections_opencv": len(inferees),
                "total_objets": len(plan.features),
            },
            alertes_manuelles=len(plan.unclassified_layers),
            annotations_disponibles=bool(annotations),
            objet_vue=objet_vue,
        )

    return {
        "disposition": disposition,
        "bornes_communes": bornes,
        "sans_detection": _vue(plan_sans, "sans_detection"),
        "avec_detection": _vue(plan_avec, "avec_detection"),
        "exactitude_mesurable": bool(annotations),
    }