"""Évaluation d'un aperçu Parkform sur le seul couple dessin/annotations vérifié."""
from hashlib import sha256

from evaluer_vision import (
    GT_PATH, PLAN_PATH, charger_verite_terrain, evaluer_detections, predictions_opencv,
)

# Empreintes des deux références relues ensemble. Git peut convertir LF en CRLF.
_DESSIN = "0ebecf4a24d19fce27187fb7005bd129ba255a5d88198e4c30e23cfbc38e9518"
_ANNOTATIONS = "a9d43b4f80aa87dbf9be9b17d803ff4c1352c7ad7125f0356cb2dc483c4838d2"


def _digest(raw):
    return sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def _rapport(plan, annotations):
    predictions = predictions_opencv(plan)
    mesures = evaluer_detections(predictions, annotations)
    paires = {p["prediction_id"]: p for p in mesures["appariements"]}
    trouves = {p["verite_terrain_id"] for p in paires.values()}
    reperes = []
    par_calque = {}

    def ajouter(objet, statut, identifiant, reference, iou=None):
        point = objet.geometry.representative_point()
        reperes.append(dict(id=identifiant, classe=objet.classe, calque=objet.calque,
                            statut=statut, reference=reference, iou=iou, x=point.x, y=point.y))
        compte = par_calque.setdefault(objet.calque, dict(correctes=0, erronees=0, manquees=0))
        compte[statut] += 1

    formes = (f for f in plan.features if f.inferred)
    for prediction, forme in zip(predictions, formes, strict=True):
        if prediction.classe not in mesures["par_classe"]:
            continue
        paire = paires.get(prediction.id)
        if paire:
            ajouter(prediction, "correctes", forme.id, paire["verite_terrain_id"], paire["iou"])
        else:
            ajouter(prediction, "erronees", forme.id, None)
    for objet in annotations:
        if objet.id not in trouves and objet.classe in mesures["par_classe"]:
            ajouter(objet, "manquees", None, objet.id)
    return dict(mesures, reperes=reperes, par_calque=par_calque, annotations=GT_PATH.name)


def evaluer_apercu(plan, raw):
    if plan.source_units != "m":
        return None
    try:
        if raw != PLAN_PATH.read_bytes() or _digest(raw) != _DESSIN or _digest(GT_PATH.read_bytes()) != _ANNOTATIONS:
            return None
        return _rapport(plan, charger_verite_terrain(GT_PATH))
    except (OSError, ValueError, TypeError, KeyError):
        return None
