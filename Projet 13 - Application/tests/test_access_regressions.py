"""Régressions sur les accès adaptatifs, le gabarit et les mesures des variantes."""
from math import atan2, cos, degrees, radians, sin

import pytest
from shapely.affinity import rotate, translate
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from parking.adaptive_access import build_swept_connector
from parking.models import Feature, Plan, Settings
from parking.optimize import analyse


def gate(a, b):
    return Feature("V1", "ACCES_VEHICULE", "acces_vehicule", LineString([a, b]))


def pedestrian():
    return Feature("P1", "ACCES_PIETON", "acces_pieton", LineString([(30, 22), (32, 22)]))


def car_at(x, y, angle):
    # Repère sur l'essieu arrière. Gabarit décrit dans parking/adaptive_access.py.
    return translate(rotate(box(-1, -0.95, 3.7, 0.95), angle, origin=(0, 0)), x, y)


def test_monte_voitures_seul_sans_donnees():
    lift = Feature("E_AUTO", "ASCENSEUR", "ascenseur", box(0, 7.5, 5.95, 14.5))
    plan = Plan("lift.dxf", "m", box(6, 0, 38, 22),
                (gate((6, 8), (6, 14)), lift, pedestrian()), {}, ())
    res = analyse(plan, Settings(adaptive_access=True, aisle_width=6, angle=90, min_pmr=2))
    assert res.access_diagnostics[0]["etude_specifique_requise"]
    assert not res.layouts, f"Capacités malgré le seul accès non validé : {[v.count for v in res.layouts]}"


def test_fin_du_raccordement_sans_chevauchement():
    plan = Plan("junction.dxf", "m", box(0, 0, 30, 20),
                (gate((2.75, 0), (5.25, 0)),), {}, ())
    res = analyse(plan, Settings(adaptive_access=True, multi_aisle=False,
                                 min_pmr=0, angle=90, variants=1))
    assert res.layouts
    for layout in res.layouts:
        assert layout.road.accesses
        for acc in layout.road.accesses:
            (x0, y0), (x, y) = acc.path.coords[-2:]
            # Le raccordement doit arriver tangent à l'allée, sans saut de direction.
            (ax, ay), (bx, by) = layout.road.axis.coords
            assert acc.path.distance(layout.road.axis) < 0.001
            assert (x - x0) * (by - ay) == pytest.approx((y - y0) * (bx - ax), abs=1e-6)
            car = car_at(x, y, degrees(atan2(y - y0, x - x0)))
            overlap = max(car.intersection(s.shape).area for s in layout.spaces)
            assert overlap <= 1e-5, f"{layout.count} places, empiètement de {overlap:.4f} m²"


def test_poteau_dans_balayage_avant():
    result = build_swept_connector([(0, 0), (10, 0), (10, 10)], 2.5, turn_radius=5)
    assert result is not None
    _, swept, _, radius = result
    assert radius == pytest.approx(5)
    # Arc de rayon 5 et de centre (5, 5). Position du véhicule à 70 degrés.
    t = radians(70)
    car = car_at(5 + 5 * sin(t), 5 - 5 * cos(t), 70)
    post = box(11.55, 6.2, 11.75, 6.4)
    assert car.covers(post)
    assert swept.intersection(post).area == pytest.approx(post.area, abs=1e-6)


@pytest.fixture(scope="module")
def narrow():
    plan = Plan("narrow.dxf", "m", box(0, 0, 36, 22),
                (gate((0, 9.1), (0, 12.9)), pedestrian()), {}, ())
    res = analyse(plan, Settings(aisle_width=6, min_pmr=2, adaptive_access=True,
                                 variants=1, angle=90, multi_aisle=False))
    assert len(res.layouts) == 1 and res.layouts[0].road.accesses
    return res


def test_largeur_affichee_de_la_variante_retenue(narrow):
    acc = narrow.layouts[0].road.accesses[0]
    diag = next(d for d in narrow.access_diagnostics if d["seuil_id"] == acc.portal_id)
    assert diag["largeur_raccordement_m"] == pytest.approx(acc.connector_width, abs=0.005)


def test_longueur_totale_des_voies(narrow):
    layout = narrow.layouts[0]
    road = layout.road
    total = unary_union([road.axis, *(a.path for a in road.accesses)]).length
    assert narrow.indicators(layout)["voie_m"] == pytest.approx(total, abs=0.005)


@pytest.mark.parametrize("sign", [1, -1])
def test_gabarit_complet_sur_les_deux_sens_de_virage(sign):
    # Vérifier des poses entre les sommets de l'axe, dont l'arrière en entrée
    # de courbe et le porte-à-faux avant à la jonction avec le tronçon droit.
    _, swept, _, _ = build_swept_connector([(0, 0), (10, 0), (10, sign * 10)], 2.5)
    for angle in (0, 2.5, 13, 28, 47.5, 79, 88.5, 90):
        t = radians(angle)
        car = car_at(5 + 5 * sin(t), sign * (5 - 5 * cos(t)), sign * angle)
        assert car.difference(swept).area < 1e-6
    assert car_at(10, sign * 10, sign * 90).difference(swept).area < 1e-6


def test_garage_de_six_metres_garde_sa_capacite_en_mode_adaptatif():
    from parking.cad import load_plan
    from studio_api import EXAMPLES_BY_ID

    example = EXAMPLES_BY_ID["garage"]
    settings = example.settings.model_copy(update={"adaptive_access": True, "variants": 1})
    plan = load_plan(example.path.name, example.path.read_bytes(), settings)
    res = analyse(plan, settings)
    assert res.layouts[0].count == 24
    assert not res.layouts[0].road.accesses
    assert all(d["statut"] != "raccorde" for d in res.access_diagnostics)
