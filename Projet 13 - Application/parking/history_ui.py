"""Consultation des études SQLite, sans changer les paramètres du plan en cours."""

from datetime import datetime
import json

import streamlit as st

from . import catalog
from .dvc_status import dataset_status
from .history import HistoryError, get_analysis, list_analyses


_PAGE_SIZE = 20
_TRACKING = {
    "lie": "Étude reliée à MLflow",
    "genere": "Calcul suivi, étude à rattacher",
    "indisponible": "MLflow indisponible lors de l’enregistrement",
    "desactive": "Suivi désactivé lors de l’enregistrement",
    "erreur": "Échec du suivi MLflow",
    "en_attente": "Rattachement en attente",
    "historique": "Étude antérieure au suivi MLflow",
    "liaison_incomplete": "Rattachement à MLflow incomplet",
}


def _local_date(value: str) -> str:
    return datetime.fromisoformat(value).astimezone().strftime("%d/%m/%Y %H:%M")


def _offset(total: int, section: str) -> int:
    if total <= _PAGE_SIZE:
        return 0
    pages = (total + _PAGE_SIZE - 1) // _PAGE_SIZE
    page = st.number_input(f"Page sur {pages}", min_value=1, max_value=pages, key=f"{section}_page_num")
    return (page - 1) * _PAGE_SIZE


def _show_versions(total: int) -> None:
    status = dataset_status()
    st.caption("Jeu de démonstration · donnees/garage.json")
    with st.container(horizontal=True):
        for label, value in [("Fichier", status["fichier"]), ("Cache DVC", status["cache"]),
                             ("Index SQLite", status["index"])]:
            st.badge(f"{label} · {value}", color="green" if value in ("vérifié", "indexé") else "orange")
    if status["version_dvc"]:
        st.text(f"Version attendue   {status['version_dvc']}")
    else:
        st.warning(f"Le fichier garage.json.dvc est {status['pointeur']}. Vérifiez la copie du dépôt.")
    if "modifié" in (status["fichier"], status["cache"]):
        st.warning("Le contenu diffère de la version attendue. Conservez vos modifications avant synchronisation.")
    elif status["version_dvc"] and (not status["indexe"] or status["cache"] != "vérifié"
                                    or status["fichier"] != "vérifié"):
        st.info("Dans le dossier de l’application, lancez « Synchroniser DVC.bat » pour récupérer "
                "le jeu de démonstration et l’indexer, puis rouvrez cette fenêtre.")
    if not total:
        st.caption("Aucune version indexée dans cette base. Les études restent consultables.")
        return
    versions = catalog.list_versions(_PAGE_SIZE, _offset(total, "versions"))
    labels = {v["version_dvc"]: f"{_local_date(v['importe_le'])} · {v['version_dvc']}" for v in versions}
    version = st.selectbox("Version indexée · dernière synchronisation", list(labels), format_func=labels.get)
    plans = catalog.version_plans(version)
    if plans:
        st.dataframe([{
            "Fichier": p["fichier"], "Unité source": p["unite_source"],
            "Largeur (m)": p["largeur_m"], "Hauteur (m)": p["hauteur_m"], "SHA-256": p["plan_sha256"],
        } for p in plans], hide_index=True, width="stretch")
        st.caption("Les dimensions sont converties en mètres quelle que soit l’unité du dessin.")


def _show_plans(total: int) -> None:
    if not total:
        st.info("Aucun plan dans la base. Enregistrez une étude ou synchronisez le jeu DVC.")
        return
    rows = catalog.list_plans(_PAGE_SIZE, _offset(total, "plans"))
    st.dataframe([{
        "Premier nom du fichier": r["premier_fichier"], "Études": r["analyses"],
        "Versions DVC": r["versions"], "Ajouté le": _local_date(r["enregistre_le"]), "SHA-256": r["sha256"],
    } for r in rows], hide_index=True, width="stretch")
    st.caption("Une empreinte SHA-256 correspond à un contenu de fichier. "
               "Un plan importé peut avoir des études sans appartenir à un jeu DVC.")


@st.dialog("Données et versions", width="large")
def show_admin():
    st.caption("Base SQLite locale · Consultation en lecture seule")
    try:
        totals = catalog.counts()
        for col, (table, label) in zip(st.columns(4), [
            ("plans", "Plans"), ("jeux", "Versions DVC"), ("analyses", "Études"), ("variantes", "Variantes"),
        ]):
            col.metric(label, totals[table])
        section = st.segmented_control(
            "Consulter", ["Versions DVC", "Plans", "Études"], default="Versions DVC",
            required=True, label_visibility="collapsed", key="admin_section", width="stretch",
        )
        if section == "Versions DVC":
            _show_versions(totals["jeux"])
        elif section == "Plans":
            _show_plans(totals["plans"])
        else:
            _show_studies(totals["analyses"])
    except HistoryError as error:
        st.error(str(error))


@st.dialog("Historique local", width="large")
def show_history():
    try:
        _show_studies(catalog.counts()["analyses"])
    except HistoryError as error:
        st.error(str(error))


def _show_studies(total: int) -> None:
    if not total:
        st.info("Aucune étude enregistrée. Utilisez « Enregistrer l’étude » dans la barre latérale.")
        return
    rows = list_analyses(limit=_PAGE_SIZE, offset=_offset(total, "studies"))
    choices = {r["analyse_id"]: f"{_local_date(r['cree_le'])} · {r['fichier']} · {r['analyse_id'][:8]}" for r in rows}
    selected = st.selectbox("Étude enregistrée", list(choices), format_func=choices.get)
    record = get_analysis(selected)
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
    if not record["version_dvc"]:
        st.caption("Aucune version DVC associée. Lors de cette étude, aucun jeu indexé ne correspondait "
                   "à l’empreinte du plan. Une synchronisation ultérieure ne modifie pas l’historique.")
    tracking = _TRACKING.get(record.get("suivi_mlflow"), "État du suivi indisponible")
    st.caption(f"MLflow · {tracking}")
    with st.expander("Références et paramètres"):
        st.text(f"Étude  {selected}\nGénération  {record.get('generation_id') or '—'}\n"
                f"SHA-256  {record['plan_sha256']}\nVersion DVC  {record['version_dvc'] or '—'}\n"
                f"Run MLflow  {record.get('run_id') or '—'}")
        st.json(params)
    st.download_button("Télécharger l’étude JSON", json.dumps(record, ensure_ascii=False, indent=2),
                       f"analyse-{selected}.json", mime="application/json", on_click="ignore")
    st.caption(record["validation"])
