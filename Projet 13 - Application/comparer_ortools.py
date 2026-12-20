"""Comparaison reproductible des implantations OR-Tools à 45°, 60° et 90°.

Exécute ``parking.optimize.analyse`` sur un plan donné avec les mêmes
contraintes (minimum PMR et durée limite de résolution) et produit un
rapport JSON (et CSV) exploitable par le suivi MLflow (tâche #6).
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Iterable

from parking.cad import load_plan
from parking.models import Analysis, Settings
from parking.optimize import analyse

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


def build_trial_record(
    filename: str,
    plan_hash: str,
    angle: int,
    settings: Settings,
    analysis: Analysis,
) -> dict:
    """Convertit le résultat moteur d'un angle en enregistrement structuré."""
    variants = [_serialize_variant(analysis, layout) for layout in analysis.layouts]
    feasible = bool(variants)
    best_capacity = max((v["capacite"] for v in variants), default=0)
    best_score = max((v["score_sur_100"] for v in variants), default=None)
    return {
        "fichier": filename,
        "plan_sha256": plan_hash,
        "angle_deg": angle,
        "parametres": settings.model_dump(mode="json"),
        "temps_calcul_s": round(analysis.elapsed, 4),
        "faisable": feasible,
        "statut": "Réalisable" if feasible else "Sans solution",
        "meilleure_capacite": best_capacity,
        "meilleur_score_sur_100": best_score,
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
            "meilleur_score_sur_100": trial["meilleur_score_sur_100"],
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
        result = analyse(plan, settings)
        trials.append(build_trial_record(plan_path.name, plan_hash, angle, settings, result))

    ranking, infeasible = rank_trials(trials)
    return {
        "schema_version": "1.0",
        "source": "ortools",
        "genere_le": datetime.now(timezone.utc).isoformat(),
        "fichier": plan_path.name,
        "plan_sha256": plan_hash,
        "parametres_communs": {
            "min_pmr": min_pmr,
            "solve_seconds": solve_seconds,
            "angles": list(angles),
            **{k: v for k, v in shared.items() if k not in {"min_pmr", "solve_seconds"}},
        },
        "essais": trials,
        "classement": ranking,
        "essais_sans_solution": infeasible,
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
        f"solve_seconds={report['parametres_communs']['solve_seconds']}"
    )
    print()
    print(f"{'Angle':>6} | {'Statut':<13} | {'Cap.':>4} | {'PMR':>3} | {'Circ.':>6} | {'PMR m':>6} | {'Score':>6} | {'Temps':>6}")
    print("-" * 76)
    for trial in report["essais"]:
        if not trial["faisable"]:
            print(
                f"{trial['angle_deg']:>5}° | {trial['statut']:<13} | {'0':>4} | {'-':>3} | "
                f"{'-':>6} | {'-':>6} | {'-':>6} | {trial['temps_calcul_s']:>5.2f}s"
            )
            continue
        best = max(trial["variantes"], key=lambda v: (v["capacite"], v["score_sur_100"]))
        walk = f"{best['marche_pmr_m']:.2f}" if best["marche_pmr_m"] is not None else "-"
        print(
            f"{trial['angle_deg']:>5}° | {trial['statut']:<13} | {best['capacite']:>4} | {best['pmr']:>3} | "
            f"{best['circulation_sur_100']:>6.2f} | {walk:>6} | {best['score_sur_100']:>6.2f} | "
            f"{trial['temps_calcul_s']:>5.2f}s"
        )
    print()
    if report["classement"]:
        print("Classement (essais faisables uniquement) :")
        for row in report["classement"]:
            print(
                f"  #{row['rang']} · {row['angle_deg']}° — {row['meilleure_capacite']} places max, "
                f"score {row['meilleur_score_sur_100']:.2f}/100 ({row['temps_calcul_s']:.2f} s)"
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
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Dossier de sortie.")
    args = parser.parse_args(argv)

    report = comparer_angles(
        plan_path=args.plan,
        angles=DEFAULT_ANGLES,
        min_pmr=args.min_pmr,
        solve_seconds=args.solve_seconds,
    )
    json_path, csv_path = export_report(report, args.output_dir)
    _print_summary(report)
    print(f"\nExports écrits :\n- {json_path}\n- {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
