"""Suivi de la génération affichée, sans déclencher de nouveau calcul."""
import os

import streamlit as st

from .dvc_status import dataset_status
from .suivi_application import lire_metriques
from .tracking import Generation


def render(generation: Generation, saved_id: str | None):
    st.subheader("Traçabilité de l’étude")
    left, right = st.columns(2)
    with left:
        st.markdown("**Historique SQLite**")
        if saved_id:
            st.write(f"Étude enregistrée · {saved_id[:12]}")
        else:
            st.caption("Cliquez sur « Enregistrer l’étude » pour conserver les résultats sur ce poste.")
        st.markdown("**Version des données (DVC)**")
        status = dataset_status()
        st.caption(f"Jeu partagé · fichier {status['fichier']} · cache {status['cache']} · index {status['index']}")
        if generation.version_dvc:
            st.code(generation.version_dvc, language=None)
        else:
            st.caption("Aucune version indexée ne correspond à ce plan. Voir « Données et versions ».")
    with right:
        st.markdown("**Suivi MLflow**")
        if not generation.run_id:
            st.caption("Suivi désactivé ou indisponible. L’historique SQLite reste utilisable.")
            return
        run = lire_metriques(generation.run_id)
        if not run:
            st.warning("Impossible de relire cette exécution MLflow.")
            return
        tags = run["tags"]
        if (tags.get("generation_id") != generation.generation_id
                or tags.get("plan_sha256") != generation.plan_sha256):
            st.warning("Les identifiants MLflow ne correspondent pas à cette génération.")
            return
        status = "terminée" if run["status"] == "FINISHED" else run["status"]
        st.write(f"Exécution {status} · p13-etudes")
        st.code(generation.run_id, language=None)
        if saved_id and tags.get("analyse_id") != saved_id:
            st.warning("La liaison de l’étude enregistrée avec MLflow reste à vérifier.")
        metrics = run["metrics"]
        rows = [{"Variante": key, "Places": int(metrics[f"profil_{key}_total"]),
                 "Dont PMR": int(metrics[f"profil_{key}_pmr"])}
                for key in "ABCD"
                if f"profil_{key}_total" in metrics and f"profil_{key}_pmr" in metrics]
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
        if url := os.getenv("P13_MLFLOW_UI"):
            st.link_button("Ouvrir MLflow", url)
