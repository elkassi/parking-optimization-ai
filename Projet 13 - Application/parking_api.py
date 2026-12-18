from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import ValidationError

from parking.cad import MAX_FILE_BYTES, load_plan
from parking.exports import dxf_export, pdf_export, result_data, results_zip
from parking.models import PlanError, Settings
from parking.optimize import analyse


app = FastAPI(title="Projet 13 - Implantation de parking", version="2.0.0")
DEMO = Path(__file__).resolve().parent / "exemples" / "01_plan_test_m.dxf"


def evaluate(file: UploadFile, parameters: str):
    try:
        settings = Settings.model_validate_json(parameters)
        return analyse(load_plan(file.filename or "", file.file.read(MAX_FILE_BYTES + 1), settings), settings)
    except (PlanError, ValidationError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/sante")
def health():
    return {"status": "ok"}


@app.get("/demo")
def demonstration():
    settings = Settings()
    return result_data(analyse(load_plan(DEMO.name, DEMO.read_bytes(), settings), settings))


@app.post("/analyser")
def analyse_upload(fichier: UploadFile = File(...), parametres: str = Form("{}")):
    return result_data(evaluate(fichier, parametres))


@app.post("/exporter/{format}")
def export_upload(
    format: Literal["dxf", "pdf", "zip"],
    fichier: UploadFile = File(...),
    parametres: str = Form("{}"),
    variante: int = Form(1, ge=1, le=4),
):
    result = evaluate(fichier, parametres)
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
