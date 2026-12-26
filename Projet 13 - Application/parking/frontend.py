"""Éléments d'interface : accueil, informations sur le modèle et export d'une sélection."""
import json
from pathlib import Path

import streamlit as st

from parking.exports import VALIDATION, pdf_export, results_zip

VERSION = "3.0.0-dev"
MODEL_INFO = Path(__file__).resolve().parents[1] / "models" / "shape_classifier.json"


def read_model_info(path=MODEL_INFO):
    """Retourner la fiche du modèle, None si absente, ValueError si illisible."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Fiche du modèle illisible.") from error
    if not isinstance(data, dict):
        raise ValueError("Fiche du modèle illisible.")
    return data


def render_home():
    st.subheader("Bienvenue")
    st.write("Cette application lit le plan d’un niveau (DXF ou DWG), repère les obstacles "
             "et propose des implantations de places de parking à comparer.")
    st.markdown(
        "1. Choisissez un plan dans le menu de gauche, ou importez le vôtre.\n"
        "2. Vérifiez les unités, les calques et les dimensions.\n"
        "3. Cliquez sur **Générer les variantes**.\n"
        "4. Comparez les résultats dans **Implantations** et **Comparaison**.\n"
        "5. Téléchargez les variantes retenues dans **Exports**."
    )
    st.markdown("**Limites**")
    st.write("L’étude porte sur un seul niveau en 2D. La détection des formes et le calcul "
             "peuvent se tromper. " + VALIDATION)
    try:
        info = read_model_info()
    except ValueError as error:
        st.warning(str(error))
        return
    if info is None:
        return
    st.markdown("**Modèle de reconnaissance des formes**")
    st.write(f"Version : {info.get('version', 'non renseignée')}. "
             f"Date : {info.get('date', 'non renseignée')}.")
    for label, key in (("Métriques mesurées", "metrics"), ("Limites du modèle", "limits")):
        if info.get(key):
            st.caption(label)
            st.write(info[key])


def render_selection(analysis, token):
    """Exporter les variantes cochées, dans l'ordre affiché."""
    by_title = {layout.title: layout for layout in analysis.layouts}
    chosen = st.multiselect("Variantes à exporter", list(by_title), default=list(by_title),
                            key=f"export_choice-{token[1]}")
    if not chosen:
        st.info("Choisissez au moins une variante.")
        return
    selected = tuple(by_title[title] for title in by_title if title in chosen)
    key = (token, tuple(item.id for item in selected))
    if st.session_state.get("choice_token") != key:
        st.session_state.update(choice_zip=results_zip(analysis, selected),
                                choice_pdf=pdf_export(analysis, selected), choice_token=key)
    left, right = st.columns(2)
    left.download_button(f"ZIP des variantes choisies ({len(selected)})", st.session_state.choice_zip,
                         "Selection - Projet 13.zip", mime="application/zip", width="stretch",
                         key="choice_zip_button", on_click="ignore")
    right.download_button(f"PDF des variantes choisies ({len(selected)})", st.session_state.choice_pdf,
                          "Selection - Projet 13.pdf", mime="application/pdf", width="stretch",
                          key="choice_pdf_button", on_click="ignore")
