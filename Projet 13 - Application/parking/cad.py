from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import shutil
import subprocess
import unicodedata

import ezdxf
from ezdxf import path as dxf_path
from shapely import make_valid
from shapely.errors import GEOSException
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import polygonize, unary_union

from .models import Feature, Plan, PlanError, Settings
from .samples import attribution


CLASSES = {
    "emprise": "Emprise",
    "mur": "Mur",
    "poteau": "Poteau",
    "porte": "Porte",
    "escalier": "Escalier",
    "ascenseur": "Ascenseur",
    "rampe": "Rampe",
    "acces_vehicule": "Accès véhicules",
    "acces_pieton": "Accès piéton",
    "exclusion": "Zone exclue",
    "ignore": "Ignorer",
}
LAYER_RULES = {
    "ignore": ("texte", "text", "detail", "cote", "cotes", "annotation", "dimensions", "defpoints"),
    "acces_pieton": ("acces_pieton", "acces_pietons", "acces_pmr", "pedestrian", "sortie_pieton",
                     "sortie_pietons", "entree_pieton", "entree_pietons"),
    "acces_vehicule": ("acces_vehicule", "acces_auto", "vehicular", "entree", "sortie", "acces", "garage_entry"),
    "emprise": ("emprise", "limite", "limites", "parcelle", "perimetre", "contour", "boundary", "terrain", "outline"),
    "mur": ("mur", "murs", "wall", "walls"),
    "poteau": ("poteau", "poteaux", "column", "columns", "cols", "pilier", "pot"),
    "porte": ("porte", "portes", "door", "doors"),
    "escalier": ("escalier", "escaliers", "stairs", "stair"),
    "ascenseur": ("ascenseur", "elev", "elevator", "lift"),
    "rampe": ("rampe", "rampes", "ramp", "ramps"),
    "exclusion": ("exclusion", "interdit", "obstacle", "obstacles", "reserve", "exclue"),
}
DRAWING_UNITS = {1: ("po", 0.0254), 2: ("pi", 0.3048), 4: ("mm", 0.001), 5: ("cm", 0.01), 6: ("m", 1.0)}
MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_ENTITIES = 100_000
APPLICATION = Path(__file__).resolve().parents[1]
OBSTACLES = ("mur", "poteau", "escalier", "ascenseur", "rampe", "exclusion")


def converter_path() -> str | None:
    installed = shutil.which("dwg2dxf")
    if installed:
        return installed
    local_dir = APPLICATION / ".tools" / "libredwg"
    return next((str(path) for path in local_dir.rglob("dwg2dxf.exe")), None)


def _convert_dwg(source: Path) -> Path:
    converter = converter_path()
    if not converter:
        raise PlanError("Le convertisseur DWG local manque. Ouvrez un DXF ou installez LibreDWG avec le script fourni.")
    dxf = source.with_suffix(".dxf")
    try:
        result = subprocess.run(
            [converter, "--as", "r2010", "-o", str(dxf), str(source)],
            cwd=source.parent,
            capture_output=True,
            timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise PlanError("La conversion DWG a échoué ou dépassé le délai.") from error
    if result.returncode or not dxf.is_file() or dxf.stat().st_size == 0:
        raise PlanError("LibreDWG n’a pas pu convertir ce fichier. Vérifiez le fichier ou exportez-le en DXF depuis votre logiciel CAD.")
    return dxf


def _open(name: str, contents: bytes) -> ezdxf.document.Drawing:
    suffix = Path(name).suffix.lower()
    if suffix not in (".dxf", ".dwg"):
        raise PlanError("Choisissez un fichier DXF ou DWG.")
    if not contents or len(contents) > MAX_FILE_BYTES:
        raise PlanError("Le fichier doit être compris entre 1 octet et 100 Mo.")
    try:
        with TemporaryDirectory(prefix="parking13-") as folder:
            source = Path(folder) / f"source{suffix}"
            source.write_bytes(contents)
            if suffix == ".dwg":
                source = _convert_dwg(source)
            return ezdxf.readfile(source)
    except (ezdxf.DXFError, OSError, UnicodeError, ValueError) as error:
        if isinstance(error, PlanError):
            raise
        raise PlanError("Le dessin est vide, endommagé ou dans un format CAD non pris en charge.") from error


def _normalized(value: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_text.lower()).strip("_")


def classify(layer: str, block_name: str = "", overrides: dict | None = None) -> str | None:
    if overrides and layer in overrides:
        return overrides[layer]
    text = f"_{_normalized(layer)}_{_normalized(block_name)}_"
    for kind, words in LAYER_RULES.items():
        if any(f"_{word}_" in text for word in words):
            return kind
    if layer.upper().startswith("R_"):
        return "ignore"
    return None


def _polygon_parts(geometry: BaseGeometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from _polygon_parts(part)


def surface(geometry: BaseGeometry) -> BaseGeometry:
    return unary_union(list(_polygon_parts(make_valid(geometry))))


def _path_geometry(path, scale: float, as_area: bool = True):
    coordinates = [(vertex.x * scale, vertex.y * scale) for vertex in path.flattening(0.01 / scale, segments=12)]
    if len(coordinates) < 2:
        return None
    if as_area and path.is_closed and len(coordinates) >= 4:
        region = surface(Polygon(coordinates))
        if not region.is_empty:
            return region
    line = LineString(coordinates)
    return line if line.length > 1e-6 else None


def _entity_geometry(entity, scale: float, kind: str | None):
    name = entity.dxftype()
    if name == "POINT":
        return Point(entity.dxf.location.x * scale, entity.dxf.location.y * scale)
    if name in ("HATCH", "MPOLYGON"):
        rings = [_path_geometry(path, scale) for path in dxf_path.from_hatch(entity)]
        rings = [ring for ring in rings if ring is not None and ring.area > 0]
        shape = Polygon()
        for ring in rings:
            shape = shape.symmetric_difference(ring)
        return shape if not shape.is_empty else None
    if name not in ("LINE", "LWPOLYLINE", "POLYLINE", "CIRCLE", "ELLIPSE", "ARC", "SPLINE", "SOLID", "TRACE", "3DFACE"):
        return None
    return _path_geometry(dxf_path.make_path(entity), scale, as_area=kind not in ("porte", "acces_vehicule", "acces_pieton"))


def _identity(entity, fallback: str) -> str:
    if entity.has_xdata("PROJET13"):
        for item in entity.get_xdata("PROJET13"):
            if item.code == 1000 and isinstance(item.value, str):
                return item.value
    return entity.dxf.get("handle") or fallback


def _flatten(entity, inherited: str | None = None, depth: int = 0):
    if depth > 10:
        return
    layer = entity.dxf.get("layer", "0")
    if layer == "0" and inherited is not None:
        layer = inherited
    if entity.dxftype() == "INSERT":
        inserts = entity.multi_insert() if entity.mcount > 1 else (entity,)
        for occurrence in inserts:
            for child in occurrence.virtual_entities():
                yield from _flatten(child, layer, depth + 1)
    else:
        yield entity, layer


def load_plan(name: str, contents: bytes, settings: Settings) -> Plan:
    bad_classes = set(settings.layer_overrides.values()) - set(CLASSES)
    if bad_classes:
        raise PlanError("Une catégorie de calque est inconnue.")
    document = _open(name, contents)
    model = document.modelspace()
    if len(model) > MAX_ENTITIES:
        raise PlanError("Le dessin dépasse la limite de 100 000 entités. Exportez un seul niveau.")

    metadata = DRAWING_UNITS.get(document.units)
    warnings = []
    if settings.units != "auto":
        source_units = settings.units
        scale = next(factor for unit, factor in DRAWING_UNITS.values() if unit == source_units)
        if not metadata or metadata[0] != source_units:
            declared = metadata[0] if metadata else "indéterminée"
            warnings.append(f"Unité déclarée {declared}. L’analyse utilise {source_units} sur sélection de l’utilisateur.")
    elif not metadata:
        raise PlanError("L’unité du dessin est absente ou inconnue. Choisissez l’unité dans les paramètres.")
    else:
        source_units, scale = metadata

    features = []
    unknown = []
    skipped = 0
    processed = 0
    for entity in model:
        layer = entity.dxf.get("layer", "0")
        kind = classify(layer, entity.dxf.name if entity.dxftype() == "INSERT" else "", settings.layer_overrides)
        if kind == "ignore":
            continue
        shape_parts = []
        for child, child_layer in _flatten(entity):
            processed += 1
            if processed > MAX_ENTITIES:
                raise PlanError("Les blocs développés dépassent 100 000 entités. Simplifiez le dessin.")
            child_kind = kind or classify(child_layer, overrides=settings.layer_overrides)
            if child_kind == "ignore":
                continue
            try:
                geometry = _entity_geometry(child, scale, child_kind)
            except (ValueError, TypeError, ezdxf.DXFError, GEOSException):
                skipped += 1
                continue
            if geometry is None or geometry.is_empty:
                continue
            if kind:
                shape_parts.append(geometry)
            elif child_kind:
                features.append(Feature(_identity(child, str(processed)), child_layer, child_kind, geometry, source="calque", confidence=None))
            else:
                unknown.append(Feature(_identity(child, str(processed)), child_layer, "", geometry))
        if shape_parts:
            geometry = shape_parts[0] if len(shape_parts) == 1 else unary_union(shape_parts)
            features.append(Feature(_identity(entity, str(processed)), layer, kind, geometry, source="calque", confidence=None))

    outlines = [feature.geometry for feature in features if feature.kind == "emprise"]
    boundary = surface(unary_union(outlines))
    if boundary.is_empty and outlines:
        boundary = surface(unary_union(list(polygonize(unary_union(outlines)))))
    if boundary.is_empty:
        candidates = [item.geometry for item in unknown if item.geometry.area > 1]
        if not candidates:
            lines = [item.geometry for item in unknown if item.geometry.geom_type == "LineString"]
            candidates = list(polygonize(unary_union(lines)))
        if candidates:
            boundary = max(candidates, key=lambda shape: shape.area)
            warnings.append("Emprise déduite du plus grand contour fermé. Vérifiez le contour avant de retenir une variante.")
        else:
            raise PlanError("Aucun périmètre fermé détecté. Affectez le calque du contour à « Emprise » dans les paramètres.")
    if boundary.area < 10 or any(limit > 600 for limit in (boundary.bounds[2] - boundary.bounds[0], boundary.bounds[3] - boundary.bounds[1])):
        raise PlanError("L’emprise calculée est hors plage pour un parking sur un niveau. Vérifiez l’unité du dessin.")
    if skipped:
        warnings.append(f"{skipped} entité(s) de géométrie illisible ont été ignorées.")
    vision_stats = {
        "mode_actif": "calques",
        "modele_disponible": False,
        "modele_statut": "non_sollicite",
        "appels_modele": 0,
        "predictions_retenues": 0,
    }
    if settings.vision and unknown:
        try:
            from .vision import infer_shapes
        except ImportError as exc:
            raise PlanError("OpenCV indisponible. Installez les dépendances ou désactivez l’analyse OpenCV.") from exc
        inferred, unknown = infer_shapes(unknown, boundary, use_model=settings.vision_model, stats=vision_stats)
        features.extend(inferred)
        if inferred:
            counts = Counter(CLASSES[item.kind] for item in inferred)
            summary = ", ".join(f"{kind} × {count}" for kind, count in sorted(counts.items()))
            warnings.append(
                f"OpenCV propose {len(inferred)} élément(s) par analyse des formes ({summary}). "
                "Le calcul tient compte de ces hypothèses. Vérifiez les catégories et corrigez les calques si nécessaire."
            )
        else:
            warnings.append("OpenCV n’a reconnu aucune forme supplémentaire dans les calques non classés.")
    unknown_layers = Counter(item.layer for item in unknown)
    if unknown_layers:
        warnings.append("Certains calques restent à classer. Associez les calques d’obstacles aux catégories avant la vérification finale.")
    return Plan(Path(name).name, source_units, boundary, tuple(features), dict(sorted(unknown_layers.items())),
                tuple(warnings), attribution(contents), vision_stats=vision_stats)


def inspect_layers(name: str, contents: bytes) -> dict[str, int]:
    model = _open(name, contents).modelspace()
    if len(model) > MAX_ENTITIES:
        raise PlanError("Le dessin dépasse 100 000 entités.")
    return dict(sorted(Counter(item.dxf.get("layer", "0") for item in model).items()))


def physical_obstacles(plan: Plan) -> BaseGeometry:
    footprints = []
    for feature in plan.of_kind(*OBSTACLES):
        if feature.geometry.area:
            footprints.append(feature.geometry)
        else:
            footprints.append(feature.geometry.buffer(0.10, cap_style="square"))
    return unary_union(footprints)
