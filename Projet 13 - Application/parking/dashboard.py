"""Tableau de bord de l'étude courante."""
import plotly.graph_objects as go
import streamlit as st

from .exports import VALIDATION, results_zip

GREEN, LIGHT = "#226759", "#8CC5B5"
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


def render(analysis, token):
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
        for start in range(0, len(METRICS), 2):
            for column, (title, key) in zip(st.columns(2), METRICS[start:start + 2]):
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
