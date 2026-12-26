"""Suivi reproductible des essais OpenCV et OR-Tools avec MLflow."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parent
RESULTATS = ROOT / "resultats"
MODELES = ROOT / "models"
MODELE_EXPERIMENT = "p13-modele-formes"
MODELE_JOBLIB = "shape_classifier.joblib"
MODELE_JSON = "shape_classifier.json"
OPENCV_COLUMNS = {
    "plan",
    "plan_sha256",
    "mode",
    "classe",
    "seuil_iou",
    "attendus",
    "detectes",
    "correctes",
    "erronees",
    "manquees",
    "precision",
    "rappel",
    "f1",
    "temps_calcul_s",
}
ORTOOLS_COLUMNS = {
    "plan_sha256",
    "fichier",
    "angle_deg",
    "faisable",
    "statut",
    "temps_calcul_s",
    "min_pmr",
    "solve_seconds",
    "variante_id",
    "profil",
    "capacite",
    "pmr",
    "circulation_sur_100",
    "marche_pmr_m",
    "score_sur_100",
}
METRIC_FIELDS = (
    "attendus",
    "detectes",
    "correctes",
    "erronees",
    "manquees",
    "precision",
    "rappel",
    "f1",
)
VARIANT_FIELDS = (
    "capacite",
    "pmr",
    "circulation_sur_100",
    "marche_pmr_m",
    "score_sur_100",
)


def sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as handle:
        for bloc in iter(lambda: handle.read(65536), b""):
            h.update(bloc)
    return h.hexdigest()


def code_version() -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "inconnu"


def lire_csv(chemin: Path) -> list[dict[str, str]]:
    if not chemin.exists():
        print(f"[!] Fichier absent : {chemin}")
        return []
    with chemin.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _number(value: object) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _bool(value: object) -> bool:
    return str(value).strip().lower() in {"1", "true", "oui", "vrai"}


def _safe_name(value: object) -> str:
    return "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in str(value))


def _model_value(value: object) -> str:
    if value is None or str(value).strip() == "":
        return "inconnu"
    return str(value)


def _model_params(data: dict) -> dict[str, str]:
    params = data.get("parametres")
    if not isinstance(params, dict):
        return {}
    result: dict[str, str] = {}
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False, sort_keys=True)
        result[str(key)] = str(value)
    return result


def _model_metrics(data: dict) -> dict[str, float]:
    result: dict[str, float] = {}
    metriques = data.get("metriques")
    if not isinstance(metriques, dict):
        metriques = {}
    global_metrics = metriques.get("global", {})
    if isinstance(global_metrics, dict):
        for key in ("precision", "rappel", "f1"):
            value = _number(global_metrics.get(key))
            if value is not None:
                result[key] = value

    per_class = metriques.get("par_classe", {})
    if isinstance(per_class, dict):
        for classe, metrics in per_class.items():
            if not isinstance(metrics, dict):
                continue
            prefix = _safe_name(classe)
            for key in ("precision", "rappel", "f1"):
                value = _number(metrics.get(key))
                if value is not None:
                    result[f"{key}_{prefix}"] = value
    return result


def _model_tags(data: dict) -> dict[str, str]:
    donnees = data.get("donnees")
    if not isinstance(donnees, dict):
        donnees = {}
    return {
        "version": _model_value(data.get("version")),
        "algorithme": _model_value(data.get("algorithme")),
        "date": _model_value(data.get("date")),
        "donnees_sha256": _model_value(donnees.get("sha256")),
        "sha256_modele": _model_value(data.get("sha256_modele")),
        "code_version": code_version(),
    }


def _existing_model_run(client, experiment_id: str, version: str):
    if version == "inconnu":
        return None
    escaped = version.replace("\\", "\\\\").replace("'", "\\'")
    runs = client.search_runs(
        [experiment_id],
        filter_string=f"tags.version = '{escaped}'",
        max_results=1,
    )
    return runs[0] if runs else None


def suivi_modele(mlflow, modele_dir: Path = MODELES) -> int:
    """Enregistre une version du modèle sans créer de doublon."""
    modele_dir = Path(modele_dir)
    joblib_path = modele_dir / MODELE_JOBLIB
    json_path = modele_dir / MODELE_JSON
    if not joblib_path.is_file() or not json_path.is_file():
        print("[IGNORE] Modèle absent : suivi ignoré")
        return 0

    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"[ERREUR] JSON du modèle illisible : {error}")
        return -1
    if not isinstance(data, dict):
        print("[ERREUR] JSON du modèle invalide : objet attendu.")
        return -1

    model_hash = sha256(joblib_path)
    expected_hash = data.get("sha256_modele")
    if expected_hash is not None and str(expected_hash).strip():
        if model_hash != str(expected_hash).strip():
            print(
                "[ERREUR] Empreinte du modèle différente : "
                f"attendu {expected_hash}, calculé {model_hash}"
            )
            return -1

    from mlflow.tracking import MlflowClient

    client = MlflowClient(tracking_uri=mlflow.get_tracking_uri())
    experiment = client.get_experiment_by_name(MODELE_EXPERIMENT)
    experiment_id = (
        experiment.experiment_id
        if experiment
        else client.create_experiment(MODELE_EXPERIMENT)
    )
    tags = _model_tags(data)
    if _existing_model_run(client, experiment_id, tags["version"]) is not None:
        print(f"[IGNORE] Version déjà enregistrée : {tags['version']}")
        return 0

    mlflow.set_experiment(MODELE_EXPERIMENT)
    with mlflow.start_run(run_name=f"modele-formes-{tags['version']}"):
        for key, value in tags.items():
            mlflow.set_tag(key, value)
        params = _model_params(data)
        if params:
            mlflow.log_params(params)
        metrics = _model_metrics(data)
        if metrics:
            mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(joblib_path))
        mlflow.log_artifact(str(json_path))
    return 1


def _verify_plan(plan_name: object, plan_hash: object) -> None:
    if not plan_name or not plan_hash:
        return
    plan_path = ROOT / "exemples" / str(plan_name)
    if plan_path.exists() and sha256(plan_path) != str(plan_hash):
        print(f"[!] Empreinte du plan différente : {plan_name}")


def _verify_json_hash(json_path: Path, plan_hash: object) -> bool:
    if not json_path.exists():
        return False
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"[!] JSON illisible : {json_path} ({error})")
        return False
    if not isinstance(data, dict) or data.get("plan_sha256") != plan_hash:
        print(f"[!] JSON ignoré : empreinte différente ({json_path})")
        return False
    return True


def _verify_ortools_json(json_path: Path, rows: list[dict[str, str]]) -> bool:
    if not json_path.is_file():
        return False
    try:
        return _matches_csv(json.loads(json_path.read_text(encoding="utf-8")), rows)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def _matches_csv(data: dict, rows: list[dict[str, str]]) -> bool:
    if not rows[0]["plan_sha256"] or data.get("plan_sha256") != rows[0]["plan_sha256"]:
        return False
    trials = {str(t["angle_deg"]): t for t in data.get("essais", [])}
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["angle_deg"], []).append(row)
    if set(trials) != set(grouped) or len(trials) != len(data["essais"]):
        return False
    for angle, angle_rows in grouped.items():
        trial = trials.get(angle)
        if trial.get("plan_sha256") != data["plan_sha256"] or trial.get("fichier") != rows[0]["fichier"]:
            return False
        if angle_rows[0].get("grid_step") and (
            _number(trial.get("grid_step_m")) != _number(angle_rows[0]["grid_step"])
        ):
            return False
        if _number(trial.get("temps_calcul_s")) != _number(angle_rows[0].get("temps_calcul_s")):
            return False
        if trial.get("faisable") is not _bool(angle_rows[0].get("faisable")):
            return False
        if trial.get("statut") != angle_rows[0].get("statut"):
            return False
        params = trial.get("parametres", {})
        if _number(params.get("min_pmr")) != _number(angle_rows[0].get("min_pmr")):
            return False
        if _number(params.get("solve_seconds")) != _number(angle_rows[0].get("solve_seconds")):
            return False
        json_variants = {v["id"]: v for v in trial.get("variantes", [])}
        if set(json_variants) != {r["variante_id"] for r in angle_rows if r["variante_id"]}:
            return False
        for row in angle_rows:
            if not _bool(row.get("faisable")):
                continue
            variant = json_variants.get(row.get("variante_id"))
            if variant is None or variant.get("profil") != row.get("profil"):
                return False
            for field in VARIANT_FIELDS:
                if _number(variant.get(field)) != _number(row.get(field)):
                    return False
    return True


def _measured_reference(path: Path, rows: list[dict[str, str]]) -> tuple[str, dict]:
    """Relier la référence uniquement aux essais qui ont produit ce CSV."""
    if not path.is_file():
        return "absente", {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        improved, baseline = data["ameliore"], data["v2"]
        for report in (data, improved, baseline):
            if report["plan_sha256"] != rows[0]["plan_sha256"] or report["fichier"] != rows[0]["fichier"]:
                raise ValueError("plan différent")
        if not _matches_csv(improved, rows):
            raise ValueError("CSV et essais améliorés différents")
        current = {str(t["angle_deg"]): t for t in improved["essais"]}
        previous = {str(t["angle_deg"]): t for t in baseline["essais"]}
        if set(previous) != set(current) or len(previous) != len(baseline["essais"]):
            raise ValueError("angles différents")
        for angle, old in previous.items():
            new = current[angle]
            if (
                old["plan_sha256"] != data["plan_sha256"] or old["fichier"] != data["fichier"]
                or old["parametres"] != new["parametres"]
                or not 0 < new["grid_step_m"] == improved["grid_step_m"] < old["grid_step_m"]
                or old["grid_step_m"] != baseline["grid_step_m"]
                or not isinstance(old["faisable"], bool)
                or old["faisable"] != bool(old["variantes"])
                or _number(old["temps_calcul_s"]) is None
            ):
                raise ValueError(f"essais incompatibles à {angle}°")
            for variant in old["variantes"]:
                if not variant.get("profil") or _number(variant.get("capacite")) is None:
                    raise ValueError("variante V2 incomplète")
        return "mesuree", previous
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"[!] Référence V2 ignorée ({path.name}) : {error}")
        return "incompatible", {}


def _log_reference(mlflow, trials: dict, version: str) -> None:
    mlflow.set_experiment("p13-reference-v2")
    for angle, trial in trials.items():
        with mlflow.start_run(run_name=f"{trial['fichier']}_V2_{angle}deg"):
            mlflow.set_tag("type_experience", "reference_v2")
            mlflow.set_tag("statut", trial.get("statut", ""))
            mlflow.log_params({
                "code_version": version, "angle_deg": angle, "fichier": trial["fichier"],
                "plan_sha256": trial["plan_sha256"], "grid_step": trial["grid_step_m"],
                "min_pmr": trial["parametres"]["min_pmr"],
                "solve_seconds": trial["parametres"]["solve_seconds"],
                "faisable": trial["faisable"],
            })
            metrics = {"temps_calcul_s": float(trial["temps_calcul_s"])}
            for variant in trial["variantes"]:
                for key in VARIANT_FIELDS:
                    value = _number(variant.get(key))
                    if value is not None:
                        metrics[f"profil_{_safe_name(variant['profil'])}_{key}"] = value
            mlflow.log_metrics(metrics)


def _opencv_rows(resultats: Path) -> tuple[list[dict[str, str]], str]:
    modes_path = resultats / "evaluation_vision_modes.csv"
    if modes_path.exists():
        rows = lire_csv(modes_path)
        if not rows:
            return [], "nouveau"
        missing = OPENCV_COLUMNS - set(rows[0])
        if missing:
            raise ValueError(f"Colonnes OpenCV manquantes : {', '.join(sorted(missing))}")
        return rows, "nouveau"

    legacy_path = resultats / "evaluation_vision.csv"
    rows = lire_csv(legacy_path)
    if not rows:
        return [], "ancien"
    required = {"plan", "plan_sha256", "seuil_iou", "classe", *METRIC_FIELDS}
    missing = required - set(rows[0])
    if missing:
        raise ValueError(f"Colonnes OpenCV anciennes manquantes : {', '.join(sorted(missing))}")
    print("[!] Ancien format : mesures avec détection uniquement.")
    for row in rows:
        row["mode"] = "avec_detection"
        row["temps_calcul_s"] = ""
    return rows, "ancien"


def _graphique_opencv(rows: list[dict[str, str]]):
    import plotly.graph_objects as go

    modes = list(dict.fromkeys(row["mode"] for row in rows))
    classes = list(dict.fromkeys(row["classe"] for row in rows))
    figure = go.Figure()
    for mode in modes:
        selected = [row for row in rows if row["mode"] == mode]
        values = {
            metric: [
                _number(next((r.get(metric) for r in selected if r["classe"] == cls), None))
                for cls in classes
            ]
            for metric in ("precision", "rappel", "f1")
        }
        for metric, numbers in values.items():
            figure.add_trace(
                go.Bar(
                    name=f"{mode} · {metric}",
                    x=classes,
                    y=numbers,
                    legendgroup=mode,
                )
            )
    figure.update_layout(
        barmode="group",
        title="OpenCV · précision, rappel et F1 par classe",
        xaxis_title="Classe",
        yaxis_title="Score (0 à 1)",
        legend_title="Mode · mesure",
    )
    return figure


def _log_opencv_run(
    mlflow,
    rows: list[dict[str, str]],
    source: str,
    resultats: Path,
) -> None:
    plan_hash = rows[0].get("plan_sha256")
    plan_name = rows[0].get("plan")
    if any(row.get("plan_sha256") != plan_hash for row in rows):
        raise ValueError("Empreintes OpenCV contradictoires.")
    _verify_plan(plan_name, plan_hash)

    modes = list(dict.fromkeys(row["mode"] for row in rows))
    if any(mode not in {"sans_detection", "avec_detection"} for mode in modes):
        raise ValueError("Mode OpenCV inconnu.")
    for mode in modes:
        mode_rows = [row for row in rows if row["mode"] == mode]
        run_name = f"{plan_name or 'plan'}_{mode}"
        with mlflow.start_run(run_name=run_name):
            mlflow.set_tag("type_experience", "opencv")
            mlflow.set_tag("mode", mode)
            mlflow.set_tag("format_source", source)
            params = {"code_version": code_version(), "mode": mode}
            if plan_hash:
                params["plan_sha256"] = plan_hash
            if plan_name:
                params["plan"] = plan_name
            seuil = _number(mode_rows[0].get("seuil_iou"))
            if seuil is not None:
                params["seuil_iou"] = seuil
            mlflow.log_params(params)

            metrics: dict[str, float] = {}
            times = {_number(row.get("temps_calcul_s")) for row in mode_rows}
            times.discard(None)
            if len(times) > 1:
                raise ValueError(f"Temps contradictoires pour le mode {mode}.")
            if times:
                metrics["temps_calcul_s"] = next(iter(times))
            for row in mode_rows:
                classe = row.get("classe", "")
                prefix = "total" if classe == "TOTAL" else _safe_name(classe)
                for field in METRIC_FIELDS:
                    number = _number(row.get(field))
                    if number is not None:
                        metrics[f"{prefix}_{field}"] = number
            mlflow.log_metrics(metrics)
            if hasattr(mlflow, "log_figure"):
                mlflow.log_figure(_graphique_opencv(mode_rows), "comparaison_opencv.html")

    csv_path = resultats / (
        "evaluation_vision_modes.csv" if source == "nouveau" else "evaluation_vision.csv"
    )
    json_path = resultats / "evaluation_vision.json"
    mlflow.set_experiment("p13-detection-opencv")
    with mlflow.start_run(run_name=f"{plan_name or 'plan'}_artifacts"):
        mlflow.log_artifact(str(csv_path))
        if _verify_json_hash(json_path, plan_hash):
            mlflow.log_artifact(str(json_path))


def suivi_opencv(mlflow, resultats: Path = RESULTATS) -> int:
    rows, source = _opencv_rows(resultats)
    if not rows:
        return 0
    mlflow.set_experiment("p13-detection-opencv")
    _log_opencv_run(mlflow, rows, source, resultats)
    return len(set(row["mode"] for row in rows))


def _graphique_ortools(rows: list[dict[str, str]]):
    import plotly.graph_objects as go

    figure = go.Figure()
    angles = sorted({int(row["angle_deg"]) for row in rows})
    profiles = sorted({row["profil"] for row in rows if row.get("profil")})
    for profile in profiles:
        capacities = []
        for angle in angles:
            matches = [
                row
                for row in rows
                if int(row["angle_deg"]) == angle
                and row.get("profil") == profile
                and _bool(row.get("faisable"))
            ]
            capacities.append(_number(matches[0].get("capacite")) if matches else None)
        figure.add_trace(go.Bar(name=f"Profil {profile}", x=angles, y=capacities))
    figure.update_layout(
        barmode="group",
        title="OR-Tools · capacité par angle et profil",
        xaxis_title="Angle (degrés)",
        yaxis_title="Capacité (places)",
        legend_title="Profil",
    )
    return figure


def _log_ortools_run(
    mlflow,
    rows: list[dict[str, str]],
    json_valid: bool,
    resultats: Path,
) -> None:
    plan_hash = rows[0].get("plan_sha256")
    plan_name = rows[0].get("fichier")
    if any(row.get("plan_sha256") != plan_hash for row in rows):
        raise ValueError("Empreintes OR-Tools contradictoires.")
    _verify_plan(plan_name, plan_hash)

    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["angle_deg"], []).append(row)
    for angle, angle_rows in grouped.items():
        for key in ("fichier", "min_pmr", "solve_seconds", "grid_step", "statut", "faisable"):
            if len({row.get(key) for row in angle_rows}) > 1:
                raise ValueError(f"Valeurs contradictoires pour {key} à {angle}°.")
    reference_path = resultats / f"comparaison_v2_vs_ameliore_{Path(plan_name).stem}.json"
    status, reference = _measured_reference(reference_path, rows)
    version = code_version()
    if reference:
        _log_reference(mlflow, reference, version)
    elif status == "absente":
        print("[!] Référence V2 absente. Utiliser comparer_ortools.py --compare-v2.")
    mlflow.set_experiment("p13-optimisation-ortools")
    for angle, angle_rows in grouped.items():
        first = angle_rows[0]
        with mlflow.start_run(run_name=f"{plan_name or 'plan'}_{angle}deg"):
            mlflow.set_tag("type_experience", "ortools")
            mlflow.set_tag("statut", first.get("statut", ""))
            mlflow.set_tag("reference_v2", status)
            params = {"code_version": version, "angle_deg": angle}
            if plan_hash:
                params["plan_sha256"] = plan_hash
            if plan_name:
                params["fichier"] = plan_name
            for key in ("min_pmr", "solve_seconds", "grid_step"):
                number = _number(first.get(key))
                if number is not None:
                    params[key] = number
            params["faisable"] = _bool(first.get("faisable"))

            metrics: dict[str, float] = {}
            if reference:
                old = reference[angle]
                params["grid_step_v2"] = old["grid_step_m"]
                params["faisable_v2"] = old["faisable"]
                metrics["v2_temps_calcul_s"] = float(old["temps_calcul_s"])
                if old["faisable"]:
                    capacity = max(float(v["capacite"]) for v in old["variantes"])
                    metrics["v2_capacite"] = capacity
                    if params["faisable"]:
                        metrics["delta_capacite"] = max(float(r["capacite"]) for r in angle_rows) - capacity
            times = {_number(row.get("temps_calcul_s")) for row in angle_rows}
            times.discard(None)
            if len(times) > 1:
                raise ValueError(f"Temps contradictoires pour l’angle {angle}.")
            if times:
                metrics["temps_calcul_s"] = next(iter(times))
            if _bool(first.get("faisable")):
                for row in angle_rows:
                    profile = row.get("profil")
                    if not profile:
                        continue
                    prefix = f"profil_{_safe_name(profile)}"
                    for field in VARIANT_FIELDS:
                        number = _number(row.get(field))
                        if number is not None:
                            metrics[f"{prefix}_{field}"] = number
                    variant_id = row.get("variante_id")
                    if variant_id:
                        params[f"profil_{_safe_name(profile)}_variante_id"] = variant_id
            mlflow.log_metrics(metrics)
            mlflow.log_params(params)

    csv_path = resultats / "comparaison_ortools.csv"
    json_path = resultats / "comparaison_ortools.json"
    with mlflow.start_run(run_name=f"{plan_name or 'plan'}_comparaison"):
        mlflow.set_tag("reference_v2", status)
        if reference:
            mlflow.log_artifact(str(reference_path))
        mlflow.log_artifact(str(csv_path))
        if json_valid:
            mlflow.log_artifact(str(json_path))
        if hasattr(mlflow, "log_figure"):
            mlflow.log_figure(_graphique_ortools(rows), "comparaison_ortools.html")


def suivi_ortools(mlflow, resultats: Path = RESULTATS) -> int:
    csv_path = resultats / "comparaison_ortools.csv"
    rows = lire_csv(csv_path)
    if not rows:
        return 0
    missing = ORTOOLS_COLUMNS - set(rows[0])
    if missing:
        raise ValueError(f"Colonnes OR-Tools manquantes : {', '.join(sorted(missing))}")
    json_path = resultats / "comparaison_ortools.json"
    json_valid = _verify_ortools_json(json_path, rows)
    _log_ortools_run(mlflow, rows, json_valid, resultats)
    return len(set(row["angle_deg"] for row in rows))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Suivre les essais OpenCV et OR-Tools.")
    parser.add_argument(
        "--tracking-uri",
        default=os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"),
    )
    parser.add_argument("--resultats-dir", type=Path, default=RESULTATS)
    parser.add_argument(
        "--modele",
        nargs="?",
        const=MODELES,
        type=Path,
        help="suivre shape_classifier.joblib et shape_classifier.json",
    )
    args = parser.parse_args(argv)

    try:
        import mlflow
    except ImportError:
        print("[IGNORE] MLflow non installé : suivi ignoré.")
        return 2

    try:
        mlflow.set_tracking_uri(args.tracking_uri)
        if args.modele is not None:
            count = suivi_modele(mlflow, args.modele)
            if count == -1:
                return 1
        else:
            count = suivi_opencv(mlflow, args.resultats_dir)
            count += suivi_ortools(mlflow, args.resultats_dir)
        if count == 0:
            print("[IGNORE] Aucun résultat disponible.")
            return 2
        print(f"[OK] Suivi enregistré dans {args.tracking_uri}")
        return 0
    except Exception as error:
        print(f"[ERREUR] Suivi MLflow réel : {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
