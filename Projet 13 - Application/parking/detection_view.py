"""Comparaison d'un plan lu sans et avec la détection OpenCV."""
import streamlit as st

from evaluer_vision import GT_PATH, PLAN_PATH, charger_verite_terrain

from .models import PlanError
from .vision_compare import construire_vues_avant_apres


def _annotations(contents, units):
    # Un homonyme importé ne doit jamais hériter des résultats du plan de démo.
    if units in ("auto", "m") and PLAN_PATH.is_file() and GT_PATH.is_file():
        if contents == PLAN_PATH.read_bytes():
            return charger_verite_terrain()
    return None


def render(analysis, filename, contents):
    if not st.toggle("Comparer sans et avec détection", key="compare_detection"):
        return
    try:
        annotations = _annotations(contents, analysis.settings.units)
    except (OSError, ValueError, KeyError, TypeError):
        annotations = None
        st.warning("Annotations du plan de démonstration illisibles.")
    try:
        vues = construire_vues_avant_apres(filename, contents, analysis.settings, annotations)
    except PlanError as error:
        st.warning(f"Comparaison impossible : {error}")
        return

    if annotations:
        st.caption("Hypothèses OpenCV uniquement, comparées aux annotations du plan test "
                   "avec un recouvrement IoU ≥ 50 %. Cercle vert = détection, croix rouge = erreur, "
                   "losange brun = omission.")
    else:
        st.caption("Cercles verts : hypothèses OpenCV à vérifier. Sans annotations de référence, "
                   "la précision de ce plan ne peut pas être mesurée.")
    modes = (("Sans détection", "sans_detection"), ("Avec OpenCV", "avec_detection"))
    for column, (label, mode) in zip(st.columns(2), modes):
        vue = vues[mode]
        with column:
            st.markdown(f"**{label}**")
            st.plotly_chart(vue.objet_vue, width="stretch", key=f"detection-{mode == 'avec_detection'}",
                            config={"displayModeBar": False})
            st.caption(f"{vue.totaux['calques_explicites']} élément(s) lus sur les calques ou blocs · "
                       f"{vue.totaux['detections_opencv']} hypothèse(s) OpenCV à vérifier")
            if vue.evaluation:
                total = vue.evaluation["total"]
                st.markdown(f"**{total['correctes']} correctes** · {total['erronees']} erronées · "
                            f"{total['manquees']} manquées")
            if vue.calques_a_verifier:
                st.caption("Calques à vérifier : " + ", ".join(vue.calques_a_verifier))
