"""Tableau de bord de l'étude courante."""
import json
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from .comparison_chart import build_comparison_figure
from .exports import VALIDATION, results_zip
from .optimize import DEFAULT_GRID_STEP, V2_GRID_STEP

GREEN, LIGHT = "#226759", "#8CC5B5"
RESULTS = Path(__file__).resolve().parents[1] / "resultats"
METRICS = (
    ("Capacité (places)", "total"),
    ("Places PMR", "pmr"),
    ("Score global (/100)", "score_sur_100"),
    ("Circulation (/100)", "circulation_sur_100"),
    ("Trajet PMR moyen (m)", "marche_pmr_m"),
    ("Surface libre (m²)", "surface_libre_m2"),
)


def bar_chart(title, labels, values, color=GREEN):
    figure = go.Figure(go.Bar(
        x=labels, y=values, marker_color=color, cliponaxis=False, textposition="outside",
        text=["—" if v is None else f"{v:g}".replace(".", ",") for v in values],
    ))
    figure.update_layout(
        title=dict(text=title, font=dict(size=15)), height=280, margin=dict(l=8, r=8, t=56, b=8),
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF", separators=", ",
        yaxis=dict(rangemode="tozero", gridcolor="#E7ECE7"), xaxis=dict(type="category"),
    )
    return figure


def show(figure, key):
    st.plotly_chart(figure, width="stretch", key=key, config={"displayModeBar": False})


def _matches(comparison, digest, settings):
    """Un nom de plan peut être réutilisé. Vérifier les octets et les deux séries d'essais."""
    if comparison["plan_sha256"] != digest or not comparison["fichier"]:
        return False
    common = comparison["parametres_communs"]
    angles = common["angles"]
    if (not angles or len(set(angles)) != len(angles) or not set(angles) <= {0, 45, 60, 90}
            or common["min_pmr"] != settings.min_pmr or common["solve_seconds"] != settings.solve_seconds):
        return False
    for version, step in (("v2", V2_GRID_STEP), ("ameliore", DEFAULT_GRID_STEP)):
        series = comparison[version]
        if series["plan_sha256"] != digest or series["grid_step_m"] != step:
            return False
        if [t["angle_deg"] for t in series["essais"]] != angles:
            return False
        for trial in series["essais"]:
            expected = {**settings.model_dump(mode="json"), "angle": trial["angle_deg"]}
            # Avant l'ajout de cette option, le moteur ne testait qu'une seule allée.
            measured = {"multi_aisle": False, "adaptive_access": False, "circulation_retention": 95, **trial["parametres"]}
            if (trial["plan_sha256"] != digest or trial["grid_step_m"] != step
                    or measured != expected):
                return False
    return True


def _load_benchmark(directory, digest, settings):
    """Lire les mesures locales les plus récentes sans relancer le solveur."""
    latest = None
    if not digest:
        return None
    for path in directory.glob("comparaison_v2_vs_ameliore_*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not _matches(data, digest, settings):
                continue
            date = data["ameliore"]["genere_le"]
            if latest is None or date > latest["ameliore"]["genere_le"]:
                latest = data
        except (OSError, ValueError, KeyError, TypeError):
            # Le fichier peut être en cours d'écriture dans un autre terminal.
            continue
    return latest


def _mixed_rows(comparison):
    reference = max((trial["meilleure_capacite"] for trial in comparison["ameliore"]["essais"]
                     if trial["faisable"]), default=None)
    rows = []
    for trial in comparison.get("etude_mixte", []):
        left, right = trial["paire_angles"]
        valid = trial["valide"] and trial["capacite"] > 0
        rows.append({
            "Gauche / droite": f"{left}° / {right}°",
            "Résultat": "Réalisable" if valid else trial["statut"],
            "Places": trial["capacite"] if valid else None,
            "Écart (places)": trial["capacite"] - reference if valid and reference is not None else None,
            "PMR": trial["pmr"] if valid else None,
            "Score /100": trial["score_sur_100"] if valid else None,
            "Temps (s)": trial["temps_calcul_s"],
        })
    return rows


def _render_benchmark(settings, digest):
    st.subheader("OR-Tools · V2 et moteur amélioré")
    comparison = _load_benchmark(RESULTS, digest, settings)
    if comparison is None:
        st.caption("Aucune comparaison enregistrée pour ce plan et ces réglages. "
                   "Pour créer la référence, lancez comparer_ortools.py avec --compare-v2 et --plan. "
                   "Vérifiez le minimum PMR, la détection OpenCV, les dimensions et le mode de recherche des allées.")
        return
    try:
        figure = build_comparison_figure(comparison)
        mixed = _mixed_rows(comparison)
        date = comparison["ameliore"]["genere_le"][:16].replace("T", " ")
    except (KeyError, TypeError, ValueError, AttributeError):
        st.warning("Comparaison OR-Tools incomplète. Relancez comparer_ortools.py avec --compare-v2.")
        return
    angles = ", ".join(f"{angle}°" for angle in comparison["parametres_communs"]["angles"])
    live = "automatique" if settings.angle == "auto" else f"{settings.angle}°"
    mode = "plusieurs allées autorisées" if settings.multi_aisle else "une seule allée"
    st.caption(f"Essais enregistrés le {date} UTC · {comparison['fichier']} · {angles} · "
               f"{mode} · "
               f"minimum PMR {settings.min_pmr} · OpenCV {'activé' if settings.vision else 'désactivé'} · "
               f"limite de {settings.solve_seconds:g} s par résolution. "
               f"Les essais sont indépendants du filtre ci-dessus et de l’angle de l’étude ({live}).")
    for label, key in (("V2", "v2"), ("Moteur amélioré", "ameliore")):
        missing = [f"{t['angle_deg']}°" for t in comparison[key]["essais"] if not t["faisable"]]
        if missing:
            st.warning(f"{label} sans solution pour {', '.join(missing)}.")
    # Le titre et le contexte figurent déjà dans l'interface.
    figure.update_layout(title_text="", margin_t=50, margin_b=100, legend_y=-0.19, legend_x=0.5,
                         legend_xanchor="center", legend_yanchor="top")
    show(figure, "chart-ortools-v2")
    st.markdown("**Orientations mixtes par rangée**")
    if mixed:
        st.dataframe(mixed, hide_index=True, width="stretch")
        st.caption("Les paires d’angles sont testées sur une seule allée. "
                   "L’écart compare chaque paire à la meilleure capacité à angle unique du moteur amélioré. "
                   "Les places PMR restent à 90°. Le braquage entre rangées reste à valider.")
    else:
        st.caption("Ce rapport ne comporte aucun essai d’orientations mixtes.")


def render(analysis, token, *, plan_sha256=None):
    st.subheader("Profils A à D")
    by_title = {item.title: item for item in sorted(analysis.layouts, key=lambda x: x.profile)}
    # La clé suit l'étude : une nouvelle analyse repart avec toutes les variantes.
    chosen = st.multiselect("Variantes à comparer", list(by_title), default=list(by_title),
                            key=f"dashboard-{hash(token)}", placeholder="Choisissez une variante")
    selected = [by_title[title] for title in by_title if title in chosen]
    if not selected:
        st.info("Sélectionnez au moins une variante pour afficher les graphiques et l’export.")
    else:
        rows = [analysis.indicators(item) for item in selected]
        labels = [item.title for item in selected]
        metrics = METRICS
        if any(row["nb_allees"] > 1 for row in rows):
            metrics += (("Allées de stationnement", "nb_allees"), ("Longueur totale des axes (m)", "voie_m"))
        for start in range(0, len(metrics), 2):
            for column, (title, key) in zip(st.columns(2), metrics[start:start + 2]):
                with column:
                    show(bar_chart(title, labels, [row[key] for row in rows]), f"chart-{key}")
        export_token = (token, tuple(item.id for item in selected))
        if st.session_state.get("dashboard_token") != export_token:
            st.session_state.update(dashboard_bundle=results_zip(analysis, selected),
                                    dashboard_token=export_token)
        st.download_button(f"Exporter les variantes choisies ({len(selected)})",
                           st.session_state.dashboard_bundle, "Choix - Projet 13.zip",
                           mime="application/zip", type="primary", key="dashboard_zip", on_click="ignore")

    st.subheader("Angles testés")
    by_angle = {f"{trial['angle_deg']}°": trial for trial in analysis.trials}
    picked = st.multiselect("Angles à comparer", list(by_angle), default=list(by_angle),
                            key=f"angles-{hash(token)}", placeholder="Choisissez un angle")
    trials = [trial for label, trial in by_angle.items() if label in picked]
    if trials:
        show(bar_chart("Meilleure capacité trouvée par angle (places)",
                       [f"{trial['angle_deg']}°" for trial in trials],
                       [trial["meilleure_capacite"] for trial in trials], LIGHT), "chart-angles")
    else:
        st.info("Sélectionnez au moins un angle pour afficher le graphique.")
    for trial in trials:
        if not trial["meilleure_capacite"]:
            st.warning(f"{trial['angle_deg']}° : aucune solution réalisable trouvée.")
    st.metric("Durée du calcul", f"{analysis.elapsed:.1f} s".replace(".", ","))
    st.caption("Un angle n’est pas un profil : les profils A à D classent les variantes selon un objectif. "
               + VALIDATION)
    _render_benchmark(analysis.settings, plan_sha256)
