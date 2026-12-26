"""Évaluation de la détection OpenCV sur plan_vision.dxf (Issue #3).

Compare l'analyse avec et sans détection OpenCV, associe chaque prédiction à
au plus un objet terrain de même classe selon un seuil IoU documenté (0.50),
et exporte les métriques par classe (correctes, erronées, manquées) vers
resultats/evaluation_vision.json, resultats/evaluation_vision.csv et
resultats/evaluation_vision_modes.csv pour MLflow (#6).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import time

from shapely.geometry import Point, Polygon

from parking.cad import load_plan, physical_obstacles
from parking.models import Settings
from parking.optimize import analyse

SEUIL_IOU = 0.50
CLASSES_CIBLES = ("mur", "poteau", "escalier", "porte")

BASE_DIR = Path(__file__).resolve().parent
PLAN_PATH = BASE_DIR / "exemples" / "plan_vision.dxf"
GT_PATH = BASE_DIR / "exemples" / "plan_vision_ground_truth.json"
RESULTATS_DIR = BASE_DIR / "resultats"

CHAMPS_CSV = [
    "plan",
    "plan_sha256",
    "seuil_iou",
    "classe",
    "attendus",
    "detectes",
    "correctes",
    "erronees",
    "manquees",
    "precision",
    "rappel",
    "f1",
]

CHAMPS_MODES_CSV = [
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
]


@dataclass(frozen=True)
class ObjetAnnote:
    id: str
    classe: str
    geometry: Polygon
    calque: str = ""


def _secteur(
    charniere: list[float],
    rayon: float,
    debut_deg: float,
    fin_deg: float,
    steps: int = 32,
) -> Polygon:
    cx, cy = charniere
    angles = [
        math.radians(debut_deg + (fin_deg - debut_deg) * i / steps)
        for i in range(steps + 1)
    ]
    arc = [(cx + rayon * math.cos(a), cy + rayon * math.sin(a)) for a in angles]
    return Polygon([(cx, cy), *arc])


def charger_verite_terrain(path: Path = GT_PATH) -> list[ObjetAnnote]:
    data = json.loads(path.read_text(encoding="utf-8"))
    objets: list[ObjetAnnote] = []
    for item in data["objets"]:
        forme = item["forme"]
        if forme == "polygon":
            geom = Polygon(item["coords"])
        elif forme == "circle":
            cx, cy = item["centre"]
            geom = Point(cx, cy).buffer(float(item["rayon"]), quad_segs=64)
        elif forme == "sector":
            geom = _secteur(
                item["charniere"],
                float(item["rayon"]),
                float(item["angle_debut_deg"]),
                float(item["angle_fin_deg"]),
            )
        else:
            raise ValueError(f"Forme non supportée : {forme}")
        objets.append(
            ObjetAnnote(
                id=item["id"],
                classe=item["classe"],
                geometry=geom,
                calque=item.get("calque", ""),
            )
        )
    return objets


def calculer_iou(geom_a, geom_b) -> float:
    if geom_a.is_empty or geom_b.is_empty:
        return 0.0
    inter = geom_a.intersection(geom_b).area
    if inter <= 0.0:
        return 0.0
    union = geom_a.union(geom_b).area
    return float(inter / union) if union > 0.0 else 0.0


def _calculer_ratios(
    correctes: int,
    erronees: int,
    manquees: int,
) -> tuple[float | None, float | None, float | None]:
    denom_p = correctes + erronees
    denom_r = correctes + manquees
    precision = round(correctes / denom_p, 4) if denom_p > 0 else None
    rappel = round(correctes / denom_r, 4) if denom_r > 0 else None
    if precision is None or rappel is None:
        f1 = None
    elif (precision + rappel) == 0.0:
        f1 = 0.0
    else:
        f1 = round(2.0 * precision * rappel / (precision + rappel), 4)
    return precision, rappel, f1


def evaluer_detections(
    predictions: list[ObjetAnnote],
    verite_terrain: list[ObjetAnnote],
    seuil_iou: float = SEUIL_IOU,
    classes: tuple[str, ...] = CLASSES_CIBLES,
) -> dict:
    """Associe chaque prédiction à au plus un objet VT de même classe (IoU >= seuil)."""
    par_classe: dict[str, dict] = {}
    appariements: list[dict] = []

    for classe in classes:
        preds_c = [p for p in predictions if p.classe == classe]
        gts_c = [g for g in verite_terrain if g.classe == classe]

        paires: list[tuple[float, int, int]] = []
        for idx_p, pred in enumerate(preds_c):
            for idx_g, gt in enumerate(gts_c):
                iou = calculer_iou(pred.geometry, gt.geometry)
                if iou >= seuil_iou:
                    paires.append((iou, idx_p, idx_g))
        paires.sort(key=lambda t: t[0], reverse=True)

        preds_associees: set[int] = set()
        gts_associes: set[int] = set()
        for iou, idx_p, idx_g in paires:
            if idx_p in preds_associees or idx_g in gts_associes:
                continue
            preds_associees.add(idx_p)
            gts_associes.add(idx_g)
            appariements.append(
                {
                    "classe": classe,
                    "prediction_id": preds_c[idx_p].id,
                    "verite_terrain_id": gts_c[idx_g].id,
                    "iou": round(iou, 4),
                }
            )

        correctes = len(preds_associees)
        erronees = len(preds_c) - correctes
        manquees = len(gts_c) - len(gts_associes)
        precision, rappel, f1 = _calculer_ratios(correctes, erronees, manquees)

        par_classe[classe] = {
            "attendus": len(gts_c),
            "detectes": len(preds_c),
            "correctes": correctes,
            "erronees": erronees,
            "manquees": manquees,
            "precision": precision,
            "rappel": rappel,
            "f1": f1,
        }

    tot_attendus = sum(m["attendus"] for m in par_classe.values())
    tot_detectes = sum(m["detectes"] for m in par_classe.values())
    tot_correctes = sum(m["correctes"] for m in par_classe.values())
    tot_erronees = sum(m["erronees"] for m in par_classe.values())
    tot_manquees = sum(m["manquees"] for m in par_classe.values())
    tot_precision, tot_rappel, tot_f1 = _calculer_ratios(
        tot_correctes,
        tot_erronees,
        tot_manquees,
    )

    return {
        "seuil_iou": seuil_iou,
        "par_classe": par_classe,
        "total": {
            "attendus": tot_attendus,
            "detectes": tot_detectes,
            "correctes": tot_correctes,
            "erronees": tot_erronees,
            "manquees": tot_manquees,
            "precision": tot_precision,
            "rappel": tot_rappel,
            "f1": tot_f1,
        },
        "appariements": appariements,
    }


def _resume_layouts(res) -> dict:
    layouts = list(getattr(res, "layouts", []) or [])
    if not layouts:
        return {
            "nb_variantes": 0,
            "capacite_max": 0,
            "meilleure_variante": None,
            "capacite_meilleur_score": 0,
            "score_sur_100": None,
        }
    best = max(layouts, key=lambda l: l.score)
    return {
        "nb_variantes": len(layouts),
        "capacite_max": max(len(l.spaces) for l in layouts),
        "meilleure_variante": best.profile,
        "capacite_meilleur_score": len(best.spaces),
        "score_sur_100": round(best.score, 2),
    }


def predictions_opencv(plan) -> list[ObjetAnnote]:
    return [
        ObjetAnnote(
            id=f"PRED_{i + 1:02d}",
            classe=feat.kind,
            geometry=feat.geometry,
            calque=feat.layer,
        )
        for i, feat in enumerate(plan.features)
        if getattr(feat, "inferred", False)
    ]


def _executer_mode(
    plan_name: str,
    raw: bytes,
    vision: bool,
    verite_terrain: list[ObjetAnnote],
    seuil_iou: float = SEUIL_IOU,
    variants: int = 4,
    min_pmr: int = 2,
) -> dict:
    t0 = time.perf_counter()
    settings = Settings(vision=vision, variants=variants, min_pmr=min_pmr)
    plan = load_plan(plan_name, raw, settings)
    res = analyse(plan, settings)
    temps_calcul_s = round(time.perf_counter() - t0, 6)

    predictions = predictions_opencv(plan)
    evaluation = evaluer_detections(predictions, verite_terrain, seuil_iou=seuil_iou)
    resume = _resume_layouts(res)

    return {
        "vision": vision,
        "calques_non_classes": sorted(plan.unclassified_layers.keys()),
        "objets_inferes": len(predictions),
        "surface_obstacles_m2": round(physical_obstacles(plan).area, 2),
        "temps_calcul_s": temps_calcul_s,
        **resume,
        "metriques": evaluation["par_classe"],
        "total": evaluation["total"],
        "appariements": evaluation["appariements"],
        "evaluation": evaluation,
    }


def comparer_avec_et_sans_detection(
    plan_path: Path = PLAN_PATH,
    gt_path: Path = GT_PATH,
    seuil_iou: float = SEUIL_IOU,
) -> dict:
    raw = plan_path.read_bytes()
    plan_sha256 = hashlib.sha256(raw).hexdigest()
    verite_terrain = charger_verite_terrain(gt_path)

    sans = _executer_mode(
        plan_path.name,
        raw,
        vision=False,
        verite_terrain=verite_terrain,
        seuil_iou=seuil_iou,
    )
    avec = _executer_mode(
        plan_path.name,
        raw,
        vision=True,
        verite_terrain=verite_terrain,
        seuil_iou=seuil_iou,
    )

    return {
        "plan": plan_path.name,
        "plan_sha256": plan_sha256,
        "seuil_iou": seuil_iou,
        "comparaison_modes": {
            "sans_detection": {
                k: v
                for k, v in sans.items()
                if k not in {"metriques", "total", "appariements", "evaluation"}
            },
            "avec_detection": {
                k: v
                for k, v in avec.items()
                if k not in {"metriques", "total", "appariements", "evaluation"}
            },
        },
        "modes": {
            "sans_detection": sans,
            "avec_detection": avec,
        },
        "evaluation": avec["evaluation"],
    }


def _cellule_csv(val) -> str | int | float:
    return "" if val is None else val


def exporter_resultats(
    rapport: dict,
    out_dir: Path = RESULTATS_DIR,
) -> tuple[Path, Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "evaluation_vision.json"
    csv_path = out_dir / "evaluation_vision.csv"
    modes_csv_path = out_dir / "evaluation_vision_modes.csv"

    json_path.write_text(
        json.dumps(rapport, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CHAMPS_CSV)
        writer.writeheader()
        for classe, stats in rapport["evaluation"]["par_classe"].items():
            row = {
                "plan": rapport["plan"],
                "plan_sha256": rapport["plan_sha256"],
                "seuil_iou": rapport["seuil_iou"],
                "classe": classe,
            }
            for k, v in stats.items():
                row[k] = _cellule_csv(v)
            writer.writerow(row)
        tot_row = {
            "plan": rapport["plan"],
            "plan_sha256": rapport["plan_sha256"],
            "seuil_iou": rapport["seuil_iou"],
            "classe": "TOTAL",
        }
        for k, v in rapport["evaluation"]["total"].items():
            tot_row[k] = _cellule_csv(v)
        writer.writerow(tot_row)

    with modes_csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CHAMPS_MODES_CSV)
        writer.writeheader()
        for mode in ("sans_detection", "avec_detection"):
            mode_data = rapport["modes"][mode]
            temps_mode = mode_data["temps_calcul_s"]
            for classe, stats in mode_data["metriques"].items():
                row = {
                    "plan": rapport["plan"],
                    "plan_sha256": rapport["plan_sha256"],
                    "mode": mode,
                    "classe": classe,
                    "seuil_iou": rapport["seuil_iou"],
                    "temps_calcul_s": temps_mode,
                }
                for k, v in stats.items():
                    row[k] = _cellule_csv(v)
                writer.writerow(row)
            tot_row = {
                "plan": rapport["plan"],
                "plan_sha256": rapport["plan_sha256"],
                "mode": mode,
                "classe": "TOTAL",
                "seuil_iou": rapport["seuil_iou"],
                "temps_calcul_s": temps_mode,
            }
            for k, v in mode_data["total"].items():
                tot_row[k] = _cellule_csv(v)
            writer.writerow(tot_row)

    return json_path, csv_path, modes_csv_path


if __name__ == "__main__":
    rapport = comparer_avec_et_sans_detection()
    json_file, csv_file, modes_file = exporter_resultats(rapport)
    print(f"Export JSON       : {json_file}")
    print(f"Export CSV        : {csv_file}")
    print(f"Export CSV modes  : {modes_file}")
    print(json.dumps(rapport["evaluation"]["par_classe"], indent=2, ensure_ascii=False))