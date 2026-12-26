"""Six dessins de test originaux. Toutes les cotes ci-dessous sont en mètres."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sys

import ezdxf
from shapely.geometry import Polygon, Point, LineString

ROOT = Path(__file__).resolve().parent
UNITS = {"m": (6, 1), "cm": (5, 100), "mm": (4, 1000)}
COLORS = {"emprise": 7, "poteau": 1, "mur": 8, "escalier": 2, "ascenseur": 6,
          "porte": 4, "exclusion": 9, "rampe": 30, "acces_vehicule": 3, "acces_pieton": 5}


def rect(k, x1, y1, x2, y2):
    return k, "polygone", [(x1,y1), (x2,y1), (x2,y2), (x1,y2)]


def line(k, x1, y1, x2, y2):
    return k, "segment", [(x1,y1), (x2,y2)]


def column(x, y, r):
    return "poteau", "cercle", [x, y, r]


# Chaque cas a un contour et des géométries explicitement définis, jamais dérivés
# d'une solution calculée. Les deux extrémités de chaque accès sont sur l'emprise.
CASES = [
    ("S01_traversee", "R2000", "m",
     "Traversée horizontale, deux poteaux ronds, cage d’escalier et porte.",
     [(0,0), (26,0), (26,20), (0,20)],
     [line("acces_vehicule",0,7,0,13), line("acces_vehicule",26,7,26,13),
      line("acces_pieton",12,20,14,20), column(7,4,0.30), column(19,4,0.30),
      rect("escalier",0.5,15,4,19.5), line("porte",4,16.5,4,18)]),

    ("S02_aile_L", "R2004", "cm",
     "Aile en L, traversée verticale, gaine d’ascenseur et poteaux carrés.",
     [(0,0), (25,0), (25,15), (17,15), (17,27), (0,27)],
     [line("acces_vehicule",7.5,0,13.5,0), line("acces_vehicule",7.5,27,13.5,27),
      line("acces_pieton",0,16,0,18), rect("ascenseur",20,9,22.5,12),
      rect("poteau",15,6,15.6,6.6), rect("poteau",5,8,5.6,8.6),
      rect("mur",0.5,24,4,24.25)]),

    ("S03_trapeze", "R2007", "mm",
     "Trapèze, accès véhicule unique à l’ouest et réserve oblique à l’est.",
     [(0,0), (27,0), (21,22), (0,22)],
     [line("acces_vehicule",0,8,0,14), line("acces_pieton",8,0,10,0),
      ("exclusion","polygone",[(18,1), (25,1), (23,6), (19,6)]),
      rect("mur",5,16,5.25,21), column(14,17,0.40)]),

    ("S04_cour_U", "R2010", "m",
     "Cour en U, deux accès piétons, rampe réservée au sud et locaux en fond d’aile.",
     [(0,0), (30,0), (30,24), (20,24), (20,16), (11,16), (11,24), (0,24)],
     [line("acces_vehicule",0,7,0,13), line("acces_vehicule",30,7,30,13),
      line("acces_pieton",5,24,7,24), line("acces_pieton",23,24,25,24),
      rect("rampe",9,0,20,4), rect("escalier",0.5,19,3,23.5),
      rect("ascenseur",27,20,29.5,23), column(15,5.5,0.35)]),

    ("S05_portails_decales", "R2013", "cm",
     "Deux angles coupés et portails décalés, pour tester une voie avec changements de direction.",
     [(0,0), (24,0), (29,5), (29,23), (4,23), (0,19)],
     [line("acces_vehicule",0,6.5,0,12.5), line("acces_vehicule",29,10.5,29,16.5),
      line("acces_pieton",9,23,11,23), line("acces_pieton",17,0,19,0),
      rect("exclusion",0.5,0.5,4,4.5), rect("mur",24,19,24.25,22.5),
      rect("poteau",13.5,4,14.1,4.6)]),

    ("S06_t_decentre", "R2018", "mm",
     "Emprise en T à coordonnées négatives, accès unique au sud et cheminement piéton latéral.",
     [(-21,-11), (-4,-11), (-4,4), (2,4), (2,16), (-27,16), (-27,4), (-21,4)],
     [line("acces_vehicule",-15.5,-11,-9.5,-11), line("acces_pieton",-27,8,-27,10),
      rect("escalier",-26.5,12,-23,15.5), line("porte",-25,12,-23.8,12),
      rect("exclusion",-3,6,1,12), column(-17,-5,0.35), rect("mur",-8,0,-4.5,0.25)]),
]


def create(case):
    stem, release, unit, note, outline, objects = case
    code, scale = UNITS[unit]
    doc = ezdxf.new(release, units=code)
    model = doc.modelspace()
    boundary = Polygon(outline)
    assert boundary.is_valid
    features = []
    for ix, (kind, shape, data) in enumerate([("emprise", "polygone", outline), *objects]):
        name = kind.upper()
        if name not in doc.layers:
            doc.layers.add(name, color=COLORS[kind])
        attribs = {"layer": name}
        if shape == "cercle":
            x, y, r = data
            assert boundary.covers(Point(x,y).buffer(r))
            ent = model.add_circle((x*scale, y*scale), r*scale, dxfattribs=attribs)
            info = {"centre_m": [x,y], "rayon_m": r}
        else:
            points = [(x*scale, y*scale) for x,y in data]
            if shape == "segment":
                edge = LineString(data)
                assert (boundary.boundary if kind.startswith("acces_") else boundary).covers(edge)
                ent = model.add_line(*points, dxfattribs=attribs)
            else:
                assert Polygon(data).is_valid and boundary.covers(Polygon(data))
                ent = model.add_lwpolyline(points, close=True, dxfattribs=attribs)
            info = {"points_m": data}
        features.append({"id": f"{stem[:3]}-{ix:02d}", "handle": ent.dxf.handle,
                         "classe": kind, "calque": name, "forme": shape, **info})
    doc.set_modelspace_vport(height=1.15*max(boundary.bounds[2]-boundary.bounds[0],
                                           boundary.bounds[3]-boundary.bounds[1])*scale,
                            center=(boundary.centroid.x*scale, boundary.centroid.y*scale))
    file = ROOT / (stem + ".dxf")
    doc.saveas(file)
    return {"fichier": file.name, "sha256": sha256(file.read_bytes()).hexdigest(),
            "scenario": note, "origine": "synthétique", "version_dxf": release,
            "version_acad": doc.dxfversion, "unite_source": unit, "emprise_m": boundary.bounds,
            "aire_m2": boundary.area, "capacite_manuelle": None, "objets": features}


def verify(record):
    from parking.cad import load_plan
    from parking.models import Settings
    file = ROOT / record["fichier"]
    raw = file.read_bytes()
    assert sha256(raw).hexdigest() == record["sha256"]
    doc = ezdxf.readfile(file)
    assert doc.dxfversion == record["version_acad"] and not doc.audit().has_errors
    plan = load_plan(file.name, raw, Settings())
    assert not plan.warnings and not plan.unclassified_layers
    assert plan.source_units == record["unite_source"]
    assert abs(plan.boundary.area - record["aire_m2"]) < 1e-6
    assert max(abs(a-b) for a,b in zip(plan.boundary.bounds,record["emprise_m"])) < 1e-6
    assert Counter(item.kind for item in plan.features) == Counter(item["classe"] for item in record["objets"])
    by_id = {item.id:item for item in plan.features}
    for obj in record["objets"]:
        item = by_id[obj["handle"]]
        assert item.kind == obj["classe"] and item.layer == obj["calque"]
        if obj["forme"] == "cercle":
            assert item.geometry.centroid.distance(Point(obj["centre_m"])) < 1e-6
            assert abs(item.geometry.bounds[2] - item.geometry.bounds[0] - 2*obj["rayon_m"]) < 1e-5
        else:
            shape = (LineString if obj["forme"] == "segment" else Polygon)(obj["points_m"])
            assert item.geometry.hausdorff_distance(shape) < 1e-6
    return f'{file.name} | {doc.dxfversion} | {plan.source_units} | {plan.boundary.area:.2f} m² | {len(plan.features)} objets | OK'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path, help="Dossier de Projet 13 - Application pour vérifier les fichiers")
    parser.add_argument("--verifier-seulement", action="store_true", help="Relire sans régénérer les dessins")
    args = parser.parse_args()
    annotations = ROOT / "annotations.json"
    if args.verifier_seulement:
        if not args.app:
            parser.error("--verifier-seulement requiert --app")
        cases = json.loads(annotations.read_text("utf-8"))["plans"]
    else:
        ezdxf.options.write_fixed_meta_data_for_testing = True
        cases = [create(case) for case in CASES]
        annotations.write_text(json.dumps({
            "usage": "Tests de géométrie V3. Ces dessins synthétiques ne représentent aucun bâtiment réel.",
            "version_ezdxf": ezdxf.__version__,
            "coordonnees": "en mètres, après conversion des unités du DXF",
            "plans": cases,
        }, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    if args.app:
        sys.path.insert(0, str(args.app.resolve()))
        print("\n".join(verify(case) for case in cases))


if __name__ == "__main__":
    main()
