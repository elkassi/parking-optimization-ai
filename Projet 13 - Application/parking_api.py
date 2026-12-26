from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from parking.api_access import ApiAccess, include_api
from parking.cad import MAX_FILE_BYTES, load_plan
from parking.exports import dxf_export, pdf_export, result_data, results_zip
from parking.history import HistoryError, get_analysis, list_analyses, save_analysis
from parking.models import PlanError, Settings
from parking.optimize import analyse


app = FastAPI(title="Projet 13 - Implantation de parking", version="3.0.0-dev")
router = APIRouter()
DEMO = Path(__file__).resolve().parent / "exemples" / "01_plan_test_m.dxf"


@app.exception_handler(HistoryError)
async def history_error(request: Request, error: HistoryError):
    return JSONResponse(status_code=503, content={"detail": str(error)})


def evaluate(file: UploadFile, parameters: str):
    try:
        settings = Settings.model_validate_json(parameters)
        contents = file.file.read(MAX_FILE_BYTES + 1)
        plan = load_plan(file.filename or "", contents, settings)
        return analyse(plan, settings), contents
    except (PlanError, ValidationError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def health():
    return {"status": "ok"}


@router.get("/demo")
def demonstration():
    settings = Settings()
    return result_data(analyse(load_plan(DEMO.name, DEMO.read_bytes(), settings), settings))


@router.post("/analyser")
def analyse_upload(fichier: UploadFile = File(...), parametres: str = Form("{}")):
    """Calculer puis enregistrer une étude. Le suivi MLflow reste facultatif.

    Conserver analyse_id pour la relecture. generation_id identifie le calcul.
    version_dvc et run_id peuvent être nuls. suivi_mlflow décrit l'état de la liaison.
    Une panne de suivi après la sauvegarde ne nécessite pas de renvoyer le dessin.
    """
    result, contents = evaluate(fichier, parametres)
    return save_analysis(result, contents)


@router.get("/analyses")
def history(limite: int = Query(20, ge=1, le=100), decalage: int = Query(0, ge=0, le=2**63 - 1)):
    """Lister les études avec leurs références DVC et MLflow, de la plus récente à la plus ancienne."""
    return list_analyses(limite, decalage)


@router.get("/analyses/{analyse_id}")
def saved_analysis(analyse_id: str):
    """Relire une étude enregistrée, sans recalcul."""
    data = get_analysis(analyse_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Analyse introuvable.")
    return data


@router.post("/exporter/{format}")
def export_upload(
    format: Literal["dxf", "pdf", "zip"],
    fichier: UploadFile = File(...),
    parametres: str = Form("{}"),
    variante: int = Form(1, ge=1, le=4),
):
    result, _ = evaluate(fichier, parametres)
    if not result.layouts:
        raise HTTPException(status_code=422, detail="Aucune variante valide à exporter.")
    if format == "dxf":
        if variante > len(result.layouts):
            raise HTTPException(status_code=404, detail="Cette variante est indisponible.")
        layout = result.layouts[variante - 1]
        data, mime, name = dxf_export(result, layout), "application/dxf", f"{layout.id}.dxf"
    elif format == "pdf":
        data, mime, name = pdf_export(result), "application/pdf", "projet-13.pdf"
    else:
        data, mime, name = results_zip(result), "application/zip", "projet-13.zip"
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def install_api(server: FastAPI):
    server.add_middleware(ApiAccess)
    server.add_api_route("/sante", health, methods=["GET"], include_in_schema=False)
    server.add_api_route("/api/v1/sante", health, methods=["GET"])
    include_api(server, router, "", "/api/v1")


install_api(app)
