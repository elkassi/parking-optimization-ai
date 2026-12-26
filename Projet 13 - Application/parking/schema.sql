BEGIN IMMEDIATE;

-- Une même empreinte peut correspondre à plusieurs noms et à plusieurs essais.
CREATE TABLE IF NOT EXISTS plans (
    sha256 TEXT PRIMARY KEY NOT NULL CHECK (length(sha256) = 64),
    premier_fichier TEXT NOT NULL,
    enregistre_le TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jeux (
    version_dvc TEXT PRIMARY KEY NOT NULL,
    importe_le TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jeu_plans (
    version_dvc TEXT NOT NULL REFERENCES jeux(version_dvc),
    plan_sha256 TEXT NOT NULL REFERENCES plans(sha256),
    fichier TEXT NOT NULL,
    unite_source TEXT NOT NULL,
    largeur_m REAL NOT NULL CHECK (largeur_m > 0),
    hauteur_m REAL NOT NULL CHECK (hauteur_m > 0),
    PRIMARY KEY (version_dvc, plan_sha256)
);
CREATE INDEX IF NOT EXISTS versions_par_plan ON jeu_plans(plan_sha256);

CREATE TABLE IF NOT EXISTS analyses (
    analyse_id TEXT PRIMARY KEY NOT NULL,
    cree_le TEXT NOT NULL,
    plan_sha256 TEXT NOT NULL REFERENCES plans(sha256),
    version_dvc TEXT,
    fichier TEXT NOT NULL,
    parametres_json TEXT NOT NULL,
    resultat_json TEXT NOT NULL,
    FOREIGN KEY (version_dvc, plan_sha256) REFERENCES jeu_plans(version_dvc, plan_sha256)
);
CREATE INDEX IF NOT EXISTS analyses_recentes ON analyses(cree_le DESC);

CREATE TABLE IF NOT EXISTS variantes (
    analyse_id TEXT NOT NULL REFERENCES analyses(analyse_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    profil TEXT NOT NULL,
    total INTEGER NOT NULL CHECK (total >= 0),
    pmr INTEGER NOT NULL CHECK (pmr BETWEEN 0 AND total),
    indicateurs_json TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    PRIMARY KEY (analyse_id, position)
);

-- Extension additive du schéma 1. Les études antérieures restent sans ligne de suivi.
CREATE TABLE IF NOT EXISTS suivi_analyses (
    analyse_id TEXT PRIMARY KEY NOT NULL REFERENCES analyses(analyse_id) ON DELETE CASCADE,
    generation_id TEXT UNIQUE NOT NULL,
    run_id TEXT,
    suivi_mlflow TEXT NOT NULL
);

PRAGMA user_version = 1;
COMMIT;
