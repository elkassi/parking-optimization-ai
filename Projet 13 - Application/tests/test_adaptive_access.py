"""Tests des accès véhicules adaptatifs, zones de manœuvre, monte-voitures et cas Mghogha."""

from collections import OrderedDict
from io import BytesIO, StringIO
import json
from zipfile import ZipFile

import ezdxf
from fastapi.testclient import TestClient
from pypdf import PdfReader
import pytest
from shapely.geometry import LineString, box, shape
from shapely.ops import unary_union

from parking.adaptive_access import MIN_CONNECTOR_WIDTH, MIN_TURN_RADIUS, classify_elevators
from parking.cad import physical_obstacles
from parking.exports import dxf_export, pdf_export, result_data, results_zip
from parking.models import Feature, Plan, Settings
from parking.optimize import AREA_EPS, LENGTH_EPS, analyse
import studio_api as studio


def _synthetic_plan(
    *,
    gate_width: float = 3.80,
    obstacles: tuple[Feature, ...] = (),
    boundary=None,
    gate_geom=None,
) -> Plan:
    footprint = boundary if boundary is not None else box(0, 0, 36, 22)
    cy = 11.0
    gate = Feature(
        "V1",
        "ACCES_VEHICULE",
        "acces_vehicule",
        gate_geom or LineString([(0, cy - gate_width / 2), (0, cy + gate_width / 2)]),
    )
    ped = Feature("P1", "ACCES_PIETON", "acces_pieton", LineString([(30, 22), (32, 22)]))
    return Plan("synthetique_acces.dxf", "m", footprint, (gate, ped, *obstacles), {}, ())


def test_narrow_threshold_succeeds_only_in_adaptive_mode():
    plan = _synthetic_plan(gate_width=3.80)
    classic = analyse(plan, Settings(aisle_width=6.0, min_pmr=2, adaptive_access=False))
    assert not classic.layouts
    assert any("3.80 m" in n and "6.00 m" in n for n in classic.notes)

    adaptive = analyse(plan, Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True))
    assert len(adaptive.layouts) == 4
    obs = physical_obstacles(plan)
    for layout in adaptive.layouts:
        assert layout.pmr >= 2
        assert len(layout.road.accesses) == 1
        acc = layout.road.accesses[0]
        assert acc.portal_width == pytest.approx(3.80, abs=0.02)
        assert MIN_CONNECTOR_WIDTH <= acc.connector_width <= 3.80 + LENGTH_EPS
        assert acc.aisle_width == pytest.approx(6.00)
        assert acc.manoeuvre_area.area >= 6.0 * 1.5
        assert plan.boundary.buffer(LENGTH_EPS).covers(acc.connector_area)
        assert plan.boundary.buffer(LENGTH_EPS).covers(acc.manoeuvre_area)
        for sp in layout.spaces:
            assert sp.shape.intersection(acc.connector_area).area <= AREA_EPS
            assert sp.shape.intersection(acc.manoeuvre_area).area <= AREA_EPS
            assert sp.shape.intersection(layout.road.area).area <= AREA_EPS
            if not obs.is_empty:
                assert sp.shape.distance(obs) >= adaptive.settings.clearance - LENGTH_EPS
        taken = unary_union([*(s.shape for s in layout.spaces), layout.road.area, layout.walkway])
        assert taken.intersection(adaptive.usable).area + layout.residual.area == pytest.approx(
            adaptive.usable.area, abs=1e-3
        )


def test_pillar_blocking_transition_reroutes_or_refuses():
    # 1) Poteau sur l'axe droit à 6 m du seuil : bloque le raccordement rectiligne mais autorise un contournement R >= 5 m
    bypassable_post = Feature("C1", "POTEAU", "poteau", box(6.0, 10.5, 7.0, 11.5))
    rerouted = analyse(
        _synthetic_plan(gate_width=3.80, obstacles=(bypassable_post,)),
        Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True, variants=1),
    )
    assert rerouted.layouts
    layout = rerouted.layouts[0]
    assert layout.road.area.intersection(bypassable_post.geometry).area <= AREA_EPS
    assert layout.road.accesses[0].mode == "virage"

    # 2) Poteau collé derrière le seuil (2,4 m) + barrage : aucun braquage R >= 5 m ne passe -> refus motivé sans accès fictif
    close_post = Feature("C_CLOSE", "POTEAU", "poteau", box(2.4, 9.8, 3.4, 12.2))
    blocked = analyse(
        _synthetic_plan(gate_width=3.80, obstacles=(close_post,)),
        Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True),
    )
    assert not blocked.layouts
    assert blocked.access_diagnostics
    assert blocked.access_diagnostics[0]["statut"] in ("transition_bloquee", "virage_sans_degagement")
    assert any("bloqué" in n or "Dégagement insuffisant" in n for n in blocked.notes)


def test_threshold_too_narrow_for_vehicle_is_rejected():
    plan = _synthetic_plan(gate_width=2.10)
    result = analyse(plan, Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True))
    assert not result.layouts
    assert result.access_diagnostics[0]["statut"] == "seuil_trop_etroit"
    assert any("2.10 m" in n and f"{MIN_CONNECTOR_WIDTH:.2f} m" in n for n in result.notes)


def test_turn_without_swept_clearance_is_rejected_then_accepted_when_widened():
    # Couloir d'entrée nord-ouest orienté vers le sud, forcé de tourner à 90° vers l'est.
    # Avec un goulot de 2,70 m au coude, un rectangle droit de 2,50 m passerait, mais la surface
    # balayée en virage (rayon >= 5,00 m + surlargeur avant) est bloquée.
    gate = LineString([(1.0, 22.0), (4.6, 22.0)])
    tight_throat = (
        Feature("M1", "MUR", "mur", box(4.7, 3.0, 5.2, 22.0)),
        Feature("M2", "MUR", "mur", box(0.0, 0.0, 14.0, 0.3)),
    )
    tight_plan = _synthetic_plan(gate_geom=gate, obstacles=tight_throat)
    refused = analyse(tight_plan, Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True, variants=1))
    assert not refused.layouts
    assert refused.access_diagnostics[0]["statut"] in ("virage_sans_degagement", "transition_bloquee")

    # En reculant la cloison intérieure pour dégager le rayon de braquage de 5 m, le virage devient valide.
    clear_throat = (Feature("M1", "MUR", "mur", box(9.5, 13.5, 10.0, 22.0)),)
    clear_plan = _synthetic_plan(gate_geom=gate, obstacles=clear_throat)
    accepted = analyse(clear_plan, Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True, variants=1))
    assert accepted.layouts
    acc = accepted.layouts[0].road.accesses[0]
    assert acc.mode == "virage"
    assert acc.turn_radius is not None and acc.turn_radius >= MIN_TURN_RADIUS


def test_car_lift_is_distinguished_from_pedestrian_elevator():
    # Ascenseur piéton intérieur éloigné du seuil véhicule : n'empêche pas le calcul adaptatif
    ped_lift = Feature("E_PIET", "ASCENSEUR", "ascenseur", box(32.0, 1.0, 34.0, 3.0))
    plan_ped = _synthetic_plan(gate_width=3.80, obstacles=(ped_lift,))
    assert classify_elevators(plan_ped) == {"E_PIET": "ascenseur_pieton"}
    ok = analyse(plan_ped, Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True, variants=1))
    assert ok.layouts
    assert not any("Étude spécifique requise" in n for n in ok.notes)

    # Monte-voitures accolé au seuil (même avec largeur 2,80 m >= 2,50 m) : pas de passage déduit de la seule largeur
    footprint = box(6.0, 0.0, 38.0, 22.0)
    lift_shaft = Feature("E_AUTO", "ASCENSEUR", "ascenseur", box(0.0, 8.5, 5.95, 13.5))
    lift_gate = LineString([(6.0, 9.6), (6.0, 12.4)])  # 2,80 m
    plan_lift = _synthetic_plan(boundary=footprint, gate_geom=lift_gate, obstacles=(lift_shaft,))
    assert classify_elevators(plan_lift) == {"E_AUTO": "monte_voitures"}
    refused = analyse(plan_lift, Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True))
    assert not refused.layouts
    assert refused.access_diagnostics[0]["etude_specifique_requise"] is True
    assert any("Étude spécifique requise" in n for n in refused.notes)


def test_timeout_is_distinguished_from_invalid_geometry(monkeypatch):
    from parking import optimize

    monkeypatch.setattr(optimize, "_solve", lambda *a, **kw: (None, "UNKNOWN"))
    plan = _synthetic_plan(gate_width=3.80)
    res = analyse(plan, Settings(aisle_width=6.0, min_pmr=2, adaptive_access=True, variants=1))
    assert not res.layouts
    assert all(t["statut"] == "Délai atteint" for t in res.trials)
    assert any("délai" in n.lower() and "non une géométrie invalide" in n.lower() for n in res.notes)


def test_mghogha_plans_classic_vs_adaptive_and_exports(monkeypatch):
    monkeypatch.setattr(studio, "_cache", OrderedDict())
    with TestClient(studio.app, client=("127.0.0.1", 50000)) as client:
        # 1) Mghogha 05 · Rampe (seuil estimé 4,70 m, allée 6,00 m)
        classic_rampe = client.post(
            "/studio-api/solve",
            data={"plan_id": "rampe", "parametres": '{"aisle_width":6,"adaptive_access":false}'},
        ).json()
        assert classic_rampe["variantes"] == []

        adapt_rampe = client.post(
            "/studio-api/solve",
            data={"plan_id": "rampe", "parametres": '{"aisle_width":6,"adaptive_access":true}'},
        )
        assert adapt_rampe.status_code == 200
        rampe_data = adapt_rampe.json()
        assert len(rampe_data["variantes"]) == 4
        assert rampe_data["hypotheses_acces"]["largeur_minimale_raccordement_m"] == MIN_CONNECTOR_WIDTH
        acc0 = rampe_data["variantes"][0]["acces_adaptatifs"][0]
        assert acc0["largeur_seuil_m"] == pytest.approx(4.70, abs=0.02)
        assert acc0["largeur_raccordement_m"] < 6.0
        assert acc0["largeur_allee_m"] == 6.0
        assert acc0["seuil"]["type"] == "LineString"
        assert acc0["chemin_raccordement"]["type"] in ("Polygon", "MultiPolygon")
        assert acc0["zone_manoeuvre"]["type"] in ("Polygon", "MultiPolygon")

        # Vérifier DXF, PDF, ZIP et sauvegarde/relecture SQLite
        token = rampe_data["token"]
        dxf_raw = client.get(f"/studio-api/export/{token}/dxf?profiles=A").content
        doc = ezdxf.read(StringIO(dxf_raw.decode("utf-8")))
        assert not doc.audit().errors
        for layer in ("R_SEUIL", "R_RACCORDEMENT", "R_MANOEUVRE", "R_AXE_RACCORDEMENT"):
            assert layer in doc.layers
            assert len(doc.modelspace().query(f'*[layer=="{layer}"]')) >= 1

        zip_raw = client.get(f"/studio-api/export/{token}/zip?profiles=A,C").content
        with ZipFile(BytesIO(zip_raw)) as zf:
            pdf = PdfReader(BytesIO(zf.read("Resultat attendu - Projet 13.pdf")))
            assert len(pdf.pages) == 3
            exported_json = json.loads(zf.read("indicateurs.json"))
            assert exported_json["parametres"]["adaptive_access"] is True
            assert len(exported_json["variantes"][0]["acces_adaptatifs"]) == 1

        saved = client.post(f"/studio-api/save/{token}").json()
        reopened = client.get(f"/analyses/{saved['analyse_id']}").json()
        assert reopened["parametres"]["adaptive_access"] is True
        assert reopened["variantes"][0]["acces_adaptatifs"] == rampe_data["variantes"][0]["acces_adaptatifs"]

        # Compatibilité ascendante : une ancienne étude SQLite sans clé adaptive_access reste lisible
        legacy_params = {k: v for k, v in reopened["parametres"].items() if k != "adaptive_access"}
        parsed_legacy = Settings.model_validate(legacy_params)
        assert parsed_legacy.adaptive_access is False

        # 2) Mghogha 02 · Monte-voitures (seuil estimé 2,37 m + gaine ascenseur non documentée)
        for flag in ("false", "true"):
            monte = client.post(
                "/studio-api/solve",
                data={"plan_id": "monte", "parametres": f'{{"aisle_width":6,"adaptive_access":{flag}}}'},
            ).json()
            assert monte["variantes"] == []
            assert monte["plan"]["emprise"]["type"] == "Polygon"
            assert monte["features"]
            if flag == "true":
                assert monte["diagnostics_acces"][0]["etude_specifique_requise"] is True
                assert any("Étude spécifique requise" in obs for obs in monte["observations"])
