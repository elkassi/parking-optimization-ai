"""Mesures des raccordements retenus, y compris dans un export sélectif."""

from dataclasses import replace

from shapely.geometry import LineString, Polygon, box

from parking.exports import result_data
from parking.models import AccessPath, Analysis, Layout, Plan, Road, Settings, Space


def _study():
    plan = Plan("test.dxf", "m", box(0, 0, 30, 20), (), {}, ())
    threshold = LineString([(0, 8), (0, 12)])
    path = LineString([(0, 10), (12, 10)])
    access = AccessPath("V1", threshold, path, path.buffer(1.5), box(9, 7, 14, 13),
                        4, 3, 6, "rectiligne")
    road = Road(LineString([(10, 10), (28, 10)]), box(0, 7, 28, 13), accesses=(access,))
    stall = Space(box(20, 13, 22.5, 18), LineString([(20, 13), (22.5, 13)]), 90, 2.5, 5, 1)
    a = Layout("1", "A", (stall,), road, Polygon(), "OPTIMAL", "A", Polygon(), 80, 80)
    wider = replace(access, connector_width=3.8)
    b = replace(a, id="2", profile="B", road=replace(road, accesses=(wider,)))
    candidate = {"seuil_id": "V1", "statut": "candidat", "message": ""}
    return Analysis(plan, Settings(adaptive_access=True), plan.boundary, (a, b), 0,
                    access_diagnostics=(candidate,))


def test_diagnostic_par_variante_et_export_selectif():
    study = _study()
    full = result_data(study)
    common = full["diagnostics_acces"][0]
    assert common["statut"] == "selon_variante"
    assert "largeur_raccordement_m" not in common
    for variant, width in zip(full["variantes"], [3, 3.8], strict=True):
        assert variant["diagnostics_acces"][0]["largeur_raccordement_m"] == width
        # Le segment commun de 2 m est compté une seule fois.
        assert variant["indicateurs"]["voie_m"] == 28
    selection = result_data(study, [study.layouts[1]])
    assert selection["diagnostics_acces"] == full["variantes"][1]["diagnostics_acces"]


def test_candidat_inutilise_ou_recherche_interrompue():
    study = _study()
    a = study.layouts[0]
    classic = replace(a, road=replace(a.road, accesses=()))
    for layouts in [(), (classic,)]:
        result = replace(study, layouts=layouts)
        diagnostic = result.access_diagnostics[0]
        assert diagnostic["statut"] == "non_retenu"
        assert "largeur_raccordement_m" not in diagnostic
        assert "raccordé" not in diagnostic["message"]
