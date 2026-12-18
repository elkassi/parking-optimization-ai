from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from parking.cad import load_plan
from parking.exports import results_zip
from parking.models import Settings
from parking.optimize import analyse


def main():
    root = Path(__file__).resolve().parent
    input_file = root / "exemples" / "01_plan_test_m.dxf"
    settings = Settings()
    result = analyse(load_plan(input_file.name, input_file.read_bytes(), settings), settings)
    if len(result.layouts) != settings.variants:
        raise SystemExit("Le jeu de démonstration doit produire quatre variantes.")
    output = root / "resultats"
    output.mkdir(exist_ok=True)
    bundle = results_zip(result)
    with ZipFile(BytesIO(bundle)) as archive:
        for filename in archive.namelist():
            (output / filename).write_bytes(archive.read(filename))
    (output / "Resultats - Projet 13.zip").write_bytes(bundle)
    for layout in result.layouts:
        print(layout.title, result.indicators(layout), layout.score_status)
    print(f"{len(result.layouts)} variantes calculées en {result.elapsed:.2f} s.")


if __name__ == "__main__":
    main()
