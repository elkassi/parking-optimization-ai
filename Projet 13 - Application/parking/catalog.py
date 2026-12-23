"""Consultation locale des tables SQLite, sans charger les géométries des études."""

from .history import _connection, database_path


def counts() -> dict:
    """Ouvrir le catalogue vide avant la première sauvegarde ne crée pas de base."""
    if not database_path().exists():
        return dict(plans=0, jeux=0, analyses=0, variantes=0)
    with _connection(readonly=True) as db:
        return dict(db.execute(
            """SELECT (SELECT COUNT(*) FROM plans) AS plans,
                      (SELECT COUNT(*) FROM jeux) AS jeux,
                      (SELECT COUNT(*) FROM analyses) AS analyses,
                      (SELECT COUNT(*) FROM variantes) AS variantes"""
        ).fetchone())


def list_plans(limit: int, offset: int) -> list[dict]:
    """Inclure les dessins étudiés qui n’appartiennent à aucun jeu de données."""
    with _connection(readonly=True) as db:
        rows = db.execute(
            """WITH page AS (
                   SELECT sha256, premier_fichier, enregistre_le, rowid AS ordre
                   FROM plans ORDER BY enregistre_le DESC, rowid DESC LIMIT ? OFFSET ?
               )
               SELECT p.sha256, p.premier_fichier, p.enregistre_le, COUNT(a.analyse_id) AS analyses,
                      (SELECT COUNT(*) FROM jeu_plans WHERE plan_sha256 = p.sha256) AS versions
               FROM page p LEFT JOIN analyses a ON a.plan_sha256 = p.sha256
               GROUP BY p.sha256 ORDER BY p.enregistre_le DESC, p.ordre DESC""",
            (limit, offset),
        )
        return [dict(row) for row in rows]


def list_versions(limit: int, offset: int) -> list[dict]:
    with _connection(readonly=True) as db:
        rows = db.execute(
            """SELECT version_dvc, importe_le FROM jeux
               ORDER BY importe_le DESC, rowid DESC LIMIT ? OFFSET ?""",
            (limit, offset),
        )
        return [dict(row) for row in rows]


def version_plans(version: str) -> list[dict]:
    """Rattacher chaque mesure à sa version, même après un nouvel import DVC."""
    with _connection(readonly=True) as db:
        rows = db.execute(
            """SELECT fichier, unite_source, largeur_m, hauteur_m, plan_sha256
               FROM jeu_plans WHERE version_dvc = ? ORDER BY fichier, plan_sha256""",
            (version,),
        )
        return [dict(row) for row in rows]
