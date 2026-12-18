"""Consultation des études SQLite, sans changer les paramètres du plan en cours."""

from datetime import datetime
import json

import streamlit as st

from .history import HistoryError, get_analysis, list_analyses


def _label(row: dict) -> str:
    local = datetime.fromisoformat(row["cree_le"]).astimezone()
    return f"{local:%d/%m/%Y %H:%M} · {row['fichier']} · {row['analyse_id'][:8]}"


@st.dialog("Historique local", width="large")
def show_history():
    try:
        page = st.session_state.get("history_page", 0)
        rows = list_analyses(limit=21, offset=page * 20)
        if not rows and not page:
            st.info("Aucune étude enregistrée. Utilisez « Enregistrer l’étude » dans la barre latérale.")
            return
        if page or len(rows) > 20:
            previous, current, following = st.columns(3)
            if previous.button("Précédentes", disabled=page == 0):
                st.session_state.history_page = page - 1
                st.rerun(scope="fragment")
            current.caption(f"Page {page + 1}")
            if following.button("Suivantes", disabled=len(rows) <= 20):
                st.session_state.history_page = page + 1
                st.rerun(scope="fragment")
        if not rows:
            return
        choices = {row["analyse_id"]: _label(row) for row in rows[:20]}
        selected = st.selectbox("Étude enregistrée", list(choices), format_func=choices.get)
        record = get_analysis(selected)
    except HistoryError as error:
        st.error(str(error))
        return
    if not record:
        st.warning("Cette étude n’est plus disponible.")
        return
    params = record["parametres"]
    st.caption(f"Surface de {record['plan']['surface_m2']:g} m² · Minimum PMR {params['min_pmr']} · "
               f"Voie de {params['aisle_width']:g} m · Angle {params['angle']}")
    summary = []
    for variant in record["variantes"]:
        metrics = variant["indicateurs"]
        summary.append({"Variante": variant["titre"], "Places": metrics["total"], "PMR": metrics["pmr"],
                        "Trajet PMR (m)": metrics["marche_pmr_m"], "Score /100": metrics["score_sur_100"]})
    if summary:
        st.dataframe(summary, hide_index=True, width="stretch")
    else:
        st.info("Aucune implantation trouvée avec ces paramètres.")
    with st.expander("Références et paramètres"):
        st.text(f"Identifiant  {selected}\nSHA-256  {record['plan_sha256']}\n"
                f"Version DVC  {record['version_dvc'] or 'Aucune version associée'}")
        st.json(params)
    st.download_button("Télécharger l’étude JSON", json.dumps(record, ensure_ascii=False, indent=2),
                       f"analyse-{selected}.json", mime="application/json", on_click="ignore")
    st.caption(record["validation"])
