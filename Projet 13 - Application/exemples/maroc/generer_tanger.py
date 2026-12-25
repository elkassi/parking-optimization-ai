import math, json, hashlib
from pathlib import Path
import ezdxf
from shapely.geometry import Polygon
from shapely.affinity import rotate, translate
from parking.cad import load_plan
from parking.models import Settings

root = Path(__file__).resolve().parent
# Source © les contributeurs d’OpenStreetMap, ODbL 1.0.
# https://www.openstreetmap.org/copyright — https://opendatacommons.org/licenses/odbl/1-0/
source = root / "contours_osm.geojson"
records = []
for feat in json.loads(source.read_text("utf8"))["features"]:
    coords = feat["geometry"]["coordinates"][0][:-1]
    lon, lat = Polygon(coords).centroid.coords[0]
    rad = math.radians(lat)
    a = 6378137.0
    e2 = 0.00669437999014132
    w = math.sqrt(1 - e2 * math.sin(rad) ** 2)
    xScale = a * math.cos(rad) / w * math.pi / 180
    yScale = a * (1 - e2) / w**3 * math.pi / 180
    p = Polygon([((x - lon) * xScale, (y - lat) * yScale) for x, y in coords])
    pts = list(p.minimum_rotated_rectangle.exterior.coords)
    (x1, y1), (x2, y2) = max(zip(pts, pts[1:]), key=lambda pair: math.dist(*pair))
    angle = (math.degrees(math.atan2(y2 - y1, x2 - x1)) + 90) % 180 - 90
    q = rotate(p, -angle, origin=(0, 0))
    q = translate(q, xoff=-q.bounds[0], yoff=-q.bounds[1])
    pts = [(round(x, 3), round(y, 3)) for x, y in list(q.exterior.coords)[:-1]]
    assert Polygon(pts).is_valid
    prop = feat["properties"]
    f = root / (prop["code"] + ".dxf")
    doc = ezdxf.new("R2010")
    doc.units = 6
    doc.layers.add("EMPRISE")
    doc.modelspace().add_lwpolyline(pts, close=True, dxfattribs={"layer": "EMPRISE"})
    doc.saveas(f)
    data = f.read_bytes()
    pl = load_plan(f.name, data, Settings())
    assert (
        not doc.audit().errors
        and not pl.warnings
        and abs(p.area - pl.boundary.area) < 0.3
    )
    rec = dict(
        fichier=f.name,
        secteur=prop["secteur"],
        url=prop["url"],
        version_osm=prop["version"],
        date_osm=prop["timestamp"],
        longitude=round(lon, 7),
        latitude=round(lat, 7),
        rotation_antihoraire_deg=round(-angle, 7),
        largeur_m=round(q.bounds[2], 2),
        hauteur_m=round(q.bounds[3], 2),
        surface_m2=round(pl.boundary.area, 2),
        sommets=len(pts),
        acces_confirmes=False,
        obstacles_confirmes=False,
        capacite_de_reference=None,
        sha256=hashlib.sha256(data).hexdigest(),
    )
    print(rec)
    records.append(rec)
(root / "inventaire.json").write_text(
    json.dumps(records, ensure_ascii=False, indent=2), encoding="utf8"
)
