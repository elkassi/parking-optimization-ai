from dataclasses import dataclass
import io
import json
from zipfile import ZIP_DEFLATED, ZipFile

import ezdxf
from ezdxf.enums import TextEntityAlignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from .models import AccessPath, Analysis, Layout, Road


VALIDATION = "Dimensions et conformité à faire valider par un professionnel."
CIRCULATION = (
    "Sur 100 points, le recul des places aux extrémités et aux virages rapporte jusqu’à 50 points "
    "à partir d’une demi-largeur de voie, la marge aux obstacles hors extrémités jusqu’à 25 points "
    "à partir de 1 m et la rectitude 25 points divisés par 1 + le nombre de virages. "
    "L’indice ne simule pas le trafic."
)
WEIGHTS = {"capacite": 40, "circulation": 25, "acces_pmr": 25, "occupation": 10}


def _weights(analysis):
    values = WEIGHTS.copy()
    if analysis.settings.min_pmr == 0:
        values["acces_pmr"] = 0
    return {key: value / sum(values.values()) for key, value in values.items()}


@dataclass(frozen=True)
class Style:
    label: str
    line: str
    fill: str | None
    dxf_color: int


STYLES = {
    "A_EMPRISE": Style("Emprise", "#364B49", "#FAFCFA", 7),
    "R_RESIDUEL": Style("Surface libre", "#BE9349", "#FAEACA", 44),
    "R_VOIE": Style("Voie véhicules", "#709398", "#DCE9EB", 5),
    "R_RACCORDEMENT": Style("Chemin de raccordement", "#3B7696", "#CFE3EE", 5),
    "R_MANOEUVRE": Style("Zone de manœuvre", "#B45309", "#FDE68A", 30),
    "R_CHEMIN_PIETON": Style("Cheminement PMR", "#567A40", "#DDEAC8", 3),
    "R_PLACE_STD": Style("Place standard", "#7F9B8E", "#E0EBE3", 3),
    "R_PLACE_PMR": Style("Place PMR", "#167368", "#A8D7CC", 4),
    "R_TRANSFERT": Style("Bande de transfert", "#167368", "#F1F9F5", 4),
    "A_MUR": Style("Mur", "#2D403F", "#2D403F", 7),
    "A_POTEAU": Style("Poteau", "#A34131", "#B95945", 1),
    "A_ESCALIER": Style("Escalier", "#94662E", "#E6CEA9", 30),
    "A_PORTE": Style("Porte", "#9C611D", None, 30),
    "A_ASCENSEUR": Style("Ascenseur", "#775E45", "#DDD0C1", 30),
    "A_RAMPE": Style("Rampe", "#786849", "#DDD6BD", 32),
    "A_EXCLUSION": Style("Exclusion", "#9C514F", "#EDCECC", 1),
    "A_ACCES_VEHICULE": Style("Accès véhicules", "#235D83", None, 5),
    "A_ACCES_PIETON": Style("Accès piéton", "#385B2A", None, 3),
    "R_AXE": Style("Axe d’allée", "#426970", None, 5),
    "R_LIAISON": Style("Liaison entre allées", "#714786", None, 6),
    "R_AXE_RACCORDEMENT": Style("Axe de raccordement", "#1D4ED8", None, 5),
    "R_SEUIL": Style("Seuil d’accès", "#0891B2", None, 4),
}


def road_summary(road: Road) -> str:
    if road.aisle_count == 1:
        return "1 allée"
    count = len(road.connectors)
    return f"{road.aisle_count} allées parallèles · {count} liaison{'s' if count > 1 else ''}"


@dataclass(frozen=True)
class Mark:
    layer: str
    geometry: BaseGeometry
    name: str = ""


def components(geometry):
    if geometry.is_empty:
        return
    if hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from components(part)
    else:
        yield geometry


def marks(analysis: Analysis, layout: Layout | None) -> list[Mark]:
    result = [Mark("A_EMPRISE", analysis.plan.boundary)]
    if layout:
        result.append(Mark("R_RESIDUEL", layout.residual))
        result.append(Mark("R_VOIE", layout.road.area))
        for acc in layout.road.accesses:
            result.append(Mark("R_RACCORDEMENT", acc.connector_area))
            result.append(Mark("R_MANOEUVRE", acc.manoeuvre_area))
        result.append(Mark("R_CHEMIN_PIETON", layout.walkway))
        count, pmr = 0, 0
        for space in layout.spaces:
            if space.accessible:
                pmr += 1
                result.append(Mark("R_PLACE_PMR", space.shape, f"PMR {pmr:02}"))
                result.append(Mark("R_TRANSFERT", space.strip))
            else:
                count += 1
                result.append(Mark("R_PLACE_STD", space.shape, f"S{count:02}"))
        for axis in layout.road.aisles or (layout.road.axis,):
            result.append(Mark("R_AXE", axis))
        result.extend(Mark("R_LIAISON", axis) for axis in layout.road.connectors)
        for acc in layout.road.accesses:
            result.append(Mark("R_AXE_RACCORDEMENT", acc.path))
            result.append(Mark("R_SEUIL", acc.threshold, acc.portal_id))
    for feature in analysis.plan.features:
        layer = f"A_{feature.kind.upper()}"
        if layer in STYLES and feature.kind != "emprise":
            label = feature.id if feature.kind in ("acces_vehicule", "acces_pieton", "poteau") else ""
            result.append(Mark(layer, feature.geometry, label))
    return result


def dxf_export(analysis: Analysis, layout: Layout) -> bytes:
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    doc.header["$MEASUREMENT"] = 1
    adaptive_layers = {"R_RACCORDEMENT", "R_MANOEUVRE", "R_AXE_RACCORDEMENT", "R_SEUIL"}
    for name, style in STYLES.items():
        if name == "R_LIAISON" and not layout.road.connectors:
            continue
        if name in adaptive_layers and not layout.road.accesses:
            continue
        doc.layers.new(name, dxfattribs={"color": style.dxf_color})
    doc.layers.new("R_TEXTES", dxfattribs={"color": 7})
    space = doc.modelspace()
    for mark in marks(analysis, layout):
        attrs = {"layer": mark.layer}
        for part in components(mark.geometry):
            if part.geom_type == "Polygon":
                space.add_lwpolyline(list(part.exterior.coords)[:-1], close=True, dxfattribs=attrs)
                for ring in part.interiors:
                    space.add_lwpolyline(list(ring.coords)[:-1], close=True, dxfattribs=attrs)
            elif part.geom_type == "LineString":
                space.add_lwpolyline(list(part.coords), dxfattribs=attrs)
            elif part.geom_type == "Point":
                space.add_point((part.x, part.y), dxfattribs=attrs)
        if mark.name and mark.layer.startswith("R_PLACE"):
            point = mark.geometry.centroid
            text = space.add_text(mark.name, height=0.24, dxfattribs={"layer": "R_TEXTES"})
            text.set_placement((point.x, point.y), align=TextEntityAlignment.MIDDLE_CENTER)
    xmin, ymin, xmax, ymax = analysis.plan.boundary.bounds
    metrics = analysis.indicators(layout)
    annotations = [
        f"{layout.title} - {layout.count} places, dont {layout.pmr} PMR",
        road_summary(layout.road) + f"   /   Longueur des axes {_fr(metrics['voie_m'])} m",
        f"Angle standard {_angle(metrics)}   /   Surface libre {_fr(metrics['surface_libre_m2'])} m²",
        f"Circulation {_fr(metrics['circulation_sur_100'])}/100   /   Score global {_fr(metrics['score_sur_100'])}/100",
        VALIDATION,
    ]
    if any(feature.inferred for feature in analysis.plan.features):
        annotations.append("Éléments déduits par OpenCV à vérifier sur le plan initial.")
    if layout.road.inferred:
        annotations.append("Voie et accès véhicules proposés à confirmer.")
    if layout.road.connectors:
        annotations.append("Vérifier le braquage aux jonctions entre allées.")
    for acc in layout.road.accesses:
        annotations.append(
            f"Accès adaptatif ({acc.portal_id}) : seuil {_fr(round(acc.portal_width, 2))} m, "
            f"raccordement {_fr(round(acc.connector_width, 2))} m ({acc.mode}), "
            f"allée intérieure {_fr(round(acc.aisle_width, 2))} m."
        )
    if analysis.plan.attribution:
        annotations.append(analysis.plan.attribution)
    for index, title in enumerate(annotations):
        space.add_text(title, height=0.35 if not index else 0.25, dxfattribs={"layer": "R_TEXTES"}).set_placement(
            (xmin, ymin - (index + 1) * 0.62)
        )
    bottom = ymin - len(annotations) * 0.62
    doc.set_modelspace_vport(height=max(ymax - bottom, 8) * 1.15, center=((xmin + xmax) / 2, (bottom + ymax) / 2))
    output = io.StringIO()
    doc.write(output)
    return output.getvalue().encode("utf-8")


def _serialize_access(acc: AccessPath) -> dict:
    return {
        "seuil_id": acc.portal_id,
        "mode": acc.mode,
        "largeur_seuil_m": round(acc.portal_width, 2),
        "largeur_raccordement_m": round(acc.connector_width, 2),
        "largeur_allee_m": round(acc.aisle_width, 2),
        "rayon_braquage_m": round(acc.turn_radius, 2) if acc.turn_radius is not None else None,
        "surface_manoeuvre_m2": round(acc.manoeuvre_area.area, 2),
        "seuil": mapping(acc.threshold),
        "axe_raccordement": mapping(acc.path),
        "chemin_raccordement": mapping(acc.connector_area),
        "zone_manoeuvre": mapping(acc.manoeuvre_area),
    }


def result_data(analysis: Analysis, selected_layouts=None) -> dict:
    layouts = analysis.layouts if selected_layouts is None else tuple(selected_layouts)
    plan = analysis.plan
    from collections import Counter
    counts = Counter(feature.kind for feature in plan.features)
    extra_top = {}
    if analysis.settings.adaptive_access or analysis.access_diagnostics:
        from .adaptive_access import HYPOTHESES_ACCES
        extra_top["hypotheses_acces"] = HYPOTHESES_ACCES()
        extra_top["diagnostics_acces"] = list(analysis.diagnostics_for(layouts))

    return {
        "plan": {
            "fichier": plan.name,
            "unite_source": plan.source_units,
            "surface_m2": round(plan.boundary.area, 2),
            "emprise": mapping(plan.boundary),
            "detections": dict(sorted(counts.items())),
            "calques_a_verifier": plan.unclassified_layers,
            **({"attribution": plan.attribution} if plan.attribution else {}),
            "vision_stats": plan.vision_stats,
            "objets": [
                {
                    "id": item.id,
                    "classe": item.kind,
                    "calque": item.layer,
                    "source": item.source,
                    "confiance": item.confidence,
                }
                for item in plan.features
            ],
            "hypotheses_opencv": [
                {
                    "id": item.id,
                    "calque": item.layer,
                    "categorie": item.kind,
                    "source": item.source,
                    "confiance": item.confidence,
                    "geometrie": mapping(item.geometry),
                }
                for item in plan.features if item.inferred
            ],
        },
        "surface_disponible_m2": round(analysis.usable.area, 2),
        "parametres": analysis.settings.model_dump(),
        "essais_angles": list(analysis.trials),
        **extra_top,
        "notation": {
            "poids_normalises": _weights(analysis),
            "quota_pmr_nul": "Le poids de l’accès PMR est alors réparti au prorata des autres critères.",
            "capacite": "Nombre de places divisé par la capacité maximale trouvée.",
            "acces_pmr": "10 / (10 + trajet PMR moyen en mètres).",
            "occupation": "Surface des places divisée par la surface disponible.",
            "circulation": CIRCULATION,
            "surface_libre": "Surface disponible restante après déduction des places, de la voie et des cheminements.",
        },
        "variantes": [
            {"id": layout.id, "titre": layout.title, "profil": layout.profile, "statut_solveur": layout.score_status,
             "indicateurs": analysis.indicators(layout), "voie": mapping(layout.road.area),
             "axe_voie": mapping(layout.road.axis), "voie_proposee": layout.road.inferred,
             "axes_allees": [mapping(axis) for axis in layout.road.aisles or (layout.road.axis,)],
             "axes_liaison": [mapping(axis) for axis in layout.road.connectors],
             **(
                 {"acces_adaptatifs": [_serialize_access(acc) for acc in layout.road.accesses],
                  "diagnostics_acces": list(analysis.diagnostics_for((layout,)))}
                 if (layout.road.accesses or analysis.settings.adaptive_access) else {}
             ),
             "surface_libre": mapping(layout.residual),
             "diagnostic_surface_libre_m2": {key: round(value, 2) for key, value in analysis.residual_areas(layout).items()},
             "cheminement_pieton": mapping(layout.walkway),
             "places": [
                 {"type": "PMR" if item.accessible else "standard", "angle": item.angle,
                  "largeur_m": item.width, "profondeur_m": item.depth, "geometrie": mapping(item.shape),
                  "transfert": mapping(item.strip) if item.accessible else None}
                 for item in layout.spaces
             ]}
            for layout in layouts
        ],
        "temps_secondes": round(analysis.elapsed, 2),
        "observations": list(analysis.notes),
        "validation": VALIDATION,
    }


def _fr(value) -> str:
    return "-" if value is None else f"{value:g}".replace(".", ",")


def _angle(metrics) -> str:
    return "-" if metrics["angle_deg"] is None else f"{metrics['angle_deg']}°"


def _draw_map(pdf, analysis: Analysis, layout: Layout, panel):
    ux, uy, width, height = panel
    xmin, ymin, xmax, ymax = analysis.plan.boundary.bounds
    scale = min(width / (xmax - xmin), height / (ymax - ymin))
    ox = ux + (width - (xmax - xmin) * scale) / 2 - xmin * scale
    oy = uy + (height - (ymax - ymin) * scale) / 2 - ymin * scale

    def project(x, y, *unused):
        return ox + scale * x, oy + scale * y

    def path_coords(path, coordinates, closed=False):
        points = list(coordinates)
        path.moveTo(*project(*points[0]))
        for point in points[1:]:
            path.lineTo(*project(*point))
        if closed:
            path.close()

    pdf.saveState()
    clip = pdf.beginPath()
    clip.rect(ux - 2, uy - 2, width + 4, height + 4)
    pdf.clipPath(clip, stroke=0)
    for mark in marks(analysis, layout):
        style = STYLES[mark.layer]
        pdf.setStrokeColor(colors.HexColor(style.line))
        pdf.setLineWidth(1.5 if mark.layer == "R_SEUIL" else 1 if mark.layer.startswith("A_") or mark.layer in ("R_LIAISON", "R_AXE_RACCORDEMENT") else 0.5)
        pdf.setDash({"R_AXE": [5, 3], "R_LIAISON": [2, 2], "R_AXE_RACCORDEMENT": [4, 2]}.get(mark.layer, []))
        for part in components(mark.geometry):
            path = pdf.beginPath()
            if part.geom_type == "Polygon":
                path_coords(path, part.exterior.coords, closed=True)
                for interior in part.interiors:
                    path_coords(path, interior.coords, closed=True)
                pdf.setFillColor(colors.HexColor(style.fill or style.line))
                pdf.drawPath(path, stroke=1, fill=1, fillMode=0)
            elif part.geom_type == "LineString":
                path_coords(path, part.coords)
                pdf.drawPath(path, stroke=1)
            elif part.geom_type == "Point":
                pdf.setFillColor(colors.HexColor(style.line))
                pdf.circle(*project(part.x, part.y), 2, stroke=0, fill=1)
        if mark.name and mark.layer.startswith("R_PLACE") and layout.count <= 85 and scale >= 5:
            center = mark.geometry.centroid
            x, y = project(center.x, center.y)
            pdf.setFillColor(colors.HexColor("#16372F"))
            pdf.setFont("Helvetica-Bold", min(8, max(4, scale * 0.43)))
            pdf.drawCentredString(x, y - 2.2, mark.name)
    pdf.restoreState()


def pdf_export(analysis: Analysis, selected_layouts=None) -> bytes:
    layouts = analysis.layouts if selected_layouts is None else tuple(selected_layouts)
    output = io.BytesIO()
    width, height = landscape(A4)
    pdf = canvas.Canvas(output, pagesize=(width, height))
    pdf.setTitle("Résultat attendu - Projet 13")
    pdf.setSubject("Comparaison de variantes d’implantation de parking")
    ink = colors.HexColor("#173530")
    muted = colors.HexColor("#536966")
    teal = colors.HexColor("#146658")
    line = colors.HexColor("#CDDBD5")
    pale = colors.HexColor("#EFF5F1")
    left, right = 38, width - 38
    span = right - left
    settings = analysis.settings
    total_pages = len(layouts) + 1

    def label(x, y, text, size=10, color=ink, bold=False, align="left", limit=None):
        font = "Helvetica-Bold" if bold else "Helvetica"
        text = str(text).replace("\n", " ").replace("\r", " ")
        if limit and pdf.stringWidth(text, font, size) > limit:
            while text and pdf.stringWidth(text + "...", font, size) > limit:
                text = text[:-1]
            text += "..."
        pdf.setFillColor(color)
        pdf.setFont(font, size)
        draw = {"left": pdf.drawString, "right": pdf.drawRightString, "center": pdf.drawCentredString}
        draw[align](x, y, text)

    def rule(x1, x2, y):
        pdf.setStrokeColor(line)
        pdf.setLineWidth(0.6)
        pdf.line(x1, y, x2, y)

    def frame(title, subtitle, page):
        pdf.setFillColor(teal)
        pdf.rect(0, height - 7, width, 7, stroke=0, fill=1)
        label(left, 556, "PROJET 13    /    IMPLANTATION DE PARKING", 10, teal, True)
        label(right, 556, analysis.plan.name, 10, muted, align="right", limit=span - 260)
        label(left, 520, title, 27, bold=True, limit=span)
        label(left, 497, subtitle, 11, muted, limit=span)
        rule(left, right, 42)
        label(left, 24, VALIDATION, 9, muted)
        if analysis.plan.attribution:
            label(left, 11, analysis.plan.attribution, 7.8, muted)
        label(right, 24, f"{page} / {total_pages}", 9, muted, align="right")

    def legend(layout):
        used = {m.layer for m in marks(analysis, layout) if not m.geometry.is_empty}
        order = [k for k in STYLES if k in used and k != "A_EMPRISE"]
        x, y = left, 80
        for key in order:
            style = STYLES[key]
            item_width = 26 + pdf.stringWidth(style.label, "Helvetica", 9)
            if x + item_width > right:
                x, y = left, y - 19
            pdf.setStrokeColor(colors.HexColor(style.line))
            if style.fill:
                pdf.setFillColor(colors.HexColor(style.fill))
                pdf.rect(x, y - 1, 9, 8, stroke=1, fill=1)
            else:
                pdf.setLineWidth(1.6)
                pdf.setDash({"R_AXE": [3, 2], "R_LIAISON": [1, 2], "R_AXE_RACCORDEMENT": [3, 2]}.get(key, []))
                pdf.line(x, y + 3, x + 10, y + 3)
                pdf.setDash([])
                pdf.setLineWidth(0.6)
            label(x + 14, y, style.label, 9)
            x += item_width

    angles = "   /   ".join(
        f"{test['angle_deg']}° ({test['meilleure_capacite']} place{'s' if test['meilleure_capacite'] > 1 else ''})"
        if test["meilleure_capacite"] else f"{test['angle_deg']}° ({test['statut'].lower()})"
        for test in analysis.trials
    )
    frame("Comparaison des variantes",
          "Meilleure capacité trouvée par angle standard    " + (angles or "Aucun essai concluant"), 1)
    pdf.setFillColor(pale)
    pdf.roundRect(left, 424, span, 54, 6, stroke=0, fill=1)
    facts = (
        ("Emprise", _fr(round(analysis.plan.boundary.area, 2)) + " m²"),
        ("Surface disponible", _fr(round(analysis.usable.area, 2)) + " m²"),
        ("Place standard", f"{_fr(settings.width)} × {_fr(settings.depth)} m"),
        ("Largeur de voie", _fr(settings.aisle_width) + " m"),
        ("Minimum PMR", str(settings.min_pmr)),
    )
    for index, (name, value) in enumerate(facts):
        x = left + 14 + index * span / len(facts)
        label(x, 459, name, 10, muted)
        label(x, 438, value, 15, bold=True)

    columns = (
        (left + 12, "Variante"), (197, "Angle"), (244, "Total"), (296, "Standard"),
        (351, "PMR"), (398, "Allées"), (468, "Trajet PMR (m)"), (566, "Libre (m²)"),
        (658, "Circulation /100"), (755, "Score /100"),
    )
    pdf.setFillColor(ink)
    pdf.rect(left, 374, span, 30, stroke=0, fill=1)
    for i, (x, title) in enumerate(columns):
        label(x, 386, title, 9.5, colors.white, True, "center" if i else "left")
    row_height = min(32, 128 / max(1, len(layouts)))
    for index, layout in enumerate(layouts):
        y = 374 - (index + 1) * row_height
        m = analysis.indicators(layout)
        values = (layout.title, _angle(m), m["total"], m["standard"], m["pmr"], m["nb_allees"], m["marche_pmr_m"],
                  m["surface_libre_m2"], m["circulation_sur_100"], m["score_sur_100"])
        for i, ((x, _), value) in enumerate(zip(columns, values)):
            label(x, y + row_height / 2 - 4, value if isinstance(value, str) else _fr(value),
                  11, teal if i == 9 else ink, i in (0, 2, 9), "center" if i else "left", 125 if not i else 65)
        rule(left, right, y)

    label(left, 220, "Comment lire le score global", 13, teal, True)
    weighting = (
        "Capacité 40 %   /   Circulation 25 %   /   Accès PMR 25 %   /   Occupation du sol 10 %"
        if settings.min_pmr else
        "Sans quota PMR, les poids sont réajustés au prorata des critères restants (capacité 40, circulation 25, occupation 10)."
    )
    label(left, 202, weighting, 10.5, ink, True)
    label(left, 185, "La capacité se compare au meilleur total trouvé. L’occupation mesure la part de la surface disponible couverte par les places.", 10, muted)
    pmr_rule = "L’accès PMR privilégie un trajet moyen court. " if settings.min_pmr else ""
    label(left, 169, pmr_rule + "La surface libre exclut les places, la voie et les cheminements. Elle peut être inutilisable.", 10, muted)
    label(left, 153, "La circulation évalue le recul aux virages et en bout de voie (50 pts), la marge aux obstacles (25 pts) et la rectitude (25 pts), sans simulation du trafic.", 10, muted)
    notes = list(analysis.notes)
    if notes:
        label(left, 125, "Points à vérifier", 11, colors.HexColor("#875314"), True)
        for i, note in enumerate(notes[:4]):
            if i == 3 and len(notes) > 4:
                note = f"{len(notes) - 3} autres observations figurent dans le fichier indicateurs.json."
            label(left, 108 - 15 * i, note, 9.5, muted, limit=span)
    else:
        label(left, 114, "Portée du calcul", 11, teal, True)
        label(left, 96, "Les variantes comparent les solutions étudiées sur un seul niveau. Les manœuvres et les pentes restent à vérifier sur le terrain.", 10, muted)
    pdf.showPage()

    for number, layout in enumerate(layouts, 2):
        m = analysis.indicators(layout)
        standard = f"{m['standard']} standard à {_angle(m)}" if m["standard"] else "Aucune place standard"
        frame(
            layout.title,
            f"{layout.count} places   /   {standard}   /   {layout.pmr} PMR   /   {road_summary(layout.road)}"
            f"   /   {_fr(m['m2_par_place'])} m² par place   /   {_fr(m['surface_libre_m2'])} m² libres",
            number,
        )
        split = right - 198
        pdf.setFillColor(pale)
        pdf.roundRect(left, 106, split - left - 15, 371, 7, stroke=0, fill=1)
        _draw_map(pdf, analysis, layout, (left + 14, 120, split - left - 43, 343))

        pdf.setFillColor(ink)
        pdf.roundRect(split, 406, right - split, 71, 7, stroke=0, fill=1)
        label(split + 13, 453, "SCORE GLOBAL", 9, colors.white, True)
        label(split + 13, 422, f"{_fr(m['score_sur_100'])} / 100", 21, colors.white, True)
        walk = m["marche_pmr_m"]
        fields = (
            ("Circulation", f"{_fr(m['circulation_sur_100'])} / 100"),
            ("Longueur des axes", f"{_fr(m['voie_m'])} m"),
            ("Largeur de voie", f"{_fr(m['largeur_voie_m'])} m"),
            ("Virages", _fr(m["virages"])),
            ("Marge de voie", f"{_fr(m['marge_voie_m'])} m"),
            ("Recul des places", f"{_fr(m['recul_m'])} m"),
            ("Dégagement min.", f"{_fr(m['degagement_min_m'])} m"),
            ("Trajet moyen PMR", "-" if walk is None else f"{_fr(walk)} m"),
        )
        for i, (name, value) in enumerate(fields):
            y = 380 - i * 34
            label(split + 3, y, name, 10, muted)
            label(right - 3, y, value, 11, ink, True, "right")
            rule(split, right, y - 13)
        if layout.road.inferred or layout.road.connectors:
            checks = []
            if layout.road.inferred:
                checks.append("l’accès proposé")
            if layout.road.connectors:
                checks.append("le braquage")
            label(split + 3, 107, "Vérifier " + " et ".join(checks) + ".", 9, colors.HexColor("#875314"), True)
        elif analysis.notes:
            label(split + 3, 107, "Points à vérifier en page 1.", 9, colors.HexColor("#875314"), True)
        legend(layout)
        pdf.showPage()
    pdf.save()
    return output.getvalue()


def results_zip(analysis: Analysis, selected_layouts=None) -> bytes:
    layouts = analysis.layouts if selected_layouts is None else tuple(selected_layouts)

    output = io.BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(
            "Resultat attendu - Projet 13.pdf",
            pdf_export(analysis, layouts)
        )
        archive.writestr(
            "indicateurs.json",
            json.dumps(result_data(analysis, layouts), ensure_ascii=False, indent=2)
        )
        for layout in layouts:
            archive.writestr(
                f"{layout.id}.dxf",
                dxf_export(analysis, layout)
            )
    return output.getvalue()
