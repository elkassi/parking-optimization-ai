"""Lecteur structuré et sans dépendance Streamlit des benchmarks OR-Tools pour Parkform Studio.

Ce module lit et valide les rapports produits par ``comparer_ortools.py`` et
``mesurer_performances.py`` depuis ``resultats/`` (prioritaire) ou depuis le
dossier léger versionné ``studio_benchmarks/`` (garantissant la démonstration
sur une copie neuve du dépôt sans lancer de calcul automatique à l'ouverture).
Aucun chemin de fichier n'est accepté depuis le navigateur.
"""

from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
from typing import Any

from .comparison_chart import _trial_metric
from .models import Analysis, Settings
from .optimize import DEFAULT_GRID_STEP, V2_GRID_STEP

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "resultats"
REFERENCES_DIR = ROOT / "studio_benchmarks"

ALLOWED_ANGLES = {0, 45, 60, 90}
PREPARATION_COMMANDS = (
    "python comparer_ortools.py --compare-v2 --plan exemples/01_plan_test_m.dxf",
    "python comparer_ortools.py --compare-v2 --plan exemples/plan_vision.dxf --vision",
    "python mesurer_performances.py --plans garage vision --repetitions 5",
)

SETTING_LABELS: dict[str, str] = {
    "units": "Unité du dessin",
    "layer_overrides": "Affectation des calques",
    "vision": "Détection OpenCV",
    "width": "Largeur de place standard (m)",
    "depth": "Longueur de place (m)",
    "pmr_width": "Largeur PMR (m)",
    "transfer_width": "Bande de transfert (m)",
    "pedestrian_width": "Cheminement piéton (m)",
    "multi_aisle": "Allées multiples",
    "adaptive_access": "Accès adaptatif",
    "circulation_retention": "Capacité visée B (%)",
    "aisle_width": "Largeur de voie (m)",
    "clearance": "Marge aux obstacles (m)",
    "min_pmr": "Minimum de places PMR",
    "variants": "Nombre de variantes",
    "solve_seconds": "Limite de résolution (s)",
}


def current_code_version() -> str:
    """Retourne le commit Git courant du moteur, ou 'inconnu' hors dépôt Git."""
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return out.stdout.strip() or "inconnu"
    except (OSError, subprocess.SubprocessError):
        return "inconnu"


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(ch in "0123456789abcdef" for ch in value.lower())
    )


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _normalize_trial_params(params: dict[str, Any]) -> dict[str, Any]:
    """Aligne les paramètres d'un essai sur le modèle courant (compatibilité pré-multi-allées)."""
    merged = {
        "multi_aisle": False,
        "adaptive_access": False,
        "circulation_retention": 95,
        **params,
    }
    return {k: v for k, v in merged.items() if k != "angle"}


def _validate_comparison_report(data: Any) -> dict[str, Any] | None:
    """Vérifie la structure complète d'un rapport V2 vs moteur amélioré."""
    if not isinstance(data, dict):
        return None
    digest = data.get("plan_sha256")
    filename = data.get("fichier")
    common = data.get("parametres_communs")
    if not _is_sha256(digest) or not isinstance(filename, str) or not filename.strip():
        return None
    if not isinstance(common, dict):
        return None
    angles = common.get("angles")
    if (
        not isinstance(angles, list)
        or not angles
        or any(not isinstance(a, int) or isinstance(a, bool) or a not in ALLOWED_ANGLES for a in angles)
        or len(set(angles)) != len(angles)
    ):
        return None
    min_pmr = common.get("min_pmr")
    solve_seconds = common.get("solve_seconds")
    if not isinstance(min_pmr, int) or isinstance(min_pmr, bool) or min_pmr < 0:
        return None
    if not _is_num(solve_seconds) or float(solve_seconds) <= 0:
        return None

    canonical_params: dict[str, Any] | None = None
    for key, expected_step in (("v2", V2_GRID_STEP), ("ameliore", DEFAULT_GRID_STEP)):
        series = data.get(key)
        if not isinstance(series, dict):
            return None
        if series.get("plan_sha256") != digest:
            return None
        if not _is_num(series.get("grid_step_m")) or abs(float(series["grid_step_m"]) - expected_step) > 1e-6:
            return None
        trials = series.get("essais")
        if not isinstance(trials, list) or len(trials) != len(angles):
            return None
        if [t.get("angle_deg") for t in trials if isinstance(t, dict)] != angles:
            return None
        for trial in trials:
            if not isinstance(trial, dict):
                return None
            if trial.get("plan_sha256") != digest:
                return None
            if not _is_num(trial.get("grid_step_m")) or abs(float(trial["grid_step_m"]) - expected_step) > 1e-6:
                return None
            if not isinstance(trial.get("faisable"), bool):
                return None
            if not _is_num(trial.get("temps_calcul_s")) or float(trial["temps_calcul_s"]) < 0:
                return None
            cap = trial.get("meilleure_capacite")
            if not isinstance(cap, int) or isinstance(cap, bool) or cap < 0:
                return None
            if trial["faisable"]:
                if cap <= 0 or not _is_num(trial.get("meilleur_score_sur_100")):
                    return None
                variants = trial.get("variantes")
                if not isinstance(variants, list) or not variants:
                    return None
                for variant in variants:
                    if not isinstance(variant, dict) or not isinstance(variant.get("indicateurs"), dict):
                        return None
                    if not _is_num(variant.get("capacite")) or not _is_num(variant.get("score_sur_100")):
                        return None
                    if not _is_num(variant["indicateurs"].get("surface_libre_m2")):
                        return None
            raw_params = trial.get("parametres")
            if not isinstance(raw_params, dict) or raw_params.get("angle") != trial["angle_deg"]:
                return None
            if raw_params.get("min_pmr") != min_pmr:
                return None
            if not _is_num(raw_params.get("solve_seconds")) or abs(
                float(raw_params["solve_seconds"]) - float(solve_seconds)
            ) > 1e-6:
                return None
            normalized = _normalize_trial_params(raw_params)
            if canonical_params is None:
                canonical_params = normalized
            elif normalized != canonical_params:
                return None

    deltas = data.get("deltas")
    if not isinstance(deltas, list) or len(deltas) != len(angles):
        return None
    if [d.get("angle_deg") for d in deltas if isinstance(d, dict)] != angles:
        return None

    mixed = data.get("etude_mixte", [])
    if not isinstance(mixed, list):
        return None
    for item in mixed:
        if not isinstance(item, dict):
            return None
        pair = item.get("paire_angles")
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or any(not isinstance(a, int) or isinstance(a, bool) for a in pair)
        ):
            return None
        if not isinstance(item.get("valide"), bool) or not isinstance(item.get("statut"), str):
            return None
        if not _is_num(item.get("temps_calcul_s")) or float(item["temps_calcul_s"]) < 0:
            return None

    return data


def _diff_settings(study_settings: dict[str, Any], report_params: dict[str, Any]) -> list[dict[str, Any]]:
    """Retourne la liste structurée des écarts de réglages (hors angle d'étude)."""
    study_norm = _normalize_trial_params(study_settings)
    report_norm = _normalize_trial_params(report_params)
    diffs: list[dict[str, Any]] = []
    for key in sorted(set(study_norm) | set(report_norm)):
        v_study = study_norm.get(key)
        v_report = report_norm.get(key)
        if key == "vision_model" and key not in report_norm and v_study is True:
            continue
        if isinstance(v_study, float) and isinstance(v_report, (int, float)):
            equal = abs(v_study - float(v_report)) <= 1e-6
        else:
            equal = v_study == v_report
        if not equal:
            diffs.append(
                {
                    "parametre": key,
                    "libelle": SETTING_LABELS.get(key, key),
                    "etude": v_study,
                    "rapport": v_report,
                }
            )
    return diffs


def _format_comparison(report: dict[str, Any], source: str, engine_version: str) -> dict[str, Any]:
    """Structure un rapport V2 vs amélioré validé pour l'affichage dans Parkform."""
    v2_series = report["v2"]
    new_series = report["ameliore"]
    deltas_by_angle = {int(d["angle_deg"]): d for d in report["deltas"]}
    report_version = (
        str(report.get("code_version") or new_series.get("code_version") or "inconnu").strip() or "inconnu"
    )
    version_match = (
        report_version != "inconnu" and engine_version != "inconnu" and report_version == engine_version
    )
    if version_match:
        version_note = "Empreinte Git du rapport identique au moteur en cours d’exécution."
    elif report_version == "inconnu":
        version_note = (
            "Rapport généré hors copie Git (code_version = inconnu). "
            "L’empreinte SHA-256 du dessin, les pas de grille et les paramètres ont été vérifiés."
        )
    else:
        version_note = (
            f"Rapport produit sur le commit {report_version[:8]} (moteur courant : {engine_version[:8]})."
        )

    trial_settings = _normalize_trial_params(new_series["essais"][0]["parametres"])
    per_angle = []
    for old_t, new_t in zip(v2_series["essais"], new_series["essais"], strict=True):
        angle = int(old_t["angle_deg"])
        delta_row = deltas_by_angle[angle]
        old_ok = bool(old_t["faisable"])
        new_ok = bool(new_t["faisable"])
        both_ok = old_ok and new_ok

        old_cap = int(old_t["meilleure_capacite"]) if old_ok else None
        new_cap = int(new_t["meilleure_capacite"]) if new_ok else None
        old_score = _trial_metric(old_t, "score")
        new_score = _trial_metric(new_t, "score")
        old_free = _trial_metric(old_t, "surface_libre")
        new_free = _trial_metric(new_t, "surface_libre")
        old_time = round(float(old_t["temps_calcul_s"]), 4)
        new_time = round(float(new_t["temps_calcul_s"]), 4)

        per_angle.append(
            {
                "angle_deg": angle,
                "v2": {
                    "faisable": old_ok,
                    "statut": old_t.get("statut", "Réalisable" if old_ok else "Sans solution"),
                    "capacite": old_cap,
                    "capacite_profils": list(old_t.get("meilleure_capacite_profils") or []) if old_ok else [],
                    "score_sur_100": round(old_score, 2) if old_score is not None else None,
                    "score_profils": list(old_t.get("meilleur_score_profils") or []) if old_ok else [],
                    "surface_libre_m2": round(old_free, 2) if old_free is not None else None,
                    "temps_calcul_s": old_time,
                    "notes": list(old_t.get("notes") or []),
                },
                "ameliore": {
                    "faisable": new_ok,
                    "statut": new_t.get("statut", "Réalisable" if new_ok else "Sans solution"),
                    "capacite": new_cap,
                    "capacite_profils": list(new_t.get("meilleure_capacite_profils") or []) if new_ok else [],
                    "score_sur_100": round(new_score, 2) if new_score is not None else None,
                    "score_profils": list(new_t.get("meilleur_score_profils") or []) if new_ok else [],
                    "surface_libre_m2": round(new_free, 2) if new_free is not None else None,
                    "temps_calcul_s": new_time,
                    "notes": list(new_t.get("notes") or []),
                },
                "ecarts": {
                    "delta_capacite": int(delta_row["delta_capacite"]) if both_ok else None,
                    "delta_score_max": (
                        round(float(delta_row["delta_score_max"]), 2)
                        if both_ok and _is_num(delta_row.get("delta_score_max"))
                        else None
                    ),
                    "delta_surface_libre_m2": (
                        round(float(delta_row["delta_surface_libre_m2"]), 2)
                        if both_ok and _is_num(delta_row.get("delta_surface_libre_m2"))
                        else None
                    ),
                    "delta_temps_s": round(float(delta_row["delta_temps_s"]), 4),
                },
            }
        )

    ref_single_cap = max(
        (int(t["meilleure_capacite"]) for t in new_series["essais"] if t["faisable"]),
        default=None,
    )
    mixed_rows = []
    for trial in report.get("etude_mixte", []):
        left, right = int(trial["paire_angles"][0]), int(trial["paire_angles"][1])
        cap_raw = trial.get("capacite")
        valid = bool(trial["valide"] and isinstance(cap_raw, int) and cap_raw > 0)
        errors = [str(e) for e in (trial.get("erreurs") or []) if str(e).strip()]
        motif = "" if valid else (" · ".join(errors) if errors else str(trial["statut"]))
        mixed_rows.append(
            {
                "angle_gauche": left,
                "angle_droite": right,
                "paire_libelle": f"{left}° / {right}°",
                "faisable": valid,
                "statut": "Réalisable" if valid else str(trial["statut"]),
                "motif": motif,
                "places": int(cap_raw) if valid else None,
                "ecart_places": (
                    int(cap_raw) - ref_single_cap
                    if valid and ref_single_cap is not None
                    else None
                ),
                "pmr": int(trial["pmr"]) if valid and isinstance(trial.get("pmr"), int) else None,
                "score_sur_100": (
                    round(float(trial["score_sur_100"]), 2)
                    if valid and _is_num(trial.get("score_sur_100"))
                    else None
                ),
                "circulation_sur_100": (
                    round(float(trial["circulation_sur_100"]), 2)
                    if valid and _is_num(trial.get("circulation_sur_100"))
                    else None
                ),
                "surface_libre_m2": (
                    round(float(trial["surface_libre_m2"]), 2)
                    if valid and _is_num(trial.get("surface_libre_m2"))
                    else None
                ),
                "temps_calcul_s": round(float(trial["temps_calcul_s"]), 4),
            }
        )

    return {
        "fichier": report["fichier"],
        "plan_sha256": report["plan_sha256"],
        "source": source,
        "source_libelle": (
            "Mesures locales (resultats/)"
            if source == "mesures_locales"
            else "Référence mesurée versionnée (studio_benchmarks/)"
        ),
        "genere_le": str(new_series.get("genere_le") or v2_series.get("genere_le") or ""),
        "code_version": report_version,
        "code_version_courante": engine_version,
        "version_identique": version_match,
        "note_version": version_note,
        "v2_grid_step_m": float(v2_series["grid_step_m"]),
        "ameliore_grid_step_m": float(new_series["grid_step_m"]),
        "angles": list(report["parametres_communs"]["angles"]),
        "parametres": trial_settings,
        "sans_solution": {
            "v2": [int(t["angle_deg"]) for t in v2_series["essais"] if not t["faisable"]],
            "ameliore": [int(t["angle_deg"]) for t in new_series["essais"] if not t["faisable"]],
        },
        "par_angle": per_angle,
        "orientations_mixtes": {
            "capacite_reference_angle_unique": ref_single_cap,
            "nb_paires": len(mixed_rows),
            "limites": [
                "Prototype évalué sur une seule allée principale (sans réseau multi-allées).",
                "Les places PMR sont maintenues à 90° avec leur bande de transfert et leur cheminement.",
                "Les manœuvres et rayons de braquage entre deux rangées d’angles différents restent à faire valider par un professionnel.",
            ],
            "paires": mixed_rows,
        },
    }


def _scan_comparisons(
    results_dir: Path,
    references_dir: Path,
) -> tuple[list[tuple[str, str, dict[str, Any]]], int]:
    """Charge tous les rapports V2/amélioré valides en donnant la priorité aux mesures locales."""
    loaded: list[tuple[str, str, dict[str, Any]]] = []
    invalid_count = 0
    for source, folder in (("mesures_locales", results_dir), ("reference_versionnee", references_dir)):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("comparaison_v2_vs_ameliore_*.json")):
            try:
                raw_data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                invalid_count += 1
                continue
            validated = _validate_comparison_report(raw_data)
            if validated is None:
                invalid_count += 1
                continue
            date_key = str(validated["ameliore"].get("genere_le") or "")
            loaded.append((source, date_key, validated))
    return loaded, invalid_count


def _validate_performance_report(data: Any) -> dict[str, Any] | None:
    """Vérifie la structure complète de performances_ortools.json, y compris plans[].executions."""
    if not isinstance(data, dict):
        return None
    resume = data.get("resume_global")
    plans = data.get("plans")
    if not isinstance(resume, dict) or not isinstance(plans, list) or not plans:
        return None

    required_resume_nums = ("latence_moyenne_ms", "latence_p95_ms", "taux_echec_pct")
    if any(not _is_num(resume.get(k)) or float(resume[k]) < 0 for k in required_resume_nums):
        return None
    if float(resume["taux_echec_pct"]) > 100.0 + 1e-6:
        return None
    total_exec = resume.get("nb_executions")
    if not isinstance(total_exec, int) or isinstance(total_exec, bool) or total_exec < 1:
        return None

    counted_exec = 0
    seen_ids = set()
    for item in plans:
        if not isinstance(item, dict):
            return None
        plan_id = item.get("plan_id")
        plan_name = item.get("plan")
        digest = item.get("plan_sha256")
        if not isinstance(plan_id, str) or not plan_id.strip() or plan_id in seen_ids:
            return None
        seen_ids.add(plan_id)
        if not isinstance(plan_name, str) or not plan_name.strip():
            return None
        if not (digest == "" or _is_sha256(digest)):
            return None
        nb_exec = item.get("nb_executions")
        if not isinstance(nb_exec, int) or isinstance(nb_exec, bool) or nb_exec < 1:
            return None
        if any(not _is_num(item.get(k)) or float(item[k]) < 0 for k in required_resume_nums):
            return None
        if float(item["taux_echec_pct"]) > 100.0 + 1e-6:
            return None
        if not isinstance(item.get("parametres"), dict):
            return None
        executions = item.get("executions")
        if not isinstance(executions, list) or len(executions) != nb_exec:
            return None
        failures_in_runs = 0
        for run in executions:
            if not isinstance(run, dict):
                return None
            if not isinstance(run.get("iteration"), int) or isinstance(run.get("iteration"), bool):
                return None
            if run.get("statut") not in {"succes", "sans_solution", "erreur"}:
                return None
            if not isinstance(run.get("echec"), bool):
                return None
            if run["echec"]:
                failures_in_runs += 1
            if not _is_num(run.get("latence_totale_s")) or float(run["latence_totale_s"]) < 0:
                return None
            if not _is_num(run.get("temps_lecture_s")) or float(run["temps_lecture_s"]) < 0:
                return None
            if not _is_num(run.get("temps_optimisation_s")) or float(run["temps_optimisation_s"]) < 0:
                return None
        if isinstance(item.get("nb_echecs"), int) and item["nb_echecs"] != failures_in_runs:
            return None
        counted_exec += nb_exec

    if counted_exec != total_exec:
        return None
    return data


def _load_performance_section(
    study_name: str,
    study_sha256: str,
    study_settings: dict[str, Any],
    elapsed_s: float,
    engine_version: str,
    results_dir: Path,
    references_dir: Path,
) -> dict[str, Any]:
    """Charge et met en forme la campagne de performance (latence moyenne, P95, taux d'échec)."""
    active_info = {
        "fichier": study_name,
        "plan_sha256": study_sha256,
        "duree_etude_s": round(float(elapsed_s), 3) if _is_num(elapsed_s) else 0.0,
        "note": (
            "Durée mesurée sur l’unique calcul de l’étude active. "
            "Un centile P95 ou un taux d’échec ne peuvent jamais être déduits d’une seule étude."
        ),
    }

    invalid_seen = False
    chosen_source: str | None = None
    validated: dict[str, Any] | None = None
    for source, folder in (("mesures_locales", results_dir), ("reference_versionnee", references_dir)):
        candidate = folder / "performances_ortools.json"
        if not candidate.is_file():
            continue
        try:
            raw_data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            invalid_seen = True
            continue
        checked = _validate_performance_report(raw_data)
        if checked is None:
            invalid_seen = True
            continue
        chosen_source = source
        validated = checked
        break

    if validated is None or chosen_source is None:
        status = "malforme" if invalid_seen else "absent"
        msg = (
            "Le fichier performances_ortools.json présent est incomplet ou malformé."
            if invalid_seen
            else "Aucune campagne de performance enregistrée n’a été trouvée."
        )
        return {
            "statut": status,
            "message": msg + " Exécutez la commande de mesure ci-dessous pour générer un rapport.",
            "etude_active": active_info,
            "commandes_preparation": list(PREPARATION_COMMANDS),
            "resume_global": None,
            "plans": [],
            "plan_par_defaut": None,
            "contexte": None,
        }

    report_version = str(validated.get("code_version") or "inconnu").strip() or "inconnu"
    plans_out = []
    default_plan_id = validated["plans"][0]["plan_id"]
    for item in validated["plans"]:
        same_plan = bool(item["plan_sha256"] and item["plan_sha256"] == study_sha256)
        diffs = _diff_settings(study_settings, item["parametres"]) if same_plan else []
        if same_plan:
            default_plan_id = item["plan_id"]
        plans_out.append(
            {
                "plan_id": item["plan_id"],
                "libelle": item.get("libelle") or item["plan"],
                "plan": item["plan"],
                "plan_sha256": item["plan_sha256"],
                "correspond_plan_courant": same_plan,
                "correspond_reglages_courants": same_plan and not diffs,
                "ecarts_reglages": diffs,
                "nb_executions": int(item["nb_executions"]),
                "nb_succes": int(item.get("nb_succes", item["nb_executions"] - item.get("nb_echecs", 0))),
                "nb_echecs": int(item.get("nb_echecs", 0)),
                "latence_moyenne_ms": round(float(item["latence_moyenne_ms"]), 2),
                "latence_moyenne_s": round(float(item.get("latence_moyenne_s", float(item["latence_moyenne_ms"]) / 1000.0)), 4),
                "latence_p95_ms": round(float(item["latence_p95_ms"]), 2),
                "latence_p95_s": round(float(item.get("latence_p95_s", float(item["latence_p95_ms"]) / 1000.0)), 4),
                "latence_mediane_s": (
                    round(float(item["latence_mediane_s"]), 4) if _is_num(item.get("latence_mediane_s")) else None
                ),
                "latence_min_s": round(float(item["latence_min_s"]), 4) if _is_num(item.get("latence_min_s")) else None,
                "latence_max_s": round(float(item["latence_max_s"]), 4) if _is_num(item.get("latence_max_s")) else None,
                "temps_lecture_moyen_s": (
                    round(float(item["temps_lecture_moyen_s"]), 4)
                    if _is_num(item.get("temps_lecture_moyen_s"))
                    else None
                ),
                "temps_optimisation_moyen_s": (
                    round(float(item["temps_optimisation_moyen_s"]), 4)
                    if _is_num(item.get("temps_optimisation_moyen_s"))
                    else None
                ),
                "taux_echec_pct": round(float(item["taux_echec_pct"]), 2),
                "meilleure_capacite": item.get("meilleure_capacite"),
                "meilleur_score_sur_100": item.get("meilleur_score_sur_100"),
                "grid_step_m": item.get("grid_step_m", DEFAULT_GRID_STEP),
                "parametres": _normalize_trial_params(item["parametres"]),
                "executions": [
                    {
                        "iteration": int(run["iteration"]),
                        "statut": run["statut"],
                        "echec": bool(run["echec"]),
                        "latence_totale_ms": round(float(run["latence_totale_s"]) * 1000.0, 2),
                        "latence_totale_s": round(float(run["latence_totale_s"]), 4),
                        "temps_lecture_ms": round(float(run["temps_lecture_s"]) * 1000.0, 2),
                        "temps_optimisation_ms": round(float(run["temps_optimisation_s"]) * 1000.0, 2),
                        "nb_variantes": int(run.get("nb_variantes", 0)),
                        "meilleure_capacite": int(run.get("meilleure_capacite", 0)),
                        "meilleur_score_sur_100": round(float(run.get("meilleur_score_sur_100", 0.0)), 2),
                        "message": str(run.get("message") or ""),
                    }
                    for run in item["executions"]
                ],
            }
        )

    res = validated["resume_global"]
    return {
        "statut": "disponible" if chosen_source == "mesures_locales" else "reference_versionnee",
        "message": (
            "Campagne locale chargée depuis resultats/performances_ortools.json."
            if chosen_source == "mesures_locales"
            else "Campagne de référence chargée depuis studio_benchmarks/performances_ortools.json."
        ),
        "etude_active": active_info,
        "contexte": {
            "source": chosen_source,
            "source_libelle": (
                "Mesures locales (resultats/)"
                if chosen_source == "mesures_locales"
                else "Référence mesurée versionnée (studio_benchmarks/)"
            ),
            "code_version": report_version,
            "code_version_courante": engine_version,
            "version_identique": (
                report_version != "inconnu"
                and engine_version != "inconnu"
                and report_version == engine_version
            ),
            "methode_centile": str(validated.get("methode_centile") or "interpolation_lineaire_R7"),
            "definition_echec": str(
                validated.get("definition_echec")
                or "Exception lors du chargement/calcul ou aucune variante réalisable (nb_variantes == 0)."
            ),
            "nb_plans": int(validated.get("nb_plans", len(plans_out))),
            "repetitions_par_plan": int(validated.get("repetitions_par_plan", plans_out[0]["nb_executions"])),
            "duree_campagne_s": (
                round(float(validated["duree_campagne_s"]), 2)
                if _is_num(validated.get("duree_campagne_s"))
                else None
            ),
            "note_machine": (
                "Les latences dépendent du poste et de sa charge lors de la mesure ; "
                "elles constituent un relevé expérimental à remesurer après assemblage."
            ),
        },
        "resume_global": {
            "nb_executions": int(res["nb_executions"]),
            "nb_succes": int(res.get("nb_succes", res["nb_executions"] - res.get("nb_echecs", 0))),
            "nb_echecs": int(res.get("nb_echecs", 0)),
            "nb_sans_solution": int(res.get("nb_sans_solution", 0)),
            "nb_erreurs": int(res.get("nb_erreurs", 0)),
            "latence_moyenne_ms": round(float(res["latence_moyenne_ms"]), 2),
            "latence_moyenne_s": round(
                float(res.get("latence_moyenne_s", float(res["latence_moyenne_ms"]) / 1000.0)), 4
            ),
            "latence_p95_ms": round(float(res["latence_p95_ms"]), 2),
            "latence_p95_s": round(
                float(res.get("latence_p95_s", float(res["latence_p95_ms"]) / 1000.0)), 4
            ),
            "latence_mediane_s": (
                round(float(res["latence_mediane_s"]), 4) if _is_num(res.get("latence_mediane_s")) else None
            ),
            "latence_min_s": round(float(res["latence_min_s"]), 4) if _is_num(res.get("latence_min_s")) else None,
            "latence_max_s": round(float(res["latence_max_s"]), 4) if _is_num(res.get("latence_max_s")) else None,
            "taux_echec_pct": round(float(res["taux_echec_pct"]), 2),
        },
        "plan_par_defaut": default_plan_id,
        "plans": plans_out,
        "commandes_preparation": list(PREPARATION_COMMANDS),
    }


def build_benchmarks_payload(
    *,
    plan_name: str,
    plan_sha256: str,
    settings_dict: dict[str, Any],
    elapsed_s: float,
    nb_variantes: int,
    results_dir: Path | None = None,
    references_dir: Path | None = None,
) -> dict[str, Any]:
    """Construit la réponse structurée complète pour GET /studio-api/benchmarks/{token}."""
    res_dir = RESULTS_DIR if results_dir is None else Path(results_dir)
    ref_dir = REFERENCES_DIR if references_dir is None else Path(references_dir)
    engine_version = current_code_version()

    entries, invalid_count = _scan_comparisons(res_dir, ref_dir)

    same_plan_exact: tuple[str, str, dict[str, Any]] | None = None
    same_plan_diff: tuple[str, str, dict[str, Any], list[dict[str, Any]]] | None = None
    other_plans_by_hash: dict[str, tuple[str, str, dict[str, Any]]] = {}

    for source, date_key, report in entries:
        r_hash = report["plan_sha256"]
        trial_params = report["ameliore"]["essais"][0]["parametres"]
        if r_hash == plan_sha256:
            diffs = _diff_settings(settings_dict, trial_params)
            if not diffs:
                if same_plan_exact is None or (
                    same_plan_exact[0] != "mesures_locales" and source == "mesures_locales"
                ) or (same_plan_exact[0] == source and date_key > same_plan_exact[1]):
                    same_plan_exact = (source, date_key, report)
            else:
                if same_plan_diff is None or (
                    same_plan_diff[0] != "mesures_locales" and source == "mesures_locales"
                ) or (same_plan_diff[0] == source and date_key > same_plan_diff[1]):
                    same_plan_diff = (source, date_key, report, diffs)
        else:
            prev = other_plans_by_hash.get(r_hash)
            if prev is None or (
                prev[0] != "mesures_locales" and source == "mesures_locales"
            ) or (prev[0] == source and date_key > prev[1]):
                other_plans_by_hash[r_hash] = (source, date_key, report)

    other_references = [
        _format_comparison(rep, src, engine_version)
        for _, (src, _, rep) in sorted(other_plans_by_hash.items(), key=lambda kv: kv[1][2]["fichier"])
    ]

    if same_plan_exact is not None:
        src, _, rep = same_plan_exact
        formatted = _format_comparison(rep, src, engine_version)
        comp_status = "correspondance_exacte" if src == "mesures_locales" else "reference_plan_courant"
        angle_note = (
            f" L’étude active affiche l’angle {settings_dict.get('angle')}°, "
            "tandis que le benchmark compare systématiquement 45°, 60° et 90°."
            if settings_dict.get("angle") != "auto"
            else ""
        )
        comp_msg = (
            f"Rapport V2 / moteur amélioré vérifié pour l’empreinte SHA-256 de {plan_name} "
            f"et ses réglages courants.{angle_note}"
        )
        comparison_block = {
            "statut": comp_status,
            "correspond_etude_active": True,
            "message": comp_msg,
            "ecarts_reglages": [],
            "rapports_invalides_ignores": invalid_count,
            "rapport_actif": formatted,
            "reference_meme_plan": None,
            "references_autres_plans": other_references,
        }
    elif same_plan_diff is not None:
        src, _, rep, diffs = same_plan_diff
        formatted_ref = _format_comparison(rep, src, engine_version)
        diff_summary = ", ".join(f"{d['libelle']} ({d['etude']} au lieu de {d['rapport']})" for d in diffs)
        comparison_block = {
            "statut": "reglages_modifies",
            "correspond_etude_active": False,
            "message": (
                f"Les paramètres de l’étude active s’écartent du benchmark enregistré pour {plan_name} : "
                f"{diff_summary}. Le rapport ci-dessous est affiché uniquement à titre de référence "
                "avec ses réglages d’origine."
            ),
            "ecarts_reglages": diffs,
            "rapports_invalides_ignores": invalid_count,
            "rapport_actif": None,
            "reference_meme_plan": formatted_ref,
            "references_autres_plans": other_references,
        }
    elif other_references:
        comparison_block = {
            "statut": "autre_plan",
            "correspond_etude_active": False,
            "message": (
                f"Aucun rapport V2 / moteur amélioré n’est enregistré pour l’empreinte SHA-256 du plan actif "
                f"({plan_name}). Aucun résultat d’un autre plan n’est attribué à cette étude. "
                "Vous pouvez consulter séparément les références publiques ci-dessous sous leur propre nom."
            ),
            "ecarts_reglages": [],
            "rapports_invalides_ignores": invalid_count,
            "rapport_actif": None,
            "reference_meme_plan": None,
            "references_autres_plans": other_references,
        }
    else:
        comp_status = "malforme" if invalid_count > 0 else "absent"
        comp_msg = (
            "Les fichiers de comparaison détectés sont incomplets ou malformés."
            if invalid_count > 0
            else "Aucun rapport de comparaison V2 / moteur amélioré n’est disponible."
        )
        comparison_block = {
            "statut": comp_status,
            "correspond_etude_active": False,
            "message": comp_msg + " Exécutez les commandes ci-dessous depuis « Projet 13 - Application ».",
            "ecarts_reglages": [],
            "rapports_invalides_ignores": invalid_count,
            "rapport_actif": None,
            "reference_meme_plan": None,
            "references_autres_plans": [],
        }

    performance_block = _load_performance_section(
        study_name=plan_name,
        study_sha256=plan_sha256,
        study_settings=settings_dict,
        elapsed_s=elapsed_s,
        engine_version=engine_version,
        results_dir=res_dir,
        references_dir=ref_dir,
    )

    return {
        "etude": {
            "fichier": plan_name,
            "plan_sha256": plan_sha256,
            "angle": settings_dict.get("angle", "auto"),
            "min_pmr": settings_dict.get("min_pmr", 2),
            "vision": bool(settings_dict.get("vision", False)),
            "multi_aisle": bool(settings_dict.get("multi_aisle", True)),
            "adaptive_access": bool(settings_dict.get("adaptive_access", False)),
            "solve_seconds": settings_dict.get("solve_seconds", 3.0),
            "temps_secondes": round(float(elapsed_s), 3) if _is_num(elapsed_s) else 0.0,
            "nb_variantes": int(nb_variantes),
            "sans_solution": int(nb_variantes) == 0,
            "code_version_courante": engine_version,
        },
        "comparaison": comparison_block,
        "campagne_performance": performance_block,
        "commandes_preparation": list(PREPARATION_COMMANDS),
    }


def study_benchmarks(
    analysis: Analysis,
    raw: bytes,
    *,
    results_dir: Path | None = None,
    references_dir: Path | None = None,
) -> dict[str, Any]:
    """Point d'entrée serveur à partir d'une étude en mémoire (token Studio)."""
    digest = sha256(raw).hexdigest()
    return build_benchmarks_payload(
        plan_name=analysis.plan.name,
        plan_sha256=digest,
        settings_dict=analysis.settings.model_dump(mode="json"),
        elapsed_s=analysis.elapsed,
        nb_variantes=len(analysis.layouts),
        results_dir=results_dir,
        references_dir=references_dir,
    )


def archived_study_benchmarks(
    saved: dict[str, Any],
    *,
    results_dir: Path | None = None,
    references_dir: Path | None = None,
) -> dict[str, Any]:
    """Point d'entrée serveur à partir d'une étude relue depuis SQLite."""
    settings = Settings.model_validate(saved.get("parametres") or {})
    plan_info = saved.get("plan") or {}
    return build_benchmarks_payload(
        plan_name=str(plan_info.get("fichier") or saved.get("fichier") or "archive.dxf"),
        plan_sha256=str(saved.get("plan_sha256") or ""),
        settings_dict=settings.model_dump(mode="json"),
        elapsed_s=float(saved.get("temps_secondes") or 0.0),
        nb_variantes=len(saved.get("variantes") or []),
        results_dir=results_dir,
        references_dir=references_dir,
    )


def publish_studio_references(
    results_dir: Path = RESULTS_DIR,
    references_dir: Path = REFERENCES_DIR,
) -> list[Path]:
    """Exporte des copies légères (sans plotly_figure) vers studio_benchmarks/ pour copie neuve."""
    references_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in (
        "comparaison_v2_vs_ameliore_01_plan_test_m.json",
        "comparaison_v2_vs_ameliore_plan_vision.json",
    ):
        src = results_dir / name
        if not src.is_file():
            raise FileNotFoundError(f"Rapport source manquant : {src}")
        data = json.loads(src.read_text(encoding="utf-8"))
        if _validate_comparison_report(data) is None:
            raise ValueError(f"Rapport de comparaison invalide : {src}")
        compact = {k: v for k, v in data.items() if k != "plotly_figure"}
        dst = references_dir / name
        dst.write_text(json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append(dst)

    perf_src = results_dir / "performances_ortools.json"
    if not perf_src.is_file():
        raise FileNotFoundError(f"Rapport de performance manquant : {perf_src}")
    perf_data = json.loads(perf_src.read_text(encoding="utf-8"))
    if _validate_performance_report(perf_data) is None:
        raise ValueError(f"Rapport de performance invalide : {perf_src}")
    perf_dst = references_dir / "performances_ortools.json"
    perf_dst.write_text(json.dumps(perf_data, ensure_ascii=False, indent=2), encoding="utf-8")
    written.append(perf_dst)
    return written
