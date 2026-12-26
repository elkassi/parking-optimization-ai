from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field
from shapely.geometry import LineString, MultiLineString
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union


class Settings(BaseModel, frozen=True):
    units: Literal["auto", "m", "cm", "mm", "po", "pi"] = "auto"
    layer_overrides: dict[str, str] = Field(default_factory=dict)
    angle: Literal["auto", 0, 45, 60, 90] = "auto"
    vision: bool = False
    vision_model: bool = True
    width: float = Field(default=2.5, ge=1.8, le=4)
    depth: float = Field(default=5, ge=3.5, le=8)
    pmr_width: float = Field(default=3.3, ge=2.8, le=5)
    transfer_width: float = Field(default=0.8, ge=0.5, le=1.8)
    pedestrian_width: float = Field(default=1.5, ge=0.9, le=3)
    multi_aisle: bool = True
    adaptive_access: bool = False
    circulation_retention: int = Field(default=95, ge=90, le=100)
    aisle_width: float = Field(default=6, ge=3, le=9)
    clearance: float = Field(default=0.2, ge=0, le=2)
    min_pmr: int = Field(default=2, ge=0, le=20)
    variants: int = Field(default=4, ge=1, le=4)
    solve_seconds: float = Field(default=3, ge=1, le=30)


class PlanError(ValueError):
    """Erreurs que l'utilisateur peut résoudre en corrigeant le plan ou ses paramètres."""


@dataclass(frozen=True)
class Feature:
    id: str
    layer: str
    kind: str
    geometry: BaseGeometry
    inferred: bool = False
    source: str = "non renseignée"
    confidence: float | None = None

@dataclass(frozen=True)
class Plan:
    name: str
    source_units: str
    boundary: BaseGeometry
    features: tuple[Feature, ...]
    unclassified_layers: dict[str, int]
    warnings: tuple[str, ...]
    attribution: str = ""
    vision_stats: dict = field(default_factory=dict)

    def of_kind(self, *kinds: str) -> tuple[Feature, ...]:
        return tuple(feature for feature in self.features if feature.kind in kinds)


@dataclass(frozen=True)
class AccessPath:
    portal_id: str
    threshold: LineString
    path: LineString
    connector_area: BaseGeometry
    manoeuvre_area: BaseGeometry
    portal_width: float
    connector_width: float
    aisle_width: float
    mode: Literal["rectiligne", "virage"]
    turn_radius: float | None = None


@dataclass(frozen=True)
class Road:
    axis: LineString | MultiLineString
    area: BaseGeometry
    inferred: bool = False
    margin: float = 0.0
    bends: int = 0
    aisles: tuple[LineString, ...] = ()
    connectors: tuple[LineString, ...] = ()
    accesses: tuple[AccessPath, ...] = ()

    @property
    def aisle_count(self):
        return len(self.aisles) or 1

    @property
    def axis_length(self) -> float:
        """Longueur du réseau, sans compter deux fois un tronçon partagé."""
        if not self.accesses:
            return self.axis.length
        return unary_union([self.axis, *(access.path for access in self.accesses)]).length


@dataclass(frozen=True)
class Space:
    shape: BaseGeometry
    aisle_contact: LineString
    angle: int
    width: float
    depth: float
    obstacle_distance: float
    strip: BaseGeometry | None = None
    walkway: BaseGeometry | None = None
    walking_distance: float = 0
    setback: float = 0

    @property
    def accessible(self) -> bool:
        return self.strip is not None


@dataclass(frozen=True)
class Layout:
    id: str
    title: str
    spaces: tuple[Space, ...]
    road: Road
    walkway: BaseGeometry
    score_status: str
    profile: str
    residual: BaseGeometry
    circulation: float
    score: float

    @property
    def walk(self) -> float | None:
        lengths = [space.walking_distance for space in self.spaces if space.accessible]
        return sum(lengths) / len(lengths) if lengths else None

    @property
    def pmr(self) -> int:
        return sum(space.accessible for space in self.spaces)

    @property
    def count(self) -> int:
        return len(self.spaces)


@dataclass(frozen=True)
class Analysis:
    plan: Plan
    settings: Settings
    usable: BaseGeometry
    layouts: tuple[Layout, ...]
    elapsed: float
    notes: tuple[str, ...] = ()
    trials: tuple[dict, ...] = ()
    access_diagnostics: tuple[dict, ...] = ()

    def __post_init__(self):
        if self.access_diagnostics:
            object.__setattr__(self, "access_diagnostics", self.diagnostics_for(self.layouts))

    def diagnostics_for(self, layouts: tuple[Layout, ...]) -> tuple[dict, ...]:
        """Ne donner une mesure commune que si toutes les variantes la partagent."""
        result = []
        for diagnostic in self.access_diagnostics:
            if diagnostic["statut"] not in ("candidat", "raccorde", "selon_variante"):
                result.append(diagnostic)
                continue
            portal = diagnostic["seuil_id"]
            paths = [a for layout in layouts for a in layout.road.accesses if a.portal_id == portal]
            dimensions = {(a.connector_width, a.mode, a.turn_radius) for a in paths}
            d = dict(diagnostic)
            for key in ("largeur_raccordement_m", "mode_raccordement", "rayon_braquage_m"):
                d.pop(key, None)
            if not paths:
                d.update(statut="non_retenu", message="Aucun raccordement adaptatif retenu pour ce seuil.")
            elif len(paths) != len(layouts) or len(dimensions) != 1:
                d.update(statut="selon_variante", message="Le raccordement dépend de la variante sélectionnée.")
            else:
                access = paths[0]
                d.update(
                    statut="raccorde",
                    largeur_raccordement_m=round(access.connector_width, 2),
                    mode_raccordement=access.mode,
                    rayon_braquage_m=round(access.turn_radius, 2) if access.turn_radius is not None else None,
                    message=f"Seuil {portal} raccordé en mode {access.mode} avec une largeur utile "
                            f"de {access.connector_width:.2f} m.",
                )
            result.append(d)
        return tuple(result)

    def residual_areas(self, layout: Layout) -> dict[str, float]:
        """Screen each connected patch. Passing these tests does not prove that a stall fits."""
        small, isolated, uncertain = "Trop petit ou trop étroit", "Sans façade sur la voie", "À étudier"
        result = dict.fromkeys([small, isolated, uncertain], 0.)
        width = min(self.settings.width, self.settings.depth)
        area = self.settings.width * self.settings.depth
        road_edge = layout.road.area.boundary.buffer(0.001)
        pieces = getattr(layout.residual, "geoms", (layout.residual,))
        for piece in pieces:
            if piece.is_empty or not piece.area:
                continue
            if piece.area < area - 1e-6 or piece.buffer(-width / 2 + .001).is_empty:
                reason = small
            elif piece.boundary.intersection(road_edge).length < width - .005:
                reason = isolated
            else:
                reason = uncertain
            result[reason] += piece.area
        return result

    def indicators(self, layout: Layout) -> dict:
        distance = layout.walk
        return {
            "total": layout.count,
            "standard": layout.count - layout.pmr,
            "pmr": layout.pmr,
            "m2_par_place": round(self.plan.boundary.area / layout.count, 2),
            "nb_allees": layout.road.aisle_count,
            "voie_m": round(layout.road.axis_length, 2),
            "marche_pmr_m": round(distance, 2) if distance is not None else None,
            "degagement_min_m": round(min(space.obstacle_distance for space in layout.spaces), 2),
            "angle_deg": next((s.angle for s in layout.spaces if not s.accessible), None),
            "surface_libre_m2": round(layout.residual.area, 2),
            "virages": layout.road.bends,
            "largeur_voie_m": self.settings.aisle_width,
            "recul_m": round(min(s.setback for s in layout.spaces), 2),
            "marge_voie_m": round(layout.road.margin, 2),
            "circulation_sur_100": round(layout.circulation, 2),
            "score_sur_100": round(layout.score, 2),
        }
