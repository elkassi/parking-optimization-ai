"""Reconstruction du contour, en mètres. © les contributeurs d’OpenStreetMap, ODbL 1.0."""

import json, math, hashlib
from pathlib import Path
import ezdxf
from shapely.geometry import Polygon
from parking.cad import load_plan
from parking.models import Settings

D = Path(__file__).resolve().parent
data = json.loads((D / "Agadir_OSM_385412451.json").read_text("utf8"))
way = next(e for e in data["elements"] if e["type"] == "way")
assert (
    way["nodes"][0] == way["nodes"][-1]
    and way["id"] == 385412451
    and way["tags"]["amenity"] == "parking"
)
nodes = {e["id"]: e for e in data["elements"] if e["type"] == "node"}
# Plan tangent local est / nord, ellipsoïde WGS 84. Hauteur ellipsoïdale fixée à zéro.
phi0 = math.radians(sum(n["lat"] for n in nodes.values()) / len(nodes))
lam0 = math.radians(sum(n["lon"] for n in nodes.values()) / len(nodes))
f = 1 / 298.257223563
e2 = f * (2 - f)


def xyz(phi, lam):
    N = 6378137 / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    return (
        N * math.cos(phi) * math.cos(lam),
        N * math.cos(phi) * math.sin(lam),
        N * (1 - e2) * math.sin(phi),
    )


O = xyz(phi0, lam0)


def en(n):
    pt = xyz(math.radians(n["lat"]), math.radians(n["lon"]))
    x, y, z = [b - a for a, b in zip(O, pt)]
    return (
        -math.sin(lam0) * x + math.cos(lam0) * y,
        -math.sin(phi0) * (math.cos(lam0) * x + math.sin(lam0) * y)
        + math.cos(phi0) * z,
    )


pts = [en(nodes[i]) for i in way["nodes"][:-1]]
poly = Polygon(pts)
assert poly.is_valid and poly.area > 0
# Le grand côté du rectangle d'aire minimale fournit un axe local. Rotation rigide uniquement.
corners = list(poly.minimum_rotated_rectangle.exterior.coords)
a, b = max(zip(corners, corners[1:]), key=lambda pair: math.dist(*pair))
angle = (math.atan2(b[1] - a[1], b[0] - a[0]) + math.pi / 2) % math.pi - math.pi / 2
co, si = math.cos(angle), math.sin(angle)
rot = [(co * x + si * y, -si * x + co * y) for x, y in pts]
x0, y0 = map(min, zip(*rot))
loc = [(round(x - x0, 5), round(y - y0, 5)) for x, y in rot]
assert Polygon(loc).is_valid and abs(Polygon(loc).area - poly.area) < 0.01
doc = ezdxf.new("R2013")
doc.units = 6
doc.layers.add("EMPRISE")
doc.modelspace().add_lwpolyline(loc, close=True, dxfattribs={"layer": "EMPRISE"})
src = D / "Agadir_parking_2_OSM.dxf"
doc.saveas(src)
read = ezdxf.readfile(src)
assert not read.audit().errors and read.units == 6
payload = src.read_bytes()
plan = load_plan(src.name, payload, Settings())
assert (
    len(plan.features) == 1 and plan.features[0].kind == "emprise" and not plan.warnings
)
assert plan.boundary.hausdorff_distance(Polygon(loc)) < 0.001
report = {
    "fichier": src.name,
    "sha256": hashlib.sha256(payload).hexdigest(),
    "origine": data["objet"],
    "version_OSM": way["version"],
    "attribution": data["attribution"],
    "licence": data["licence"],
    "date_version": way["timestamp"],
    "origine_WGS84_lat_lon_deg": [math.degrees(phi0), math.degrees(lam0)],
    "rotation_depuis_est_nord_deg": -math.degrees(angle),
    "translation_xy_m": [-x0, -y0],
    "sommets_locaux_m": loc,
    "surface_m2": round(plan.boundary.area, 3),
    "largeur_hauteur_m": plan.boundary.bounds[2:],
    "entites": dict(emprise=1),
    "acces_confirmes": None,
    "obstacles_confirmes": None,
    "capacite_manuelle": None,
    "reserve": "Contour cartographique uniquement. Toute voie ou entrée calculée reste hypothétique.",
}
(D / "Agadir_annotations.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
)
print(json.dumps(report, ensure_ascii=False))
