"""Graphique comparatif Plotly réutilisable (V2 vs moteur amélioré).

Ce module est indépendant de ``app.py`` afin que la branche ``frontend``
puisse l'intégrer directement via ``st.plotly_chart(build_comparison_figure(data))``.
"""
from __future__ import annotations

import json
from pathlib import Path

import plotly.graph_objects as go
from plotly.subplots import make_subplots

COLOR_V2 = "#64748b"
COLOR_IMPROVED = "#0f766e"
COLOR_INFEASIBLE = "#b91c1c"


def _trial_metric(trial: dict, key: str) -> float | None:
    if not trial.get("faisable"):
        return None
    if key == "capacite":
        return float(trial["meilleure_capacite"])
    if key == "score":
        return float(trial["meilleur_score_sur_100"]) if trial.get("meilleur_score_sur_100") is not None else None
    if key == "temps":
        return float(trial["temps_calcul_s"])
    if key == "surface_libre":
        variants = trial.get("variantes") or []
        if not variants:
            return None
        best = max(variants, key=lambda v: (v["capacite"], v["score_sur_100"]))
        return float(best["indicateurs"]["surface_libre_m2"])
    if key == "circulation":
        variants = trial.get("variantes") or []
        if not variants:
            return None
        best = max(variants, key=lambda v: (v["capacite"], v["score_sur_100"]))
        return float(best["circulation_sur_100"])
    return None


def _hover_label(version_label: str, trial: dict) -> str:
    if not trial.get("faisable"):
        return f"{version_label} · {trial['angle_deg']}°<br><b>Sans solution</b>"
    cap_profiles = ", ".join(trial.get("meilleure_capacite_profils") or [])
    score_profiles = ", ".join(trial.get("meilleur_score_profils") or [])
    return (
        f"{version_label} · {trial['angle_deg']}°<br>"
        f"Capacité max : {trial['meilleure_capacite']} places ({cap_profiles or '-'})<br>"
        f"Meilleur score : {trial['meilleur_score_sur_100']:.2f} / 100 ({score_profiles or '-'})<br>"
        f"Temps : {trial['temps_calcul_s']:.2f} s"
    )


def build_comparison_figure(comparison: dict) -> go.Figure:
    """Construit un graphique Plotly 2x2 comparant la V2 et le moteur amélioré."""
    v2_trials = comparison["v2"]["essais"]
    new_trials = comparison["ameliore"]["essais"]
    angles = [f"{t['angle_deg']}°" for t in v2_trials]
    params = comparison.get("parametres_communs", {})
    plan_name = comparison.get("fichier", "plan")

    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=(
            "Capacité maximale (places)",
            "Meilleur score global (/100)",
            "Surface libre · variante max capacité (m²)",
            "Temps de calcul total par angle (s)",
        ),
        vertical_spacing=0.16,
        horizontal_spacing=0.10,
    )

    panels = (
        (1, 1, "capacite", "Places"),
        (1, 2, "score", "Score /100"),
        (2, 1, "surface_libre", "Surface (m²)"),
        (2, 2, "temps", "Temps (s)"),
    )
    for row, col, key, ytitle in panels:
        show_legend = row == 1 and col == 1
        fig.add_trace(
            go.Bar(
                name="V2 (pas 0,50 m)",
                legendgroup="v2",
                showlegend=show_legend,
                x=angles,
                y=[_trial_metric(t, key) for t in v2_trials],
                marker_color=COLOR_V2,
                hovertext=[_hover_label("V2", t) for t in v2_trials],
                hoverinfo="text",
                text=[
                    "Sans sol." if not t.get("faisable")
                    else (f"{_trial_metric(t, key):.0f}" if key == "capacite" else f"{_trial_metric(t, key):.2f}")
                    for t in v2_trials
                ],
                textposition="outside",
            ),
            row=row,
            col=col,
        )
        fig.add_trace(
            go.Bar(
                name="Amélioré (pas 0,25 m)",
                legendgroup="ameliore",
                showlegend=show_legend,
                x=angles,
                y=[_trial_metric(t, key) for t in new_trials],
                marker_color=COLOR_IMPROVED,
                hovertext=[_hover_label("Amélioré", t) for t in new_trials],
                hoverinfo="text",
                text=[
                    "Sans sol." if not t.get("faisable")
                    else (f"{_trial_metric(t, key):.0f}" if key == "capacite" else f"{_trial_metric(t, key):.2f}")
                    for t in new_trials
                ],
                textposition="outside",
            ),
            row=row,
            col=col,
        )
        fig.update_yaxes(title_text=ytitle, row=row, col=col)

    infeasible_notes = []
    for label, trials in (("V2", v2_trials), ("Amélioré", new_trials)):
        bad = [f"{t['angle_deg']}°" for t in trials if not t.get("faisable")]
        if bad:
            infeasible_notes.append(f"{label} sans solution : {', '.join(bad)}")

    subtitle = (
        f"Plan : {plan_name} · min_pmr={params.get('min_pmr', '?')} · "
        f"solve_seconds={params.get('solve_seconds', '?')} s"
    )
    if infeasible_notes:
        subtitle += " · " + " | ".join(infeasible_notes)

    fig.update_layout(
        title=dict(text=f"Comparaison OR-Tools : V2 vs moteur amélioré<br><sup>{subtitle}</sup>"),
        barmode="group",
        template="plotly_white",
        height=680,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=105, b=55, l=60, r=30),
    )
    return fig


def export_comparison_chart(comparison: dict, output_dir: Path, stem: str = "comparaison_v2_vs_ameliore") -> tuple[Path, Path]:
    """Sauvegarde le graphique HTML autonome et le JSON des données."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    fig = build_comparison_figure(comparison)
    html_path = output_dir / f"{stem}.html"
    json_path = output_dir / f"{stem}.json"
    fig.write_html(str(html_path), include_plotlyjs="cdn")
    payload = {
        **comparison,
        "plotly_figure": fig.to_plotly_json(),
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return html_path, json_path
