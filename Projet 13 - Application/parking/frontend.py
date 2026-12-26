"""Éléments d'interface Streamlit : accueil, fiche structurée du modèle et export d'une sélection."""

from __future__ import annotations

import streamlit as st

from parking.exports import VALIDATION, pdf_export, results_zip
from parking.model_info import (
    MODEL_BINARY,
    MODEL_DOC,
    PRESENCE_WARNING,
    SYNTHETIC_WARNING,
    VERSION,
    inspect_classifier_binary,
    read_model_info,
    read_model_limits,
)


def _format_metric(value) -> str:
    return f"{float(value):.2f}".replace(".", ",") if isinstance(value, (int, float)) and not isinstance(value, bool) else "—"


def render_home():
    st.subheader("Bienvenue")
    st.write(
        "Cette application lit le plan d’un niveau (DXF ou DWG), repère les obstacles "
        "et propose des implantations de places de parking à comparer."
    )
    st.markdown(
        "1. Choisissez un plan dans le menu de gauche, ou importez le vôtre.\n"
        "2. Vérifiez les unités, les calques et les dimensions.\n"
        "3. Cliquez sur **Générer les variantes**.\n"
        "4. Comparez les résultats dans **Implantations** et **Comparaison**.\n"
        "5. Téléchargez les variantes retenues dans **Exports**."
    )
    st.markdown("**Limites et validation**")
    st.write(
        "L’étude porte sur un seul niveau en 2D. La détection des formes et le calcul "
        "peuvent se tromper. " + VALIDATION
    )
    st.caption(f"Version de l’application : {VERSION}")

    try:
        info = read_model_info()
    except ValueError as error:
        st.warning(str(error))
        return

    classifier = inspect_classifier_binary(info, MODEL_BINARY)
    st.markdown("**Modèle de reconnaissance des formes**")
    if info is None:
        st.caption(
            f"Fiche du modèle non disponible sur cette installation ({classifier['detail']}). "
            "Lorsque la détection OpenCV est activée, seules les règles géométriques sont utilisées."
        )
        return

    donnees = info.get("donnees") if isinstance(info.get("donnees"), dict) else {}
    metriques = info.get("metriques") if isinstance(info.get("metriques"), dict) else {}
    global_m = metriques.get("global") if isinstance(metriques.get("global"), dict) else {}
    par_classe = metriques.get("par_classe") if isinstance(metriques.get("par_classe"), dict) else {}

    status_label = (
        "Classifieur binaire disponible"
        if classifier["disponible"]
        else f"Modèle non disponible ({classifier['detail']})"
    )
    st.write(
        f"Version du modèle : **{info.get('version', 'non renseignée')}** · "
        f"Date : **{info.get('date', 'non renseignée')}** · "
        f"Algorithme : **{info.get('algorithme', 'non renseigné')}** · "
        f"État : **{status_label}**."
    )
    if donnees:
        st.caption(
            f"Données synthétiques : {donnees.get('nb_entrainement', '—')} formes d’entraînement · "
            f"{donnees.get('nb_test', '—')} formes de test · graine {donnees.get('graine', '—')}."
        )

    rows = []
    if global_m:
        rows.append(
            {
                "Classe": "Global",
                "Précision": _format_metric(global_m.get("precision")),
                "Rappel": _format_metric(global_m.get("rappel")),
                "F1": _format_metric(global_m.get("f1")),
            }
        )
    for cls_name, cls_metrics in par_classe.items():
        if isinstance(cls_metrics, dict):
            rows.append(
                {
                    "Classe": str(cls_name),
                    "Précision": _format_metric(cls_metrics.get("precision")),
                    "Rappel": _format_metric(cls_metrics.get("rappel")),
                    "F1": _format_metric(cls_metrics.get("f1")),
                }
            )
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")

    documented_limits = read_model_limits(MODEL_DOC)
    st.caption(SYNTHETIC_WARNING + " " + PRESENCE_WARNING)
    if documented_limits:
        for item in documented_limits:
            st.caption(f"• {item}")
    else:
        st.caption("Limites détaillées du modèle (docs/modele.md) non disponibles avant assemblage de la branche opencv.")


def render_selection(analysis, token):
    """Exporter les variantes cochées, dans l'ordre affiché."""
    by_title = {layout.title: layout for layout in analysis.layouts}
    chosen = st.multiselect(
        "Variantes à exporter",
        list(by_title),
        default=list(by_title),
        key=f"export_choice-{token[1]}",
    )
    if not chosen:
        st.info("Choisissez au moins une variante.")
        return
    selected = tuple(by_title[title] for title in by_title if title in chosen)
    key = (token, tuple(item.id for item in selected))
    if st.session_state.get("choice_token") != key:
        st.session_state.update(
            choice_zip=results_zip(analysis, selected),
            choice_pdf=pdf_export(analysis, selected),
            choice_token=key,
        )
    left, right = st.columns(2)
    left.download_button(
        f"ZIP des variantes choisies ({len(selected)})",
        st.session_state.choice_zip,
        "Selection - Projet 13.zip",
        mime="application/zip",
        width="stretch",
        key="choice_zip_button",
        on_click="ignore",
    )
    right.download_button(
        f"PDF des variantes choisies ({len(selected)})",
        st.session_state.choice_pdf,
        "Selection - Projet 13.pdf",
        mime="application/pdf",
        width="stretch",
        key="choice_pdf_button",
        on_click="ignore",
    )
