"""Interface locale du studio, servie par un seul processus Uvicorn."""

from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock
from typing import Literal

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from shapely.geometry import mapping

from parking import catalog, history, tracking_details
from parking.api_access import include_api
from parking.model_info import (
    PRESENCE_WARNING,
    SYNTHETIC_WARNING,
    VERSION,
    inspect_classifier_binary,
    read_model_info,
    read_model_limits,
)
from parking.assistant import parse_request
from parking.cad import MAX_FILE_BYTES, inspect_layers, load_plan, physical_obstacles
from parking.dvc_status import dataset_status
from parking.exports import dxf_export, pdf_export, result_data, results_zip
from parking.models import Analysis, PlanError, Settings
from parking.optimize import analyse
from parking.samples import MOROCCO
from parking.studio_benchmarks import archived_study_benchmarks, study_benchmarks
from parking.studio_catalog import router as catalog_router
from parking.suivi_application import EXPERIMENT, _disabled
from parking_api import history_error, install_api
from studio_snapshot import FILES as SNAPSHOTS

ROOT = Path(__file__).resolve().parent
STUDIO = ROOT / "studio"
EXAMPLES = ROOT / "exemples"
BASEMENTS = EXAMPLES / "maroc" / "mghogha"

app = FastAPI(title="Projet 13 · Studio")
install_api(app)
app.add_exception_handler(history.HistoryError, history_error)
app.mount("/studio", StaticFiles(directory=STUDIO), name="studio")
API = "/studio-api"
studio_router = APIRouter()


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STUDIO / "index.html", headers={"Cache-Control": "no-cache"})


@dataclass(frozen=True)
class Example:
    name: str
    path: Path
    group: str
    settings: Settings = Settings()


EXAMPLES_BY_ID = {
    "garage": Example("Garage annoté", EXAMPLES / "01_plan_test_m.dxf", "Démonstrations"),
    "vision": Example("Détection OpenCV", EXAMPLES / "plan_vision.dxf", "Démonstrations", Settings(vision=True)),
    "demo-3-sources": Example("Démo 3 sources", EXAMPLES / "demo" / "Demo-3-sources.dxf", "Démonstrations", Settings(vision=True)),
    "contour": Example("Contour enseignant", EXAMPLES / "terrain-exemple.dxf", "Plans de cours"),
    "terrain": Example("Terrain enseignant", EXAMPLES / "terrain-01.dwg", "Plans de cours", Settings(units="m")),
    **{key: Example(name, EXAMPLES / "maroc" / filename, "Maroc")
       for key, (name, filename, _, _) in zip(("t01", "t02", "t03", "agadir"), MOROCCO, strict=True)},
    "garage-cm": Example("Garage annoté · cm", EXAMPLES / "02_plan_test_cm.dxf", "Unités"),
    "garage-mm": Example("Garage annoté · mm", EXAMPLES / "03_plan_test_mm.dxf", "Unités"),
    "terrain02": Example("Terrain 02 · échelle estimée", EXAMPLES / "cours/terrain-02_hypothese_m.dxf", "Plans de cours"),
    "amenagement": Example(
        "Réaménagement · arbres conservés", EXAMPLES / "cours/parking_amenagement.dxf", "Plans de cours",
        Settings(units="m", layer_overrides={
            "5_ARBRES": "exclusion", "1_VOIRIE": "ignore", "2_PLACES_STANDARD": "ignore",
            "3_PLACES_PMR": "ignore", "4_PLACES_IRVE": "ignore",
        }),
    ),
    "oviedo": Example(
        "Oviedo · HUCA niveau −2 (estimé)", EXAMPLES / "oviedo/Oviedo_HUCA_N2_approximation.dxf",
        "Autres sous-sols",
    ),
    **{key.lower(): Example(f"{key} · {title}", EXAMPLES / "synthetiques" / f"{key}_{stem}.dxf",
                            "Plans synthétiques")
       for key, stem, title in (
           ("S01", "traversee", "Traversée"),
           ("S02", "aile_L", "Aile en L"),
           ("S03", "trapeze", "Trapèze"),
           ("S04", "cour_U", "Cour en U"),
           ("S05", "portails_decales", "Portails décalés"),
           ("S06", "t_decentre", "T décentré"),
       )},
    **{f"banc{n}": Example(f"Banc de {n} m", EXAMPLES / "synthetiques" / f"banc_{n}m.dxf",
                           "Essais de charge") for n in (142, 220)},
    "rampe": Example("Mghogha · Rampe (estimé)", BASEMENTS / "Tanger_Mghogha_05_rampe_estimation.dxf", "Sous-sols de Tanger"),
    "monte": Example("Mghogha · Monte-voitures (estimé)", BASEMENTS / "Tanger_Mghogha_02_monte_voitures_estimation.dxf", "Sous-sols de Tanger"),
}


@studio_router.get("/plans")
def plans():
    return [dict(id=key, name=entry.name, group=entry.group, filename=entry.path.name,
                 settings=entry.settings.model_dump(), precalcule=key in SNAPSHOTS)
            for key, entry in EXAMPLES_BY_ID.items() if entry.path.is_file()]


@dataclass
class Study:
    analysis: Analysis
    raw: bytes
    saved: dict | None = None
    lock: Lock = field(default_factory=Lock)


# Les plans restent privés au processus. La mémoire des fichiers bruts est bornée,
# y compris si plusieurs gros dessins sont importés successivement.
_cache: OrderedDict[str, Study] = OrderedDict()
_cache_lock = Lock()
MAX_STUDIES = 16
MAX_RAW_BYTES = 128 * 1024 * 1024


def _store(analysis, raw):
    token = token_urlsafe(24)
    with _cache_lock:
        _cache[token] = Study(analysis, raw)
        while len(_cache) > MAX_STUDIES or sum(len(s.raw) for s in _cache.values()) > MAX_RAW_BYTES:
            _cache.popitem(last=False)
    return token


def _study(token):
    with _cache_lock:
        if token not in _cache:
            raise HTTPException(404, "Cette étude a expiré. Générez à nouveau les variantes.")
        _cache.move_to_end(token)
        return _cache[token]


def _read_input(plan_id, fichier, parametres):
    if bool(plan_id) == (fichier is not None):
        raise HTTPException(422, "Sélectionnez un exemple ou importez un seul fichier.")
    defaults = Settings()
    if fichier is not None:
        name = Path((fichier.filename or "").replace("\\", "/")).name
        raw = fichier.file.read(MAX_FILE_BYTES + 1)
    else:
        sample = EXAMPLES_BY_ID.get(plan_id)
        if not sample or not sample.path.is_file():
            raise HTTPException(404, "Ce plan n’est pas disponible sur ce poste.")
        name, defaults = sample.path.name, sample.settings
        try:
            raw = sample.path.read_bytes()
        except OSError as exc:
            raise HTTPException(404, "Impossible de lire cet exemple.") from exc
    try:
        settings = Settings.model_validate_json(parametres)
        settings = defaults.model_copy(update=settings.model_dump(exclude_unset=True))
    except ValidationError as exc:
        raise HTTPException(422, "Paramètres incorrects. Vérifiez les angles, dimensions et quotas.") from exc
    return load_plan(name, raw, settings), raw, settings


@app.exception_handler(PlanError)
async def plan_error(request, exc):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@studio_router.post("/layers")
def upload_layers(fichier: UploadFile = File(...)):
    """Lire la liste des calques avant de demander une unité ou un contour fermé."""
    raw = fichier.file.read(MAX_FILE_BYTES + 1)
    return inspect_layers(fichier.filename or "", raw)


def _evaluate(analysis, raw):
    """La vérité terrain fournie ne concerne que le dessin de démonstration en mètres."""
    if not analysis.settings.vision or analysis.plan.source_units != "m":
        return None
    from evaluer_vision import (
        PLAN_PATH, SEUIL_IOU, charger_verite_terrain, evaluer_detections, predictions_opencv,
    )
    try:
        if raw != PLAN_PATH.read_bytes():
            return None
        metrics = evaluer_detections(predictions_opencv(analysis.plan), charger_verite_terrain())
        return dict(seuil_iou=SEUIL_IOU, total=metrics["total"])
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _payload(analysis, raw, plan_id):
    plan = analysis.plan
    digest = sha256(raw).hexdigest()
    version = None
    if history.database_path().is_file():
        try:
            with history._connection(readonly=True) as db:
                version = history._dataset_version(db, digest)
        except history.HistoryError:
            pass
    return dict(
        result_data(analysis),
        plan_id=plan_id or None,
        token=None,
        sha256=digest,
        features=[
            dict(
                id=f.id,
                layer=f.layer,
                kind=f.kind,
                inferred=f.inferred,
                source=getattr(f, "source", "non renseignée"),
                confidence=getattr(f, "confidence", None),
                geometry=mapping(f.geometry),
            )
            for f in plan.features
        ],
        layers=inspect_layers(plan.name, raw),
        evaluation=_evaluate(analysis, raw),
        tracking=dict(generation_id=None, run_id=None, suivi_mlflow="non_enregistre", version_dvc=version),
    )


def register_snapshot(analysis: Analysis, raw: bytes, plan_id: str | None) -> dict:
    """Préparer une étude exportable sans écrire d’historique ni de run."""
    payload = _payload(analysis, raw, plan_id)
    payload["token"] = _store(analysis, raw)
    return payload


@studio_router.get("/sample/{plan_id}")
def snapshot(plan_id: str, response: Response):
    if plan_id not in EXAMPLES_BY_ID:
        raise HTTPException(404, "Exemple inconnu.")
    from studio_snapshot import load_snapshot

    data = load_snapshot(plan_id)
    if data is None:
        raise HTTPException(404, "Aucun calcul de référence pour ce plan.")
    response.headers["Cache-Control"] = "no-store"
    return register_snapshot(*data, plan_id)


@studio_router.post("/preview")
def preview(plan_id: str | None = Form(None), fichier: UploadFile | None = File(None),
            parametres: str = Form("{}")):
    plan, raw, settings = _read_input(plan_id, fichier, parametres)
    usable = plan.boundary.buffer(-settings.clearance).difference(
        physical_obstacles(plan).buffer(settings.clearance))
    return _payload(Analysis(plan, settings, usable, (), 0.0, plan.warnings), raw, plan_id)


@studio_router.post("/solve")
def solve(plan_id: str | None = Form(None), fichier: UploadFile | None = File(None),
          parametres: str = Form("{}")):
    plan, raw, settings = _read_input(plan_id, fichier, parametres)
    return register_snapshot(analyse(plan, settings), raw, plan_id)


@studio_router.post("/save/{token}")
def save(token: str):
    study = _study(token)
    with study.lock:
        if study.saved is None:
            study.saved = history.save_analysis(study.analysis, study.raw)
        return study.saved


@studio_router.get("/export/{token}/{format}")
def export(token: str, format: Literal["pdf", "dxf", "zip", "json"], profiles: str | None = None):
    analysis = _study(token).analysis
    available = {layout.profile: layout for layout in analysis.layouts}
    choice = list(available) if profiles is None else [p.strip().upper() for p in profiles.split(",")]
    if not choice or len(set(choice)) != len(choice) or any(p not in available for p in choice):
        raise HTTPException(422, "Choisissez une ou plusieurs variantes disponibles et distinctes.")
    selected = tuple(available[code] for code in choice)
    filename = f"implantation-{'-'.join(choice)}.{format}"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"}
    if format == "dxf":
        if len(selected) != 1:
            raise HTTPException(422, "Sélectionnez une seule variante pour le DXF.")
        return Response(dxf_export(analysis, selected[0]), media_type="application/dxf", headers=headers)
    if format == "pdf":
        return Response(pdf_export(analysis, selected), media_type="application/pdf", headers=headers)
    if format == "zip":
        return Response(results_zip(analysis, selected), media_type="application/zip", headers=headers)
    return JSONResponse(result_data(analysis, selected), headers=headers)


class Command(BaseModel):
    text: str = Field(max_length=300)
    pmr: int = Field(default=2, ge=0, le=20)


@studio_router.post("/assistant")
def assistant(command: Command):
    request = parse_request(command.text, command.pmr)
    return dict(asdict(request), action=request.kind)


@studio_router.get("/about")
def about():
    """Version de l'application et fiche du modèle (sa présence ne prouve pas son usage)."""
    try:
        return {"version": VERSION, "fiche": read_model_info(), "erreur": None}
    except ValueError as error:
        return {"version": VERSION, "fiche": None, "erreur": str(error)}


@studio_router.get("/model-card")
def model_card():
    """État complet de l'application, de la fiche JSON, du binaire et des limites documentées."""
    try:
        fiche = read_model_info()
        erreur = None
    except ValueError as error:
        fiche = None
        erreur = str(error)
    return {
        "version_application": VERSION,
        "fiche": fiche,
        "erreur": erreur,
        "classifieur": inspect_classifier_binary(fiche),
        "limites_documentees": read_model_limits(),
        "avertissement_synthetique": SYNTHETIC_WARNING,
        "avertissement_presence": PRESENCE_WARNING,
    }


@studio_router.get("/data")
def data():
    """État local sans URI de connexion, chemin de base ou identifiants inventés."""
    versions, recent = [], []
    try:
        db = catalog.counts()
        if db["jeux"]:
            versions = [dict(v, plans=catalog.version_plans(v["version_dvc"]))
                        for v in catalog.list_versions(20, 0)]
        if db["analyses"]:
            recent = history.list_analyses(50)
        db["status"] = "disponible" if history.database_path().is_file() else "vide"
    except history.HistoryError:
        db = dict(status="indisponible", plans=None, jeux=None, analyses=None, variantes=None)
    status = "disponible" if find_spec("mlflow") else "indisponible"
    if _disabled():
        status = "désactivé"
    return dict(dvc=dataset_status(), versions=versions, sqlite=db, history=recent,
                mlflow=dict(status=status, experiment=EXPERIMENT))


@studio_router.get("/benchmarks/{token}")
def benchmarks(token: str, response: Response):
    """Mesures OR-Tools rattachées à l’étude côté serveur, sans chemin fourni par le client."""
    study = _study(token)
    response.headers["Cache-Control"] = "no-store"
    return study_benchmarks(study.analysis, study.raw)


@studio_router.get("/benchmarks/archive/{analyse_id}")
def archived_benchmarks(analyse_id: str, response: Response):
    """Mesures OR-Tools pour une étude réouverte depuis l’historique SQLite."""
    saved = history.get_analysis(analyse_id)
    if saved is None:
        raise HTTPException(404, "Analyse introuvable.")
    response.headers["Cache-Control"] = "no-store"
    return archived_study_benchmarks(saved)


@studio_router.get("/tracking/{analyse_id}")
def tracking_study(analyse_id: str):
    """Suivi d'une étude enregistrée, sans créer de run ni utiliser le dernier run global."""
    if not analyse_id.isalnum() or len(analyse_id) > 64:
        raise HTTPException(404, "Étude inconnue.")
    detail = tracking_details.details_etude(analyse_id)
    if detail is None:
        raise HTTPException(404, "Étude inconnue.")
    return detail


@studio_router.get("/tracking")
def tracking_summary():
    """Résumé des expériences p13-etudes et p13-modele-formes."""
    return tracking_details.resume_suivi()


studio_router.include_router(catalog_router)
include_api(app, studio_router, API, "/api/v1/studio")
