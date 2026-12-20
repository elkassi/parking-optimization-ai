"""Suivi MLflow du Projet 13 (Issue #6).

Enregistre dans MLflow :
  1. la reference V2 (24 / 22 / 23 places a 45 / 60 / 90 degres) ;
  2. l'evaluation OpenCV de Sara   -> resultats/evaluation_vision.csv ;
  3. la comparaison OR-Tools de Haitham -> resultats/comparaison_ortools.csv.

Utilisation (depuis "Projet 13 - Application") :
    python suivi_mlflow.py                       # base locale mlflow.db
    python suivi_mlflow.py --tracking-uri sqlite:///C:/temp/mlflow_test.db
    mlflow ui --backend-store-uri sqlite:///mlflow.db   # puis http://127.0.0.1:5000

Si MLflow n'est pas installe ou ne repond pas, le script affiche un
avertissement et s'arrete proprement : l'application V2 n'en depend pas.
"""
import argparse
import csv
import hashlib
from pathlib import Path

RESULTATS = Path(__file__).parent / "resultats"


def sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(65536), b""):
            h.update(bloc)
    return h.hexdigest()


def lire_csv(chemin):
    if not chemin.exists():
        print(f"[!] Fichier absent : {chemin} (lance d'abord le script correspondant)")
        return []
    with open(chemin, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def separer(ligne):
    """Separe une ligne CSV en metriques (nombres) et parametres (texte)."""
    metriques, params = {}, {}
    for cle, val in ligne.items():
        if val is None or val == "":
            continue
        try:
            metriques[cle] = float(val)
        except ValueError:
            params[cle] = val
    return metriques, params


def suivi_reference_v2(mlflow):
    mlflow.set_experiment("p13-reference-v2")
    for angle, places in [(45, 24), (60, 22), (90, 23)]:
        with mlflow.start_run(run_name=f"v2_{angle}deg"):
            mlflow.set_tag("type_experience", "reference_v2")
            mlflow.log_param("angle_deg", angle)
            mlflow.log_metric("capacite", places)


def suivi_opencv(mlflow):
    chemin = RESULTATS / "evaluation_vision.csv"
    lignes = lire_csv(chemin)
    if not lignes:
        return
    mlflow.set_experiment("p13-detection-opencv")
    for i, ligne in enumerate(lignes):
        metriques, params = separer(ligne)
        nom = "_".join(params.values()) or f"ligne_{i}"
        with mlflow.start_run(run_name=nom):
            mlflow.set_tag("type_experience", "opencv")
            mlflow.log_param("seuil_iou", 0.50)
            mlflow.log_params(params)
            mlflow.log_metrics(metriques)
            mlflow.log_artifact(str(chemin))
            json_path = RESULTATS / "evaluation_vision.json"
            if json_path.exists():
                mlflow.log_artifact(str(json_path))


def suivi_ortools(mlflow):
    chemin = RESULTATS / "comparaison_ortools.csv"
    lignes = lire_csv(chemin)
    if not lignes:
        return
    mlflow.set_experiment("p13-optimisation-ortools")
    for ligne in lignes:
        metriques, params = separer(ligne)
        nom = f"{ligne.get('angle_deg', '?')}deg_{ligne.get('variante_id', '')}"
        with mlflow.start_run(run_name=nom):
            mlflow.set_tag("type_experience", "ortools")
            mlflow.log_param("min_pmr", 2)
            mlflow.log_param("solve_seconds", 3.0)
            mlflow.log_params(params)  # plan_sha256, statut, profil...
            mlflow.log_metrics(metriques)  # capacite, pmr, temps_calcul_s...
            mlflow.log_artifact(str(chemin))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tracking-uri", default="sqlite:///mlflow.db")
    args = p.parse_args()
    try:
        import mlflow
    except ImportError:
        print("[!] MLflow non installe : suivi ignore (V2 fonctionne sans).")
        return
    try:
        mlflow.set_tracking_uri(args.tracking_uri)
        suivi_reference_v2(mlflow)
        suivi_opencv(mlflow)
        suivi_ortools(mlflow)
        print(f"[OK] Suivi enregistre dans {args.tracking_uri}")
    except Exception as e:  # serveur arrete, droits, etc.
        print(f"[!] MLflow indisponible ({e}) : suivi ignore, V2 non affectee.")


if __name__ == "__main__":
    main()
