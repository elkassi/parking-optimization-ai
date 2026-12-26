"""Comparaison reproductible des implantations OR-Tools à 45°, 60° et 90°.

Exécute ``parking.optimize.analyse`` sur un plan donné avec les mêmes
contraintes (minimum PMR et durée limite de résolution) et produit un
rapport JSON (et CSV) exploitable par le suivi MLflow (tâche #6).
Permet aussi de comparer la référence V2 (pas 0,50 m) au moteur amélioré
(pas 0,25 m), d'étudier les orientations mixtes et d'exporter un graphique
Plotly réutilisable par le frontend.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Iterable

from parking.cad import load_plan
from parking.comparison_chart import export_comparison_chart
from parking.mixed import study_mixed_orientations
from parking.models import Analysis, Settings
from parking.optimize import DEFAULT_GRID_STEP, V2_GRID_STEP, analyse

DEFAULT_PLAN = Path(__file__).resolve().parent / "exemples" / "01_plan_test_m.dxf"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "resultats"
DEFAULT_ANGLES = (45, 60, 90)
CSV_COLUMNS = (
    "plan_sha256",
    "fichier",
    "angle_deg",
    "faisable",
    "statut",
    "temps_calcul_s",
    "min_pmr",
    "solve_seconds",
    "grid_step",
    "variante_id",
    "profil",
    "capacite",
    "pmr",
    "circulation_sur_100",
    "marche_pmr_m",
    "score_sur_100",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "inconnu"


def _serialize_variant(analysis: Analysis, layout) -> dict:
    indicators = analysis.indicators(layout)
    return {
        "id": layout.id,
        "profil": layout.profile,
        "titre": layout.title,
        "statut_solveur": layout.score_status,
        "capacite": indicators["total"],
        "pmr": indicators["pmr"],
        "circulation_sur_100": indicators["circulation_sur_100"],
        "marche_pmr_m": indicators["marche_pmr_m"],
        "score_sur_100": indicators["score_sur_100"],
        "indicateurs": indicators,
    }


def _winner_profiles(variants: list[dict], key: str) -> tuple[float | int | None, list[str]]:
    if not variants:
        return None, []
    best_val = max(v[key] for v in variants)
    profiles = [v["profil"] for v in variants if v[key] == best_val]
    return best_val, profiles


def build_trial_record(
    filename: str,
    plan_hash: str,
    angle: int,
    settings: Settings,
    analysis: Analysis,
    *,
    grid_step: float = DEFAULT_GRID_STEP,
) -> dict:
    """Convertit le résultat moteur d'un angle en enregistrement structuré."""
    variants = [_serialize_variant(analysis, layout) for layout in analysis.layouts]
    feasible = bool(variants)
    best_capacity, cap_profiles = _winner_profiles(variants, "capacite")
    best_score, score_profiles = _winner_profiles(variants, "score_sur_100")
    return {
        "fichier": filename,
        "plan_sha256": plan_hash,
        "angle_deg": angle,
        "grid_step_m": grid_step,
        "parametres": settings.model_dump(mode="json"),
        "temps_calcul_s": round(analysis.elapsed, 4),
        "faisable": feasible,
        "statut": "Réalisable" if feasible else "Sans solution",
        "meilleure_capacite": best_capacity if best_capacity is not None else 0,
        "meilleure_capacite_profils": cap_profiles,
        "meilleur_score_sur_100": best_score,
        "meilleur_score_profils": score_profiles,
        "nb_variantes": len(variants),
        "notes": list(analysis.notes),
        "variantes": variants,
    }


def rank_trials(trials: Iterable[dict]) -> tuple[list[dict], list[dict]]:
    """Classe uniquement les essais faisables et liste ceux sans solution."""
    feasible = [trial for trial in trials if trial["faisable"]]
    infeasible = [
        {
            "angle_deg": trial["angle_deg"],
            "statut": trial["statut"],
            "temps_calcul_s": trial["temps_calcul_s"],
            "notes": trial["notes"],
        }
        for trial in trials
        if not trial["faisable"]
    ]
    ordered = sorted(
        feasible,
        key=lambda t: (
            t["meilleure_capacite"],
            t["meilleur_score_sur_100"] if t["meilleur_score_sur_100"] is not None else -1.0,
            -t["temps_calcul_s"],
        ),
        reverse=True,
    )
    ranking = [
        {
            "rang": index,
            "angle_deg": trial["angle_deg"],
            "meilleure_capacite": trial["meilleure_capacite"],
            "meilleure_capacite_profils": trial.get("meilleure_capacite_profils", []),
            "meilleur_score_sur_100": trial["meilleur_score_sur_100"],
            "meilleur_score_profils": trial.get("meilleur_score_profils", []),
            "nb_variantes": trial["nb_variantes"],
            "temps_calcul_s": trial["temps_calcul_s"],
        }
        for index, trial in enumerate(ordered, start=1)
    ]
    return ranking, infeasible


def comparer_angles(
    plan_path: Path = DEFAULT_PLAN,
    *,
    angles: Iterable[int] = DEFAULT_ANGLES,
    min_pmr: int = 2,
    solve_seconds: float = 3.0,
    base_settings: dict | None = None,
    grid_step: float = DEFAULT_GRID_STEP,
) -> dict:
    """Lance les essais OR-Tools sur chaque angle avec des paramètres constants."""
    plan_path = Path(plan_path)
    raw = plan_path.read_bytes()
    plan_hash = sha256_bytes(raw)
    shared = dict(base_settings or {})
    shared["min_pmr"] = min_pmr
    shared["solve_seconds"] = solve_seconds

    trials = []
    for angle in angles:
        settings = Settings(**{**shared, "angle": angle})
        plan = load_plan(plan_path.name, raw, settings)
        result = analyse(plan, settings, grid_step=grid_step)
        trials.append(
            build_trial_record(plan_path.name, plan_hash, angle, settings, result, grid_step=grid_step)
        )

    ranking, infeasible = rank_trials(trials)
    return {
        "schema_version": "1.1",
        "source": "ortools",
        "code_version": _git_commit(),
        "genere_le": datetime.now(timezone.utc).isoformat(),
        "fichier": plan_path.name,
        "plan_sha256": plan_hash,
        "grid_step_m": grid_step,
        "parametres_communs": {
            "min_pmr": min_pmr,
            "solve_seconds": solve_seconds,
            "angles": list(angles),
            "grid_step_m": grid_step,
            **{k: v for k, v in shared.items() if k not in {"min_pmr", "solve_seconds"}},
        },
        "essais": trials,
        "classement": ranking,
        "essais_sans_solution": infeasible,
    }


def _best_cap_variant(trial: dict) -> dict | None:
    if not trial["variantes"]:
        return None
    return max(trial["variantes"], key=lambda v: (v["capacite"], v["score_sur_100"]))


def comparer_v2_vs_ameliore(
    plan_path: Path = DEFAULT_PLAN,
    *,
    angles: Iterable[int] = DEFAULT_ANGLES,
    min_pmr: int = 2,
    solve_seconds: float = 3.0,
    base_settings: dict | None = None,
    include_mixed: bool = True,
) -> dict:
    """Compare la référence V2 (pas 0,50 m) au moteur amélioré (pas 0,25 m)."""
    angle_list = list(angles)
    v2 = comparer_angles(
        plan_path,
        angles=angle_list,
        min_pmr=min_pmr,
        solve_seconds=solve_seconds,
        base_settings=base_settings,
        grid_step=V2_GRID_STEP,
    )
    improved = comparer_angles(
        plan_path,
        angles=angle_list,
        min_pmr=min_pmr,
        solve_seconds=solve_seconds,
        base_settings=base_settings,
        grid_step=DEFAULT_GRID_STEP,
    )
    deltas = []
    for old_t, new_t in zip(v2["essais"], improved["essais"], strict=True):
        old_v = _best_cap_variant(old_t)
        new_v = _best_cap_variant(new_t)
        old_res = old_v["indicateurs"]["surface_libre_m2"] if old_v else None
        new_res = new_v["indicateurs"]["surface_libre_m2"] if new_v else None
        deltas.append({
            "angle_deg": old_t["angle_deg"],
            "v2_capacite": old_t["meilleure_capacite"],
            "ameliore_capacite": new_t["meilleure_capacite"],
            "delta_capacite": new_t["meilleure_capacite"] - old_t["meilleure_capacite"],
            "v2_score_max": old_t["meilleur_score_sur_100"],
            "ameliore_score_max": new_t["meilleur_score_sur_100"],
            "delta_score_max": (
                round(new_t["meilleur_score_sur_100"] - old_t["meilleur_score_sur_100"], 2)
                if old_t["meilleur_score_sur_100"] is not None and new_t["meilleur_score_sur_100"] is not None
                else None
            ),
            "v2_surface_libre_m2": old_res,
            "ameliore_surface_libre_m2": new_res,
            "delta_surface_libre_m2": (
                round(new_res - old_res, 2) if old_res is not None and new_res is not None else None
            ),
            "v2_temps_s": old_t["temps_calcul_s"],
            "ameliore_temps_s": new_t["temps_calcul_s"],
            "delta_temps_s": round(new_t["temps_calcul_s"] - old_t["temps_calcul_s"], 4),
        })

    mixed_results = []
    if include_mixed:
        plan_path = Path(plan_path)
        shared = dict(base_settings or {})
        shared["min_pmr"] = min_pmr
        shared["solve_seconds"] = solve_seconds
        settings = Settings(**shared)
        plan = load_plan(plan_path.name, plan_path.read_bytes(), settings)
        ref_cap = max((t["meilleure_capacite"] for t in improved["essais"]), default=None) or None
        mixed_results = study_mixed_orientations(
            plan, settings, grid_step=DEFAULT_GRID_STEP, reference_best_capacity=ref_cap
        )

    return {
        "schema_version": "1.0",
        "code_version": improved.get("code_version", "inconnu"),
        "fichier": Path(plan_path).name,
        "plan_sha256": improved["plan_sha256"],
        "parametres_communs": {
            "min_pmr": min_pmr,
            "solve_seconds": solve_seconds,
            "angles": angle_list,
            **(base_settings or {}),
        },
        "v2": v2,
        "ameliore": improved,
        "deltas": deltas,
        "etude_mixte": mixed_results,
    }


def export_report(report: dict, output_dir: Path = DEFAULT_OUTPUT_DIR) -> tuple[Path, Path]:
    """Écrit le rapport JSON et le tableau CSV plat pour MLflow."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "comparaison_ortools.json"
    csv_path = output_dir / "comparaison_ortools.csv"

    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for trial in report["essais"]:
            common = {
                "plan_sha256": trial["plan_sha256"],
                "fichier": trial["fichier"],
                "angle_deg": trial["angle_deg"],
                "faisable": trial["faisable"],
                "statut": trial["statut"],
                "temps_calcul_s": trial["temps_calcul_s"],
                "min_pmr": trial["parametres"]["min_pmr"],
                "solve_seconds": trial["parametres"]["solve_seconds"],
                "grid_step": trial.get("grid_step_m", report.get("grid_step_m", "")),
            }
            if not trial["variantes"]:
                writer.writerow({**common, "variante_id": "", "profil": "", "capacite": 0, "pmr": 0,
                                 "circulation_sur_100": "", "marche_pmr_m": "", "score_sur_100": ""})
                continue
            for variant in trial["variantes"]:
                writer.writerow({
                    **common,
                    "variante_id": variant["id"],
                    "profil": variant["profil"],
                    "capacite": variant["capacite"],
                    "pmr": variant["pmr"],
                    "circulation_sur_100": variant["circulation_sur_100"],
                    "marche_pmr_m": variant["marche_pmr_m"] if variant["marche_pmr_m"] is not None else "",
                    "score_sur_100": variant["score_sur_100"],
                })
    return json_path, csv_path


def _print_summary(report: dict) -> None:
    print(f"Plan : {report['fichier']} (SHA-256 : {report['plan_sha256'][:16]}...)")
    print(
        f"Paramètres : min_pmr={report['parametres_communs']['min_pmr']}, "
        f"solve_seconds={report['parametres_communs']['solve_seconds']}, "
        f"grid_step={report['parametres_communs']['grid_step_m']} m"
    )
    print()
    print(f"{'Angle':>6} | {'Statut':<13} | {'Cap.':>4} | {'Profils':<7} | {'Score max':>9} | {'Profils':<7} | {'Temps':>6}")
    print("-" * 74)
    for trial in report["essais"]:
        if not trial["faisable"]:
            print(
                f"{trial['angle_deg']:>5}° | {trial['statut']:<13} | {'0':>4} | {'-':<7} | "
                f"{'-':>9} | {'-':<7} | {trial['temps_calcul_s']:>5.2f}s"
            )
            continue
        cap_p = ",".join(trial.get("meilleure_capacite_profils", []))
        sc_p = ",".join(trial.get("meilleur_score_profils", []))
        print(
            f"{trial['angle_deg']:>5}° | {trial['statut']:<13} | {trial['meilleure_capacite']:>4} | {cap_p:<7} | "
            f"{trial['meilleur_score_sur_100']:>9.2f} | {sc_p:<7} | {trial['temps_calcul_s']:>5.2f}s"
        )
    print()
    if report["classement"]:
        print("Classement (essais faisables uniquement) :")
        for row in report["classement"]:
            cap_p = ",".join(row.get("meilleure_capacite_profils", []))
            sc_p = ",".join(row.get("meilleur_score_profils", []))
            print(
                f"  #{row['rang']} · {row['angle_deg']}° — {row['meilleure_capacite']} places max ({cap_p}), "
                f"score max {row['meilleur_score_sur_100']:.2f}/100 ({sc_p}) [{row['temps_calcul_s']:.2f} s]"
            )
    else:
        print("Classement : aucun essai faisable.")
    if report["essais_sans_solution"]:
        angles_str = ", ".join(f"{e['angle_deg']}°" for e in report["essais_sans_solution"])
        print(f"Exclus du classement (sans solution) : {angles_str}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Comparer les implantations OR-Tools à 45°, 60° et 90°.")
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN, help="Chemin du plan DXF/DWG.")
    parser.add_argument("--min-pmr", type=int, default=2, help="Nombre minimal de places PMR.")
    parser.add_argument("--solve-seconds", type=float, default=3.0, help="Durée limite par résolution (s).")
    parser.add_argument("--vision", action="store_true", help="Activer la détection OpenCV (ex. plan_vision.dxf).")
    parser.add_argument("--compare-v2", action="store_true", help="Comparer V2 vs moteur amélioré et générer le graphique Plotly.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Dossier de sortie.")
    args = parser.parse_args(argv)

    base = {"vision": True} if args.vision else None
    if args.compare_v2:
        comparison = comparer_v2_vs_ameliore(
            plan_path=args.plan,
            angles=DEFAULT_ANGLES,
            min_pmr=args.min_pmr,
            solve_seconds=args.solve_seconds,
            base_settings=base,
        )
        json_path, csv_path = export_report(comparison["ameliore"], args.output_dir)
        stem = f"comparaison_v2_vs_ameliore_{args.plan.stem}"
        html_path, comp_json_path = export_comparison_chart(comparison, args.output_dir, stem=stem)
        _print_summary(comparison["ameliore"])
        print("\nComparaison V2 (0,50 m) vs Amélioré (0,25 m) :")
        for d in comparison["deltas"]:
            print(
                f"  {d['angle_deg']:>2}° : cap {d['v2_capacite']} → {d['ameliore_capacite']} ({d['delta_capacite']:+d}), "
                f"score max {d['v2_score_max']} → {d['ameliore_score_max']} ({d['delta_score_max']}), "
                f"libre {d['v2_surface_libre_m2']} → {d['ameliore_surface_libre_m2']} m², "
                f"temps {d['v2_temps_s']:.2f}s → {d['ameliore_temps_s']:.2f}s"
            )
        print(f"\nExports écrits :\n- {json_path}\n- {csv_path}\n- {html_path}\n- {comp_json_path}")
        return 0

    report = comparer_angles(
        plan_path=args.plan,
        angles=DEFAULT_ANGLES,
        min_pmr=args.min_pmr,
        solve_seconds=args.solve_seconds,
        base_settings=base,
    )
    json_path, csv_path = export_report(report, args.output_dir)
    _print_summary(report)
    print(f"\nExports écrits :\n- {json_path}\n- {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
