"""Un monte-voitures non documenté ne doit pas servir d'accès, même à pleine largeur."""

import pytest
from shapely.geometry import LineString, box

from parking.models import Feature, Plan, Settings
from parking.optimize import LENGTH_EPS, analyse


def _garage(*, alternate_width=0):
    lift = Feature("V1", "V", "acces_vehicule", LineString([(13, 0), (19, 0)]))
    shaft = Feature("E", "E", "ascenseur", box(12.5, -6, 19.5, -0.05))
    features = [lift, shaft]
    if alternate_width:
        half = alternate_width / 2
        features.append(Feature("V2", "V", "acces_vehicule",
                                LineString([(16 - half, 38), (16 + half, 38)])))
    return Plan("double_acces.dxf", "m", box(0, 0, 32, 38), tuple(features), {}, ())


def _solve(plan, multi=True):
    return analyse(plan, Settings(angle=90, variants=1, min_pmr=0, adaptive_access=True,
                                  multi_aisle=multi))


def test_seul_monte_voitures_interdit_aussi_les_reseaux_et_les_acces_inferes():
    result = _solve(_garage())
    assert not result.layouts
    assert result.trials[0]["voies_testees"] == 0
    assert result.access_diagnostics[0]["etude_specifique_requise"]
    assert any("Étude spécifique requise" in msg for msg in result.notes)


def test_un_contour_sans_acces_declare_reste_eligible_aux_propositions():
    result = _solve(Plan("contour.dxf", "m", box(0, 0, 20, 18), (), {}, ()), multi=False)
    assert result.layouts[0].road.inferred


@pytest.mark.parametrize("multi", [False, True])
def test_seule_la_seconde_entree_alimente_les_voies_classiques_et_le_reseau(multi):
    plan = _garage(alternate_width=6)
    result = _solve(plan, multi)
    lift, entry = plan.of_kind("acces_vehicule")
    assert result.plan is plan
    assert result.access_diagnostics[0]["etude_specifique_requise"]
    road = result.layouts[0].road
    assert not road.inferred
    assert (road.aisle_count > 1) == multi
    feeder = road.connectors[0] if multi else road.axis
    assert feeder.distance(entry.geometry.centroid) < LENGTH_EPS
    assert feeder.distance(lift.geometry) > LENGTH_EPS


def test_acces_etroit_valide_conserve_a_cote_du_monte_voitures():
    result = _solve(_garage(alternate_width=3.8), multi=False)
    assert result.access_diagnostics[0]["etude_specifique_requise"]
    road = result.layouts[0].road
    assert not road.inferred
    assert [acc.portal_id for acc in road.accesses] == ["V2"]
