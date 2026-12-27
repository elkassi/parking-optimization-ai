"""Contrôle de la maquette A4 de Parkform. Dépendance facultative : PyMuPDF."""
import re
from hashlib import sha256
import sys
from pathlib import Path

try:
    import pymupdf
except ImportError:
    sys.exit("Installer le contrôle facultatif avec python -m pip install PyMuPDF.")

ROOT = Path(__file__).resolve().parent
MM = 72 / 25.4


def inspect(pdf):
    alerts = []
    for source in sorted((ROOT / "diagrammes").glob("*.puml")):
        exported = source.parent / "pdf" / (source.stem + ".pdf")
        if not exported.is_file():
            alerts.append(f"Rendu manquant pour {source.name}.")
            continue
        with pymupdf.open(exported) as figure:
            if figure.metadata.get("subject") != sha256(source.read_bytes()).hexdigest():
                alerts.append(f"Rendu à régénérer pour {source.name}.")
    with pymupdf.open(pdf) as pages:
        print(f"{len(pages)} pages, contrôle hors couverture, en-têtes et pieds de page.")
        for index, page in enumerate(pages):
            if not index:
                continue
            width, height = page.rect.width, page.rect.height
            bottom = height - 34 * MM
            # Les blocs contiennent les lignes et les images. Compter aussi les tracés TikZ.
            boxes = [pymupdf.Rect(k[:4]) for k in page.get_text("blocks")]
            boxes.extend(k["rect"] for k in page.get_drawings())
            boxes.extend(pymupdf.Rect(k["bbox"]) for k in page.get_image_info())
            body = [b for b in boxes if 24 * MM < b.y0 < bottom + 3]
            if not body:
                alerts.append(f"Page PDF {index + 1} sans contenu dans le corps.")
                continue
            margin = (bottom - max(b.y1 for b in body)) / MM
            if margin > 30:
                alerts.append(f"Page PDF {index + 1}, {margin:.0f} mm libres avant la marge basse.")
            if margin < -3:
                alerts.append(f"Page PDF {index + 1}, vérifier la limite basse.")
            if any(b.x0 < 28 * MM or b.x1 > width - 28 * MM for b in body):
                alerts.append(f"Page PDF {index + 1}, vérifier les marges latérales.")
            if "??" in page.get_text():
                alerts.append(f"Page PDF {index + 1}, renvoi à vérifier.")
    log = pdf.with_suffix(".log")
    if log.exists():
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            if re.search(r"Overfull \\[hv]box|undefined references|multiply defined|Label\(s\) may have changed", line):
                alerts.append(line)
    return alerts


if __name__ == "__main__":
    findings = inspect(ROOT / "main.pdf")
    if findings:
        print("\n".join(findings))
        sys.exit(1)
    print("Aucune alerte automatique. Relire également les figures et les légendes à l'écran.")
