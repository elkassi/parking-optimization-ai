"""Générer les PDF vectoriels d'un seul auteur depuis les sources PlantUML locales."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
VERSION = "1.2025.4"
JAR = f"plantuml-{VERSION}.jar"
URL = f"https://repo.maven.apache.org/maven2/net/sourceforge/plantuml/plantuml/{VERSION}/{JAR}"
DIGEST = "1e7964277a6c3907c640af5d584364d42a2ec86aae7d608ea52d2f45fb281c13"
AUTHORS = ("aya", "haitham", "maissae", "noureddine", "sara")


def get_jar(install):
    cache = Path(os.getenv("LOCALAPPDATA", str(Path.home() / ".cache"))) / "Parkform" / "PlantUML"
    jar = cache / JAR
    if not jar.is_file() and install:
        print("Téléchargement du moteur PlantUML depuis Maven Central.")
        with urlopen(URL, timeout=90) as stream:
            data = stream.read()
        if sha256(data).hexdigest() != DIGEST:
            sys.exit("Téléchargement rejeté. Empreinte SHA-256 inattendue.")
        cache.mkdir(parents=True, exist_ok=True)
        jar.write_bytes(data)
    if not jar.is_file():
        sys.exit("PlantUML absent. Relancer avec --installer pour télécharger le moteur local.")
    if sha256(jar.read_bytes()).hexdigest() != DIGEST:
        sys.exit("Empreinte du moteur PlantUML inattendue. Génération interrompue.")
    return jar


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("auteur", choices=(*AUTHORS, "tous"))
    cli.add_argument("--installer", action="store_true", help="Télécharger le JAR manquant, puis générer.")
    args = cli.parse_args()
    if not shutil.which("java"):
        sys.exit("Java 17 ou 21 requis pour modifier les diagrammes.")
    try:
        import pymupdf
    except ImportError:
        sys.exit("Installer PyMuPDF avec python -m pip install PyMuPDF.")
    mask = "*.puml" if args.auteur == "tous" else args.auteur + "-*.puml"
    sources = sorted(ROOT.glob(mask))
    if not sources:
        sys.exit(f"Source absente pour {args.auteur}.")
    jar = get_jar(args.installer)
    with TemporaryDirectory(prefix="parkform-uml-") as temp:
        work = Path(temp)
        for src in sources:
            shutil.copyfile(src, work / src.name)
        cmd = ["java", "-Xmx256m", "-Djava.awt.headless=true", "-DPLANTUML_SECURITY_PROFILE=SECURE",
               "-jar", str(jar), "-charset", "UTF-8", "-failfast2", "-tsvg", "-nometadata"]
        subprocess.run(cmd + [src.name for src in sources], cwd=work, check=True, timeout=150)
        for src in sources:
            svg = work / (src.stem + ".svg")
            if not svg.is_file() or "Syntax Error" in svg.read_text(encoding="utf-8"):
                sys.exit(f"Diagramme invalide ou absent pour {src.name}.")
            with pymupdf.open(svg) as rendered:
                data = rendered.convert_to_pdf()
            with pymupdf.open("pdf", data) as pdf:
                if len(pdf) != 1 or pdf[0].rect.is_empty:
                    sys.exit(f"Rendu vide pour {src.name}.")
                pdf.set_metadata({"title": src.stem, "creator": f"PlantUML {VERSION}",
                                  "subject": sha256(src.read_bytes()).hexdigest()})
                pdf.save(work / (src.stem + ".pdf"), garbage=4, deflate=True, no_new_id=True)
        dest = ROOT / "pdf"
        dest.mkdir(exist_ok=True)
        for src in sources:
            name = src.stem + ".pdf"
            shutil.copyfile(work / name, dest / name)
            print(f"{src.name} -> pdf/{name}")


if __name__ == "__main__":
    main()
