"""Comparaison d'un plan lu sans et avec la détection OpenCV."""
from dataclasses import replace

import streamlit as st

from .cad import load_plan
from .models import PlanError
from .view import plot


def render(analysis, filename, contents):
    if not st.toggle("Comparer sans et avec détection", key="compare_detection"):
        return
    for column, (label, vision) in zip(st.columns(2), (("Sans détection", False), ("Avec OpenCV", True))):
        with column:
            st.markdown(f"**{label}**")
            try:
                settings = analysis.settings.model_copy(update={"vision": vision})
                plan = load_plan(filename, contents, settings)
            except PlanError as error:
                st.warning(f"Lecture impossible dans ce mode : {error}")
                continue
            figure = plot(replace(analysis, plan=plan, layouts=()))
            st.plotly_chart(figure, width="stretch", key=f"detection-{vision}",
                            config={"displayModeBar": False})
            proposed = sum(feature.inferred for feature in plan.features)
            st.caption(f"{len(plan.features) - proposed} élément(s) lus sur les calques ou blocs · "
                       f"{proposed} hypothèse(s) OpenCV à vérifier")
