"""Études locales précalculées, limitées aux exemples distribués avec le projet.

Pour actualiser une étude après une évolution du moteur, exécuter
`python studio_snapshot.py t01`. Aucune sauvegarde SQLite ou MLflow ici.
"""

import gzip
from hashlib import sha256
import json
from pathlib import Path
import zlib

from shapely.errors import ShapelyError
from shapely.geometry import LineString, mapping, shape

from parking.cad import converter_path, load_plan, physical_obstacles
from parking.exports import result_data
from parking.models import AccessPath, Analysis, Layout, Road, Settings, Space
from parking.optimize import TITLES
from parking.samples import MOROCCO

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "studio_samples"
FILES = {
    "garage": "01_plan_test_m.dxf",
    "vision": "plan_vision.dxf",
    "contour": "terrain-exemple.dxf",
    "terrain": "terrain-01.dwg",
    **{key: f"maroc/{name}" for key, (_, name, _, _) in
       zip(("t01", "t02", "t03", "agadir"), MOROCCO, strict=True)},
}


def _settings(plan_id):
    return Settings(vision=plan_id == "vision", units="m" if plan_id == "terrain" else "auto")


def _space(item, metrics):
    polygon = shape(item["geometrie"])
    pmr = item["transfert"] is not None
    return Space(
        shape=polygon,
        aisle_contact=LineString(polygon.exterior.coords[:2]),
        angle=item["angle"],
        width=item["largeur_m"],
        depth=item["profondeur_m"],
        obstacle_distance=metrics["obstacle_distance"],
        setback=metrics["setback"],
        strip=shape(item["transfert"]) if pmr else None,
        walkway=shape(metrics["walkway"]) if pmr else None,
        walking_distance=metrics["walking_distance"] if pmr else 0,
    )


def _access(item):
    return AccessPath(
        portal_id=item["seuil_id"],
        threshold=shape(item["seuil"]),
        path=shape(item["axe_raccordement"]),
        connector_area=shape(item["chemin_raccordement"]),
        manoeuvre_area=shape(item["zone_manoeuvre"]),
        portal_width=item["largeur_seuil_m"],
        connector_width=item["largeur_raccordement_m"],
        aisle_width=item["largeur_allee_m"],
        mode=item["mode"],
        turn_radius=item.get("rayon_braquage_m"),
    )


def _layout(item, metrics):
    scores = item["indicateurs"]
    links = tuple(map(shape, item["axes_liaison"]))
    accesses = tuple(_access(acc) for acc in item.get("acces_adaptatifs", ()))
    road = Road(
        axis=shape(item["axe_voie"]),
        area=shape(item["voie"]),
        inferred=item["voie_proposee"],
        margin=scores["marge_voie_m"],
        bends=scores["virages"],
        aisles=tuple(map(shape, item["axes_allees"])) if links else (),
        connectors=links,
        accesses=accesses,
    )
    return Layout(
        id=item["id"],
        title=item["titre"],
        spaces=tuple(_space(s, m) for s, m in zip(item["places"], metrics, strict=True)),
        road=road,
        walkway=shape(item["cheminement_pieton"]),
        score_status=item["statut_solveur"],
        profile=item["profil"],
        residual=shape(item["surface_libre"]),
        circulation=scores["circulation_sur_100"],
        score=scores["score_sur_100"],
    )


def _exportable(data):
    # L'export sélectionne les profils par code, nomme les DXF par identifiant
    # et affiche les essais dans le PDF. result_data recopie ces champs tels quels.
    variants = data["variantes"]
    if not variants or len({v["profil"] for v in variants}) != len(variants):
        return False
    for variant in variants:
        profile = variant["profil"]
        if profile not in TITLES or variant["titre"] != TITLES[profile]:
            return False
        if variant["id"] != f"variante-{list(TITLES).index(profile) + 1:02d}":
            return False
    return all(
        isinstance(trial["angle_deg"], int)
        and isinstance(trial["meilleure_capacite"], int)
        and isinstance(trial["statut"], str)
        for trial in data["essais_angles"]
    )


def load_snapshot(plan_id: str) -> tuple[Analysis, bytes] | None:
    """Relire le dessin d'origine. Toute incohérence impose un nouveau calcul."""
    if plan_id not in FILES or (plan_id == "terrain" and not converter_path()):
        return None
    try:
        source = ROOT / "exemples" / FILES[plan_id]
        raw = source.read_bytes()
        settings = _settings(plan_id)
        with gzip.open(SAMPLES / f"{plan_id}.json.gz", "rt", encoding="utf-8") as stream:
            archive = json.load(stream)
        data = archive["result"]
        if (archive["sha256"] != sha256(raw).hexdigest()
                or {**settings.model_dump(), **data["parametres"]} != settings.model_dump() or not _exportable(data)):
            return None
        plan = load_plan(source.name, raw, settings)
        usable = plan.boundary.buffer(-settings.clearance).difference(
            physical_obstacles(plan).buffer(settings.clearance)
        )
        layouts = tuple(
            _layout(item, metrics) for item, metrics in
            zip(data["variantes"], archive["space_metrics"], strict=True)
        )
        analysis = Analysis(plan, settings, usable, layouts, data["temps_secondes"],
                            tuple(data["observations"]), tuple(data["essais_angles"]),
                            tuple(data.get("diagnostics_acces", ())))
        # Comparer aussi la géométrie réexportée, l'attribution et tous les indicateurs.
        if json.loads(json.dumps(result_data(analysis), allow_nan=False)) != data:
            return None
        return analysis, raw
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, IndexError,
            AttributeError, ZeroDivisionError, ShapelyError):
        return None


def _refresh(plan_id):
    from parking.optimize import analyse

    source = ROOT / "exemples" / FILES[plan_id]
    raw = source.read_bytes()
    settings = _settings(plan_id)
    analysis = analyse(load_plan(source.name, raw, settings), settings)
    # L'export public contient les cheminements réunis et les distances agrégées.
    # Garder les valeurs individuelles pour reconstruire chaque place.
    metrics = [
        [dict(obstacle_distance=s.obstacle_distance, setback=s.setback,
              **(dict(walkway=mapping(s.walkway), walking_distance=s.walking_distance)
                 if s.accessible else {})) for s in layout.spaces]
        for layout in analysis.layouts
    ]
    data = dict(sha256=sha256(raw).hexdigest(), result=result_data(analysis), space_metrics=metrics)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    SAMPLES.mkdir(exist_ok=True)
    (SAMPLES / f"{plan_id}.json.gz").write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan_id", choices=FILES)
    _refresh(parser.parse_args().plan_id)
