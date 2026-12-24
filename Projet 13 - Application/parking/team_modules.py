"""État des modules de l'équipe qui ne sont pas encore affichés dans l'interface."""
from importlib.util import find_spec

import streamlit as st

MODULES = (
    ("Graphiques OR-Tools", "parking.comparison_chart"),
    ("Suivi MLflow", "parking.suivi_application"),
    ("Historique SQLite", "parking.history_ui"),
    ("Version des données (DVC)", "parking.dvc_status"),
)


def render():
    with st.expander("Modules de l’équipe"):
        for label, module in MODULES:
            status = "présent, pas encore raccordé" if find_spec(module) else "absent de cette version"
            st.write(f"**{label}** : {status}.")
