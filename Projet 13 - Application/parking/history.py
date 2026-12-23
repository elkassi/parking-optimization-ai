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
from .tracking import Generation, track


DEFAULT_DB = Path(__file__).resolve().parents[1] / ".runtime" / "parking.sqlite3"


class HistoryError(RuntimeError):
    """La base ne peut pas être utilisée."""


def database_path() -> Path:
    return Path(os.environ.get("PARKING_DB_PATH") or DEFAULT_DB).expanduser()


def _has_tracking(db: sqlite3.Connection) -> bool:
    query = "SELECT 1 FROM sqlite_master WHERE type='table' AND name='suivi_analyses'"
    return db.execute(query).fetchone() is not None


@contextmanager
def _connection(*, readonly: bool = False):
    """Une connexion par opération. La sortie du bloc valide ou annule les écritures."""
    path = database_path()
    try:
        if readonly:
            target = path.resolve().as_uri() + "?mode=ro"
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            target = path
        with closing(sqlite3.connect(target, timeout=5, uri=readonly)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1) or (readonly and version == 0):
                raise HistoryError("Version de la base de données incompatible.")
            if not readonly and (version == 0 or not _has_tracking(db)):
                db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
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
        db.execute(
            """INSERT INTO jeux (version_dvc, importe_le) VALUES (?, ?)
               ON CONFLICT(version_dvc) DO UPDATE SET importe_le = excluded.importe_le""",
            (version, _now()),
        )
        for plan in plans:
            _record_plan(db, plan["sha256"], plan["fichier"])
            db.execute(
                """INSERT INTO jeu_plans
                   (version_dvc, plan_sha256, fichier, unite_source, largeur_m, hauteur_m)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(version_dvc, plan_sha256) DO UPDATE SET
                       fichier = excluded.fichier, unite_source = excluded.unite_source,
                       largeur_m = excluded.largeur_m, hauteur_m = excluded.hauteur_m""",
                (version, plan["sha256"], plan["fichier"], plan["unite_source"],
                 plan["largeur_m"], plan["hauteur_m"]),
            )


def _dataset_version(db: sqlite3.Connection, digest: str) -> str | None:
    match = db.execute(
        """SELECT version_dvc FROM jeu_plans JOIN jeux USING (version_dvc)
           WHERE plan_sha256 = ? ORDER BY importe_le DESC, jeux.rowid DESC LIMIT 1""", (digest,)
    ).fetchone()
    return match["version_dvc"] if match else None


def start_generation(analysis: Analysis, contents: bytes) -> Generation:
    """Hors du cache Streamlit, une fois par calcul accepté. Ne crée pas de base."""
    digest = sha256(contents).hexdigest()
    version = None
    try:
        if database_path().is_file():
            with _connection(readonly=True) as db:
                version = _dataset_version(db, digest)
    except HistoryError:
        # La génération reste disponible même si la base ne peut pas être lue.
        pass
    return track(analysis, Generation.new(digest, version))


def save_analysis(analysis: Analysis, contents: bytes, *, generation: Generation | None = None) -> dict:
    """Enregistrer une exécution et ses variantes dans une seule transaction."""
    data = result_data(analysis)
    digest = sha256(contents).hexdigest()
    analysis_id = uuid4().hex
    common = {k: v for k, v in data.items() if k not in ("parametres", "variantes")}
    if generation and generation.plan_sha256 != digest:
        raise HistoryError("Le dessin ne correspond pas au calcul à enregistrer.")
    with _connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if generation:
            existing = db.execute("SELECT analyse_id FROM suivi_analyses WHERE generation_id = ?",
                                  (generation.generation_id,)).fetchone()
            if existing:
                return _read_analysis(db, existing["analyse_id"])
        else:
            # FastAPI calcule et enregistre en une seule opération.
            generation = Generation.new(digest, _dataset_version(db, digest))
        version = generation.version_dvc
        _record_plan(db, digest, analysis.plan.name)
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
        pending = generation.suivi_mlflow in ("en_attente", "genere")
        status = "en_attente" if pending else generation.suivi_mlflow
        db.execute(
            "INSERT INTO suivi_analyses (analyse_id, generation_id, run_id, suivi_mlflow) VALUES (?, ?, ?, ?)",
            (analysis_id, generation.generation_id, generation.run_id, status),
        )

    # SQLite a validé et fermé la transaction. Une panne du suivi ne remet pas en cause l'étude.
    run_id = generation.run_id
    if pending:
        tracked = track(analysis, generation, analysis_id)
        try:
            with _connection() as db:
                db.execute("UPDATE suivi_analyses SET run_id = ?, suivi_mlflow = ? WHERE analyse_id = ?",
                           (tracked.run_id, tracked.suivi_mlflow, analysis_id))
            run_id, status = tracked.run_id, tracked.suivi_mlflow
        except HistoryError:
            # La ligne initiale reste « en_attente ». Ne jamais demander une deuxième sauvegarde.
            status = "en_attente"
    return dict(data, analyse_id=analysis_id, cree_le=created, plan_sha256=digest, version_dvc=version,
                generation_id=generation.generation_id, run_id=run_id, suivi_mlflow=status)


def _add_tracking(db: sqlite3.Connection, rows: list[dict]) -> None:
    """Une requête par page. Les anciennes études n'ont aucun identifiant à inventer."""
    if not rows:
        return
    tracking = {}
    if _has_tracking(db):
        ids = [item["analyse_id"] for item in rows]
        placeholders = ",".join("?" for _ in ids)
        rows_by_id = db.execute(
            f"""SELECT analyse_id, generation_id, run_id, suivi_mlflow
                FROM suivi_analyses WHERE analyse_id IN ({placeholders})""", ids,
        )
        tracking = {r["analyse_id"]: dict(r) for r in rows_by_id}
    legacy = dict(generation_id=None, run_id=None, suivi_mlflow="historique")
    for item in rows:
        item.update(tracking.get(item["analyse_id"], legacy))


def _read_analysis(db: sqlite3.Connection, analysis_id: str) -> dict | None:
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
    _add_tracking(db, [data])
    return data


def get_analysis(analysis_id: str) -> dict | None:
    """Relire le résultat exact, sans lancer le solveur ni rouvrir le dessin."""
    with _connection(readonly=database_path().exists()) as db:
        return _read_analysis(db, analysis_id)


def list_analyses(limit: int = 20, offset: int = 0) -> list[dict]:
    """Lister les dernières études sans charger les géométries."""
    with _connection(readonly=database_path().exists()) as db:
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
        page = [dict(row) for row in rows]
        _add_tracking(db, page)
        return page
