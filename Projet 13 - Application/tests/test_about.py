from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

from fastapi.testclient import TestClient
from pypdf import PdfReader

import studio_api
from parking import model_info
from parking.model_info import VERSION, inspect_classifier_binary, read_model_limits

SAMPLE_MODEL_CARD = {
    "version": "1.0.0",
    "date": "2026-12-26T14:02:01",
    "algorithme": "RandomForestClassifier",
    "parametres": {"n_estimators": 100, "random_state": 42},
    "classes": ["mur", "poteau", "porte", "escalier", "autre"],
    "donnees": {
        "sha256": "a13eea37b280892ea48181bfdc90067e807c5d98925d499a5da27700c2c7042e",
        "nb_entrainement": 450,
        "nb_test": 150,
        "graine": 42,
    },
    "metriques": {
        "global": {"precision": 1.0, "rappel": 1.0, "f1": 1.0},
        "par_classe": {
            "mur": {"precision": 1.0, "rappel": 1.0, "f1": 1.0},
            "poteau": {"precision": 1.0, "rappel": 1.0, "f1": 1.0},
            "porte": {"precision": 1.0, "rappel": 1.0, "f1": 1.0},
            "escalier": {"precision": 1.0, "rappel": 1.0, "f1": 1.0},
            "autre": {"precision": 1.0, "rappel": 1.0, "f1": 1.0},
        },
    },
    "sha256_modele": "2752691178d10be902305fecc9851c20ca20e81d487be427c6b28d065dd3b3db",
}


def test_about_avec_et_sans_fiche(monkeypatch):
    client = TestClient(studio_api.app, client=("127.0.0.1", 50000))
    monkeypatch.setattr(studio_api, "read_model_info", lambda: None)
    assert client.get("/studio-api/about").json() == {"version": VERSION, "fiche": None, "erreur": None}
    monkeypatch.setattr(studio_api, "read_model_info", lambda: {"version": "1.0.0"})
    assert client.get("/studio-api/about").json()["fiche"]["version"] == "1.0.0"


def test_model_card_etats_binaire_et_limites(monkeypatch, tmp_path):
    client = TestClient(studio_api.app, client=("127.0.0.1", 50000))

    # 1. Sans fiche ni binaire : modèle non disponible
    monkeypatch.setattr(studio_api, "read_model_info", lambda: None)
    monkeypatch.setattr(studio_api, "read_model_limits", lambda: None)
    monkeypatch.setattr(
        studio_api,
        "inspect_classifier_binary",
        lambda fiche: inspect_classifier_binary(fiche, tmp_path / "absent.joblib"),
    )
    without_card = client.get("/studio-api/model-card").json()
    assert without_card["version_application"] == VERSION
    assert without_card["fiche"] is None
    assert without_card["classifieur"]["disponible"] is False
    assert without_card["classifieur"]["etat"] == "non_disponible"
    assert without_card["limites_documentees"] is None

    # 2. Fiche valide présente mais binaire absent : la fiche ne prouve pas que le modèle est chargé
    monkeypatch.setattr(studio_api, "read_model_info", lambda: SAMPLE_MODEL_CARD)
    card_only = client.get("/studio-api/model-card").json()
    assert card_only["fiche"]["metriques"]["global"]["f1"] == 1.0
    assert "mur" in card_only["fiche"]["metriques"]["par_classe"]
    assert card_only["classifieur"]["disponible"] is False
    assert "synthétiques" in card_only["avertissement_synthetique"]

    # 3. Binaire présent mais empreinte SHA-256 erronée -> rejeté (empreinte_invalide)
    fake_bin = tmp_path / "shape_classifier.joblib"
    fake_bin.write_bytes(b"corrupted-binary")
    bad_status = inspect_classifier_binary(SAMPLE_MODEL_CARD, fake_bin)
    assert bad_status["disponible"] is False
    assert bad_status["etat"] == "empreinte_invalide"
    assert bad_status["empreinte_verifiee"] is False

    # 4. Binaire conforme à sha256_modele + limites extraites de docs/modele.md
    valid_bytes = b"verified-model-payload"
    matching_card = {**SAMPLE_MODEL_CARD, "sha256_modele": sha256(valid_bytes).hexdigest()}
    fake_bin.write_bytes(valid_bytes)
    doc_file = tmp_path / "modele.md"
    doc_file.write_text(
        "# Modèle\n\n## Limites connues\n- Données synthétiques uniquement.\n- Validation pro requise.\n",
        encoding="utf-8",
    )
    limits = read_model_limits(doc_file)
    assert limits == ["Données synthétiques uniquement.", "Validation pro requise."]
    good_status = inspect_classifier_binary(matching_card, fake_bin)
    assert good_status["empreinte_verifiee"] is True
    assert good_status["binaire_present"] is True

    # 5. Fiche JSON corrompue -> erreur propre sans HTTP 500
    def broken():
        raise ValueError("Fiche du modèle illisible.")

    monkeypatch.setattr(studio_api, "read_model_info", broken)
    err_resp = client.get("/studio-api/model-card")
    assert err_resp.status_code == 200
    assert err_resp.json()["erreur"] == "Fiche du modèle illisible."


def test_export_zip_selection_a_et_c_garage():
    """Vérifie la cohérence ZIP/PDF/DXF/JSON lors de l'export sélectif des profils A et C sur Garage annoté."""
    client = TestClient(studio_api.app, client=("127.0.0.1", 50000))
    sample = client.get("/studio-api/sample/garage").json()
    assert sample["variantes"][0]["diagnostic_surface_libre_m2"]

    resp = client.get(f"/studio-api/export/{sample['token']}/zip?profiles=A,C")
    assert resp.status_code == 200
    with ZipFile(BytesIO(resp.content)) as archive:
        names = set(archive.namelist())
        assert names == {
            "Resultat attendu - Projet 13.pdf",
            "indicateurs.json",
            "variante-01.dxf",
            "variante-03.dxf",
        }
        exported = json.loads(archive.read("indicateurs.json"))
        assert [v["profil"] for v in exported["variantes"]] == ["A", "C"]
        pdf = PdfReader(BytesIO(archive.read("Resultat attendu - Projet 13.pdf")))
        assert len(pdf.pages) == 3
