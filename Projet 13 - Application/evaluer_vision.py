"""Ã‰valuation de la dÃ©tection OpenCV sur plan_vision.dxf (Issue #3).

Compare l'analyse avec et sans dÃ©tection OpenCV, associe chaque prÃ©diction Ã 
au plus un objet terrain de mÃªme classe selon un seuil IoU documentÃ© (0.50),
et exporte les mÃ©triques par classe (correctes, erronÃ©es, manquÃ©es) vers
resultats/evaluation_vision.json et resultats/evaluation_vision.csv pour MLflow (#6).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path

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


@dataclass(frozen=True)
class ObjetAnnote:
    id: str
    classe: str
    geometry: Polygon
    calque: str = ""


def _secteur(charniere: list[float], rayon: float, debut_deg: float, fin_deg: float, steps: int = 32) -> Polygon:
    cx, cy = charniere
    angles = [math.radians(debut_deg + (fin_deg - debut_deg) * i / steps) for i in range(steps + 1)]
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
            raise ValueError(f"Forme non supportÃ©e : {forme}")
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


def evaluer_detections(
    predictions: list[ObjetAnnote],
    verite_terrain: list[ObjetAnnote],
    seuil_iou: float = SEUIL_IOU,
    classes: tuple[str, ...] = CLASSES_CIBLES,
) -> dict:
    """Associe chaque prÃ©diction Ã  au plus un objet VT de mÃªme classe (IoU >= seuil)."""
    par_classe: dict[str, dict] = {}
    appariements: list[dict] = []

    for classe in classes:
        preds_c = [p for p in predictions if p.classe == classe]
        gts_c = [g for g in verite_terrain if g.classe == classe]

        # Toutes les paires valides triÃ©es par IoU dÃ©croissant (appariement glouton 1-Ã -1)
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
        precision = correctes / (correctes + erronees) if (correctes + erronees) > 0 else 1.0
        rappel = correctes / (correctes + manquees) if (correctes + manquees) > 0 else 1.0
        f1 = (2 * precision * rappel / (precision + rappel)) if (precision + rappel) > 0 else 0.0

        par_classe[classe] = {
            "attendus": len(gts_c),
            "detectes": len(preds_c),
            "correctes": correctes,
            "erronees": erronees,
            "manquees": manquees,
            "precision": round(precision, 4),
            "rappel": round(rappel, 4),
            "f1": round(f1, 4),
        }

    tot_correctes = sum(m["correctes"] for m in par_classe.values())
    tot_erronees = sum(m["erronees"] for m in par_classe.values())
    tot_manquees = sum(m["manquees"] for m in par_classe.values())
    tot_precision = tot_correctes / (tot_correctes + tot_erronees) if (tot_correctes + tot_erronees) > 0 else 1.0
    tot_rappel = tot_correctes / (tot_correctes + tot_manquees) if (tot_correctes + tot_manquees) > 0 else 1.0
    tot_f1 = (2 * tot_precision * tot_rappel / (tot_precision + tot_rappel)) if (tot_precision + tot_rappel) > 0 else 0.0

    return {
        "seuil_iou": seuil_iou,
        "par_classe": par_classe,
        "total": {
            "attendus": sum(m["attendus"] for m in par_classe.values()),
            "detectes": sum(m["detectes"] for m in par_classe.values()),
            "correctes": tot_correctes,
            "erronees": tot_erronees,
            "manquees": tot_manquees,
            "precision": round(tot_precision, 4),
            "rappel": round(tot_rappel, 4),
            "f1": round(tot_f1, 4),
        },
        "appariements": appariements,
    }


def comparer_avec_et_sans_detection(plan_path: Path = PLAN_PATH, gt_path: Path = GT_PATH) -> dict:
    raw = plan_path.read_bytes()
    plan_sha256 = hashlib.sha256(raw).hexdigest()

    # 1. Sans dÃ©tection OpenCV
    settings_sans = Settings(vision=False, variants=4, min_pmr=2)
    plan_sans = load_plan(plan_path.name, raw, settings_sans)
    res_sans = analyse(plan_sans, settings_sans)
    best_sans = max(res_sans.layouts, key=lambda l: l.score)

    # 2. Avec dÃ©tection OpenCV
    settings_avec = Settings(vision=True, variants=4, min_pmr=2)
    plan_avec = load_plan(plan_path.name, raw, settings_avec)
    res_avec = analyse(plan_avec, settings_avec)
    best_avec = max(res_avec.layouts, key=lambda l: l.score)

    predictions = [
        ObjetAnnote(id=f"PRED_{i+1:02d}", classe=feat.kind, geometry=feat.geometry, calque=feat.layer)
        for i, feat in enumerate(plan_avec.features)
        if feat.inferred
    ]
    verite_terrain = charger_verite_terrain(gt_path)
    evaluation = evaluer_detections(predictions, verite_terrain, seuil_iou=SEUIL_IOU)

    return {
        "plan": plan_path.name,
        "plan_sha256": plan_sha256,
        "seuil_iou": SEUIL_IOU,
        "comparaison_modes": {
            "sans_detection": {
                "vision": False,
                "calques_non_classes": sorted(plan_sans.unclassified_layers.keys()),
                "objets_inferes": 0,
                "surface_obstacles_m2": round(physical_obstacles(plan_sans).area, 2),
                "meilleure_variante": best_sans.profile,
                "capacite_max": len(best_sans.spaces),
                "score_sur_100": round(best_sans.score, 2),
            },
            "avec_detection": {
                "vision": True,
                "calques_non_classes": sorted(plan_avec.unclassified_layers.keys()),
                "objets_inferes": len(predictions),
                "surface_obstacles_m2": round(physical_obstacles(plan_avec).area, 2),
                "meilleure_variante": best_avec.profile,
                "capacite_max": len(best_avec.spaces),
                "score_sur_100": round(best_avec.score, 2),
            },
        },
        "evaluation": evaluation,
    }


def exporter_resultats(rapport: dict, out_dir: Path = RESULTATS_DIR) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "evaluation_vision.json"
    csv_path = out_dir / "evaluation_vision.csv"

    json_path.write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")

    fieldnames = [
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
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for classe, stats in rapport["evaluation"]["par_classe"].items():
            writer.writerow(
                {
                    "plan": rapport["plan"],
                    "plan_sha256": rapport["plan_sha256"],
                    "seuil_iou": rapport["seuil_iou"],
                    "classe": classe,
                    **stats,
                }
            )
        writer.writerow(
            {
                "plan": rapport["plan"],
                "plan_sha256": rapport["plan_sha256"],
                "seuil_iou": rapport["seuil_iou"],
                "classe": "TOTAL",
                **rapport["evaluation"]["total"],
            }
        )
    return json_path, csv_path


if __name__ == "__main__":
    rapport = comparer_avec_et_sans_detection()
    json_file, csv_file = exporter_resultats(rapport)
    print(f"Export JSON : {json_file}")
    print(f"Export CSV  : {csv_file}")
    print(json.dumps(rapport["evaluation"]["par_classe"], indent=2, ensure_ascii=False))
