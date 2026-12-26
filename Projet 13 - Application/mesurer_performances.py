"""Campagne de mesure de performance du moteur OR-Tools (latence moyenne, P95 et taux d'échec)."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
from time import perf_counter
from typing import Sequence

from pydantic import ValidationError

from parking.cad import load_plan
from parking.models import PlanError, Settings
from parking.optimize import DEFAULT_GRID_STEP, analyse

ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "exemples"
DEFAULT_OUTPUT_DIR = ROOT / "resultats"

CSV_COLUMNS = (
    "plan_id",
    "libelle",
    "plan",
    "plan_sha256",
    "code_version",
    "repetitions",
    "nb_succes",
    "nb_echecs",
    "nb_sans_solution",
    "nb_erreurs",
    "taux_echec",
    "taux_echec_pct",
    "latence_moyenne_s",
    "latence_moyenne_ms",
    "latence_p95_s",
    "latence_p95_ms",
    "latence_mediane_s",
    "latence_min_s",
    "latence_max_s",
    "ecart_type_s",
    "temps_lecture_moyen_s",
    "temps_optimisation_moyen_s",
    "meilleure_capacite",
    "meilleur_score_sur_100",
    "nb_variantes",
    "vision",
    "multi_aisle",
    "adaptive_access",
    "min_pmr",
    "solve_seconds",
    "grid_step_m",
)


@dataclass(frozen=True)
class BenchmarkCase:
    """Définition d'un cas de mesure reproductible sur un plan CAO."""

    case_id: str
    label: str
    path: Path
    settings: Settings = field(default_factory=Settings)
    grid_step: float = DEFAULT_GRID_STEP


CAS_PAR_DEFAUT: tuple[BenchmarkCase, ...] = (
    BenchmarkCase(
        case_id="garage",
        label="Garage annoté 34x22 m (auto 90/60/45°)",
        path=EXAMPLES / "01_plan_test_m.dxf",
        settings=Settings(),
    ),
    BenchmarkCase(
        case_id="vision",
        label="Garage OpenCV 38x26 m (détection activée)",
        path=EXAMPLES / "plan_vision.dxf",
        settings=Settings(vision=True),
    ),
    BenchmarkCase(
        case_id="contour",
        label="Contour enseignant (réseau multi-allées)",
        path=EXAMPLES / "terrain-exemple.dxf",
        settings=Settings(),
    ),
    BenchmarkCase(
        case_id="aile_l",
        label="Plan synthétique S02 · Aile en L",
        path=EXAMPLES / "synthetiques" / "S02_aile_L.dxf",
        settings=Settings(),
    ),
    BenchmarkCase(
        case_id="rampe_adaptative",
        label="Tanger Mghogha 05 · Rampe étroite (accès adaptatif)",
        path=EXAMPLES / "maroc" / "mghogha" / "Tanger_Mghogha_05_rampe_estimation.dxf",
        settings=Settings(adaptive_access=True),
    ),
)

CAS_TEMOINS_ECHEC: tuple[BenchmarkCase, ...] = (
    BenchmarkCase(
        case_id="monte_voitures_sans_donnees",
        label="Tanger Mghogha 02 · Monte-voitures non spécifié",
        path=EXAMPLES / "maroc" / "mghogha" / "Tanger_Mghogha_02_monte_voitures_estimation.dxf",
        settings=Settings(adaptive_access=True),
    ),
)


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "inconnu"


def percentile(values: Sequence[float], q: float) -> float:
    """Calcule le centile q (0..100) par interpolation linéaire (convention R-7 / NumPy)."""
    if not values:
        raise ValueError("Impossible de calculer un centile sur une séquence vide.")
    if not 0.0 <= q <= 100.0:
        raise ValueError("Le centile q doit être compris entre 0 et 100.")
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    position = (q / 100.0) * (len(ordered) - 1)
    lo = math.floor(position)
    hi = math.ceil(position)
    weight = position - lo
    return ordered[lo] * (1.0 - weight) + ordered[hi] * weight


def summarize_runs(runs: Sequence[dict]) -> dict:
    """Agrège une série d'exécutions en latence moyenne, P95 et taux d'échec."""
    if not runs:
        raise ValueError("Aucune exécution à résumer.")
    latencies = [float(item["latence_totale_s"]) for item in runs]
    load_times = [float(item["temps_lecture_s"]) for item in runs]
    solve_times = [float(item["temps_optimisation_s"]) for item in runs]

    total = len(runs)
    errors = sum(1 for item in runs if item["statut"] == "erreur")
    no_solution = sum(1 for item in runs if item["statut"] == "sans_solution")
    failures = sum(1 for item in runs if item["echec"])
    successes = total - failures

    mean_s = statistics.fmean(latencies)
    p95_s = percentile(latencies, 95.0)
    median_s = percentile(latencies, 50.0)
    min_s = min(latencies)
    max_s = max(latencies)
    std_s = statistics.pstdev(latencies) if total > 1 else 0.0
    failure_rate = failures / total

    return {
        "nb_executions": total,
        "nb_succes": successes,
        "nb_echecs": failures,
        "nb_sans_solution": no_solution,
        "nb_erreurs": errors,
        "taux_echec": round(failure_rate, 6),
        "taux_echec_pct": round(failure_rate * 100.0, 2),
        "latence_moyenne_s": round(mean_s, 6),
        "latence_moyenne_ms": round(mean_s * 1000.0, 2),
        "latence_p95_s": round(p95_s, 6),
        "latence_p95_ms": round(p95_s * 1000.0, 2),
        "latence_mediane_s": round(median_s, 6),
        "latence_min_s": round(min_s, 6),
        "latence_max_s": round(max_s, 6),
        "ecart_type_s": round(std_s, 6),
        "temps_lecture_moyen_s": round(statistics.fmean(load_times), 6),
        "temps_optimisation_moyen_s": round(statistics.fmean(solve_times), 6),
    }


def _execute_once(case: BenchmarkCase, raw: bytes, iteration: int) -> dict:
    t0 = perf_counter()
    load_elapsed = 0.0
    solve_elapsed = 0.0
    try:
        t_load = perf_counter()
        plan = load_plan(case.path.name, raw, case.settings)
        load_elapsed = perf_counter() - t_load

        t_solve = perf_counter()
        result = analyse(plan, case.settings, grid_step=case.grid_step)
        solve_elapsed = perf_counter() - t_solve
        total_elapsed = perf_counter() - t0

        if result.layouts:
            best_cap = max(layout.count for layout in result.layouts)
            best_score = round(max(layout.score for layout in result.layouts), 2)
            return {
                "iteration": iteration,
                "statut": "succes",
                "echec": False,
                "latence_totale_s": round(total_elapsed, 6),
                "temps_lecture_s": round(load_elapsed, 6),
                "temps_optimisation_s": round(solve_elapsed, 6),
                "nb_variantes": len(result.layouts),
                "meilleure_capacite": best_cap,
                "meilleur_score_sur_100": best_score,
                "message": "",
            }
        return {
            "iteration": iteration,
            "statut": "sans_solution",
            "echec": True,
            "latence_totale_s": round(total_elapsed, 6),
            "temps_lecture_s": round(load_elapsed, 6),
            "temps_optimisation_s": round(solve_elapsed, 6),
            "nb_variantes": 0,
            "meilleure_capacite": 0,
            "meilleur_score_sur_100": 0.0,
            "message": result.notes[0] if result.notes else "Aucune variante réalisable.",
        }
    except (PlanError, ValidationError, Exception) as exc:
        total_elapsed = perf_counter() - t0
        return {
            "iteration": iteration,
            "statut": "erreur",
            "echec": True,
            "latence_totale_s": round(total_elapsed, 6),
            "temps_lecture_s": round(load_elapsed, 6),
            "temps_optimisation_s": round(solve_elapsed, 6),
            "nb_variantes": 0,
            "meilleure_capacite": 0,
            "meilleur_score_sur_100": 0.0,
            "message": f"{type(exc).__name__}: {exc}",
        }


def mesurer_plan(case: BenchmarkCase, repetitions: int = 5, *, code_version: str | None = None) -> dict:
    """Répète le chargement CAO et l'optimisation OR-Tools sur un plan donné."""
    if repetitions < 1:
        raise ValueError("Le nombre de répétitions doit être supérieur ou égal à 1.")
    commit = code_version or _git_commit()
    if case.path.is_file():
        raw = case.path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        runs = [_execute_once(case, raw, idx) for idx in range(1, repetitions + 1)]
    else:
        digest = ""
        runs = [
            {
                "iteration": idx,
                "statut": "erreur",
                "echec": True,
                "latence_totale_s": 0.0,
                "temps_lecture_s": 0.0,
                "temps_optimisation_s": 0.0,
                "nb_variantes": 0,
                "meilleure_capacite": 0,
                "meilleur_score_sur_100": 0.0,
                "message": f"Fichier introuvable : {case.path}",
            }
            for idx in range(1, repetitions + 1)
        ]

    summary = summarize_runs(runs)
    best_cap = max((item["meilleure_capacite"] for item in runs), default=0)
    best_score = max((item["meilleur_score_sur_100"] for item in runs), default=0.0)
    max_variants = max((item["nb_variantes"] for item in runs), default=0)

    return {
        "plan_id": case.case_id,
        "libelle": case.label,
        "plan": case.path.name,
        "chemin_relatif": str(case.path.relative_to(ROOT)).replace("\\", "/")
        if case.path.is_relative_to(ROOT)
        else str(case.path),
        "plan_sha256": digest,
        "code_version": commit,
        "repetitions": repetitions,
        "parametres": case.settings.model_dump(mode="json"),
        "grid_step_m": case.grid_step,
        **summary,
        "meilleure_capacite": best_cap,
        "meilleur_score_sur_100": round(best_score, 2),
        "nb_variantes": max_variants,
        "executions": runs,
    }


def mesurer_performances(
    cases: Sequence[BenchmarkCase] | None = None,
    repetitions: int = 5,
) -> dict:
    """Exécute la campagne complète sur plusieurs plans et consolide les indicateurs globaux."""
    if repetitions < 1:
        raise ValueError("Le nombre de répétitions doit être supérieur ou égal à 1.")
    selected = tuple(CAS_PAR_DEFAUT if cases is None else cases)
    if not selected:
        raise ValueError("Sélectionnez au moins un plan à mesurer.")

    commit = _git_commit()
    t0 = perf_counter()
    plan_reports = [mesurer_plan(case, repetitions=repetitions, code_version=commit) for case in selected]
    wall_elapsed = round(perf_counter() - t0, 4)

    all_runs = [run for item in plan_reports for run in item["executions"]]
    global_summary = summarize_runs(all_runs)

    return {
        "code_version": commit,
        "methode_centile": "interpolation_lineaire_R7",
        "definition_echec": "Exception lors du chargement/calcul ou aucune variante réalisable (nb_variantes == 0).",
        "nb_plans": len(plan_reports),
        "repetitions_par_plan": repetitions,
        "duree_campagne_s": wall_elapsed,
        "resume_global": global_summary,
        "plans": plan_reports,
    }


def exporter_performances(
    report: dict,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    stem: str = "performances_ortools",
) -> tuple[Path, Path]:
    """Enregistre les résultats détaillés en JSON et le tableau synthétique en CSV."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"

    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for item in report["plans"]:
            params = item["parametres"]
            writer.writerow(
                {
                    "plan_id": item["plan_id"],
                    "libelle": item["libelle"],
                    "plan": item["plan"],
                    "plan_sha256": item["plan_sha256"],
                    "code_version": item["code_version"],
                    "repetitions": item["repetitions"],
                    "nb_succes": item["nb_succes"],
                    "nb_echecs": item["nb_echecs"],
                    "nb_sans_solution": item["nb_sans_solution"],
                    "nb_erreurs": item["nb_erreurs"],
                    "taux_echec": item["taux_echec"],
                    "taux_echec_pct": item["taux_echec_pct"],
                    "latence_moyenne_s": item["latence_moyenne_s"],
                    "latence_moyenne_ms": item["latence_moyenne_ms"],
                    "latence_p95_s": item["latence_p95_s"],
                    "latence_p95_ms": item["latence_p95_ms"],
                    "latence_mediane_s": item["latence_mediane_s"],
                    "latence_min_s": item["latence_min_s"],
                    "latence_max_s": item["latence_max_s"],
                    "ecart_type_s": item["ecart_type_s"],
                    "temps_lecture_moyen_s": item["temps_lecture_moyen_s"],
                    "temps_optimisation_moyen_s": item["temps_optimisation_moyen_s"],
                    "meilleure_capacite": item["meilleure_capacite"],
                    "meilleur_score_sur_100": item["meilleur_score_sur_100"],
                    "nb_variantes": item["nb_variantes"],
                    "vision": params["vision"],
                    "multi_aisle": params["multi_aisle"],
                    "adaptive_access": params["adaptive_access"],
                    "min_pmr": params["min_pmr"],
                    "solve_seconds": params["solve_seconds"],
                    "grid_step_m": item["grid_step_m"],
                }
            )
    return json_path, csv_path


def _afficher_rapport(report: dict, json_path: Path, csv_path: Path) -> None:
    resume = report["resume_global"]
    print(f"Commit : {report['code_version']}")
    print(
        f"Campagne : {report['nb_plans']} plan(s) x {report['repetitions_par_plan']} répétition(s) "
        f"= {resume['nb_executions']} exécution(s) en {report['duree_campagne_s']:.2f} s"
    )
    print("-" * 102)
    print(
        f"{'Plan':<24} | {'Succès':>7} | {'Échec %':>7} | {'Moyenne':>10} | "
        f"{'P95':>10} | {'Min..Max':>17} | {'Places':>6}"
    )
    print("-" * 102)
    for item in report["plans"]:
        succes_ratio = f"{item['nb_succes']}/{item['repetitions']}"
        plage = f"{item['latence_min_s']:.3f}..{item['latence_max_s']:.3f} s"
        print(
            f"{item['plan_id']:<24} | {succes_ratio:>7} | {item['taux_echec_pct']:>6.2f}% | "
            f"{item['latence_moyenne_ms']:>7.1f} ms | {item['latence_p95_ms']:>7.1f} ms | "
            f"{plage:>17} | {item['meilleure_capacite']:>6}"
        )
    print("-" * 102)
    print(
        f"GLOBAL ({resume['nb_executions']} calculs) : "
        f"latence moyenne = {resume['latence_moyenne_ms']:.2f} ms ({resume['latence_moyenne_s']:.4f} s) | "
        f"P95 = {resume['latence_p95_ms']:.2f} ms ({resume['latence_p95_s']:.4f} s) | "
        f"taux d'échec = {resume['taux_echec_pct']:.2f}% ({resume['nb_echecs']}/{resume['nb_executions']})"
    )
    print(f"JSON : {json_path}")
    print(f"CSV  : {csv_path}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Répète les calculs OR-Tools sur plusieurs plans et mesure la latence moyenne, le P95 et le taux d'échec."
    )
    parser.add_argument(
        "--repetitions",
        type=int,
        default=5,
        help="Nombre d'exécutions répétées par plan (défaut : 5).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Répertoire de sortie pour performances_ortools.json et .csv (défaut : resultats/).",
    )
    parser.add_argument(
        "--inclure-cas-echec",
        action="store_true",
        help="Ajoute un cas témoin sans solution (monte-voitures non spécifié) à la campagne.",
    )
    parser.add_argument(
        "--plans",
        nargs="*",
        default=None,
        help="Filtrer par identifiants de cas (ex. garage vision contour aile_l rampe_adaptative).",
    )
    args = parser.parse_args(argv)

    catalogue = list(CAS_PAR_DEFAUT)
    if args.inclure_cas_echec:
        catalogue.extend(CAS_TEMOINS_ECHEC)
    if args.plans:
        wanted = set(args.plans)
        unknown = wanted - {c.case_id for c in catalogue}
        if unknown:
            parser.error(f"Identifiant(s) de plan inconnu(s) : {', '.join(sorted(unknown))}")
        catalogue = [c for c in catalogue if c.case_id in wanted]

    report = mesurer_performances(catalogue, repetitions=args.repetitions)
    json_path, csv_path = exporter_performances(report, output_dir=args.output_dir)
    _afficher_rapport(report, json_path, csv_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
