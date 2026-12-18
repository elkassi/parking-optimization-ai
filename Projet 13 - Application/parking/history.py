"""Historique local partagé par FastAPI et Streamlit, sans conserver le fichier CAO brut."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from .exports import result_data
from .models import Analysis


DEFAULT_DB = Path(__file__).resolve().parents[1] / ".runtime" / "parking.sqlite3"


class HistoryError(RuntimeError):
    """La base ne peut pas être utilisée."""


def database_path() -> Path:
    return Path(os.environ.get("PARKING_DB_PATH") or DEFAULT_DB).expanduser()


@contextmanager
def _connection():
    """Une connexion par opération. La sortie du bloc valide ou annule les écritures."""
    path = database_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
            elif version != 1:
                raise HistoryError("Version de la base de données incompatible.")
            with db:
                yield db
    except (OSError, sqlite3.Error) as error:
        raise HistoryError("Historique indisponible. Vérifiez le fichier SQLite et ses droits d’accès.") from error


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _record_plan(db: sqlite3.Connection, digest: str, name: str) -> None:
    db.execute(
        """INSERT INTO plans (sha256, premier_fichier, enregistre_le) VALUES (?, ?, ?)
           ON CONFLICT(sha256) DO NOTHING""", (digest, name, _now()),
    )


def register_dataset(version: str, plans: list[dict]) -> None:
    """Sélectionner la version vérifiée, sans modifier les études passées."""
    with _connection() as db:
        # Un retour à une version antérieure doit aussi s’appliquer aux calculs suivants.
        updated = db.execute("UPDATE jeux SET importe_le = ? WHERE version_dvc = ?", (_now(), version))
        if updated.rowcount:
            return
        db.execute("INSERT INTO jeux (version_dvc, importe_le) VALUES (?, ?)", (version, _now()))
        for plan in plans:
            _record_plan(db, plan["sha256"], plan["fichier"])
            db.execute(
                """INSERT INTO jeu_plans
                   (version_dvc, plan_sha256, fichier, unite_source, largeur_m, hauteur_m)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (version, plan["sha256"], plan["fichier"], plan["unite_source"],
                 plan["largeur_m"], plan["hauteur_m"]),
            )


def save_analysis(analysis: Analysis, contents: bytes) -> dict:
    """Enregistrer une exécution et ses variantes dans une seule transaction."""
    data = result_data(analysis)
    digest = sha256(contents).hexdigest()
    analysis_id = uuid4().hex
    common = {k: v for k, v in data.items() if k not in ("parametres", "variantes")}
    with _connection() as db:
        _record_plan(db, digest, analysis.plan.name)
        match = db.execute(
            """SELECT version_dvc FROM jeu_plans JOIN jeux USING (version_dvc)
               WHERE plan_sha256 = ? ORDER BY importe_le DESC, jeux.rowid DESC LIMIT 1""", (digest,)
        ).fetchone()
        version = match["version_dvc"] if match else None
        created = _now()
        db.execute(
            """INSERT INTO analyses
               (analyse_id, cree_le, plan_sha256, version_dvc, fichier, parametres_json, resultat_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (analysis_id, created, digest, version, analysis.plan.name, _json(data["parametres"]), _json(common)),
        )
        for position, variant in enumerate(data["variantes"]):
            metrics = variant["indicateurs"]
            detail = {k: v for k, v in variant.items() if k != "indicateurs"}
            db.execute(
                """INSERT INTO variantes
                   (analyse_id, position, profil, total, pmr, indicateurs_json, detail_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (analysis_id, position, variant["profil"], metrics["total"], metrics["pmr"],
                 _json(metrics), _json(detail)),
            )
    return dict(data, analyse_id=analysis_id, cree_le=created, plan_sha256=digest, version_dvc=version)


def get_analysis(analysis_id: str) -> dict | None:
    """Relire le résultat exact, sans lancer le solveur ni rouvrir le dessin."""
    with _connection() as db:
        row = db.execute("SELECT * FROM analyses WHERE analyse_id = ?", (analysis_id,)).fetchone()
        if row is None:
            return None
        data = json.loads(row["resultat_json"])
        data.update({key: row[key] for key in ("analyse_id", "cree_le", "plan_sha256", "version_dvc")})
        data["parametres"] = json.loads(row["parametres_json"])
        variants = db.execute(
            "SELECT detail_json, indicateurs_json FROM variantes WHERE analyse_id = ? ORDER BY position",
            (analysis_id,),
        )
        data["variantes"] = [
            dict(json.loads(v["detail_json"]), indicateurs=json.loads(v["indicateurs_json"])) for v in variants
        ]
        return data


def list_analyses(limit: int = 20, offset: int = 0) -> list[dict]:
    """Lister les dernières études sans charger les géométries."""
    with _connection() as db:
        rows = db.execute(
            """WITH page AS (
                   SELECT analyse_id, cree_le, fichier, plan_sha256, version_dvc, rowid AS ordre
                   FROM analyses ORDER BY cree_le DESC, rowid DESC LIMIT ? OFFSET ?
               )
               SELECT p.analyse_id, p.cree_le, p.fichier, p.plan_sha256, p.version_dvc,
                      COUNT(v.position) AS nb_variantes, COALESCE(MAX(v.total), 0) AS meilleure_capacite
               FROM page p LEFT JOIN variantes v ON p.analyse_id = v.analyse_id
               GROUP BY p.analyse_id ORDER BY p.cree_le DESC, p.ordre DESC""",
            (limit, offset),
        )
        return [dict(row) for row in rows]
