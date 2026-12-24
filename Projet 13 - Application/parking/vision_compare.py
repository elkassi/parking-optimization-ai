from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import plotly.graph_objects as go

from evaluer_vision import ObjetAnnote, evaluer_detections, predictions_opencv

from parking import view as parking_view
from parking.cad import load_plan
from parking.models import Analysis, Settings


@dataclass(frozen=True)
class VueComparaison:
    titre: str
    mode: str
    bornes: tuple[float, float, float, float]
    legende: list[dict[str, str]]
    totaux: dict[str, int]
    alertes_manuelles: int
    annotations_disponibles: bool
    objet_vue: go.Figure
    calques_a_verifier: tuple[str, ...]
    evaluation: dict | None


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
    annotations: list[ObjetAnnote] | None = None,
    disposition: str = "cote_a_cote",
) -> dict:
    """Prepare sans/avec detection views with shared bounds and no mutation."""
    if disposition not in {"cote_a_cote", "bascule"}:
        raise ValueError(f"Disposition non supportee : {disposition}")

    s_sans = base_settings.model_copy(update={"vision": False})
    s_avec = base_settings.model_copy(update={"vision": True})
    plan_sans = load_plan(plan_name, raw_dxf, s_sans)
    plan_avec = load_plan(plan_name, raw_dxf, s_avec)

    geoms = [plan_sans.boundary, plan_avec.boundary]
    geoms.extend(f.geometry for f in plan_sans.features)
    geoms.extend(f.geometry for f in plan_avec.features)
    bornes = _bornes_communes(geoms)

    xmin, ymin, xmax, ymax = bornes
    marge = max(xmax - xmin, ymax - ymin) * 0.05

    def _vue(plan, mode: str, settings: Settings) -> VueComparaison:
        predictions = predictions_opencv(plan)
        evaluation = None
        # Même cadrage et même échelle, y compris si les deux légendes diffèrent.
        figure = parking_view.plot(Analysis(plan, settings, plan.boundary, (), 0))
        figure.update_layout(height=375, showlegend=False, hovermode="closest", dragmode=False)
        figure.update_xaxes(range=[xmin - marge, xmax + marge], fixedrange=True, constrain="domain")
        figure.update_yaxes(range=[ymin - marge, ymax + marge], fixedrange=True, constrain="domain")
        legende = [{"categorie": "calque_explicite", "style": "trait continu"}]

        def reperes(objets, categorie, symbole, couleur):
            if not objets:
                return
            points = [objet.geometry.representative_point() for objet in objets]
            figure.add_trace(go.Scatter(
                name=categorie, x=[p.x for p in points], y=[p.y for p in points],
                mode="markers", marker=dict(symbol=symbole, color=couleur, size=11, line_width=2),
                text=[f"{o.classe} · {o.id}" for o in objets],
                hovertemplate=categorie + " · %{text}<extra></extra>",
            ))
            legende.append({"categorie": categorie, "style": symbole})

        reperes(predictions, "OpenCV", "circle-open", "#00665C")
        if annotations:
            evaluation = evaluer_detections(predictions, annotations)
            matches = evaluation["appariements"]
            matched = {pair["prediction_id"] for pair in matches}
            found = {pair["verite_terrain_id"] for pair in matches}
            reperes([p for p in predictions if p.id not in matched], "Erreur", "x", "#A22624")
            reperes([a for a in annotations if a.id not in found], "Omission", "diamond-open", "#995000")
        return VueComparaison(
            titre=f"{plan_name} — {mode}",
            mode=mode,
            bornes=bornes,
            legende=legende,
            totaux={
                "calques_explicites": len(plan.features) - len(predictions),
                "detections_opencv": len(predictions),
                "total_objets": len(plan.features),
            },
            alertes_manuelles=len(plan.unclassified_layers),
            annotations_disponibles=bool(annotations),
            objet_vue=figure,
            calques_a_verifier=tuple(plan.unclassified_layers),
            evaluation=evaluation,
        )

    return {
        "disposition": disposition,
        "bornes_communes": bornes,
        "sans_detection": _vue(plan_sans, "sans_detection", s_sans),
        "avec_detection": _vue(plan_avec, "avec_detection", s_avec),
        "exactitude_mesurable": bool(annotations),
    }