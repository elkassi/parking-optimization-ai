# Suivi MLflow · Projet 13

## Installation sous Windows

Depuis `Projet 13 - Application` :

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-mlflow.txt
```

Le suivi est optionnel. Sans MLflow, l’application et les scripts V2 restent
utilisables.

## Lancer le suivi reproductible

```powershell
.venv\Scripts\python.exe suivi_mlflow.py --tracking-uri "sqlite:///C:/temp/p13-mlflow.db" --resultats-dir ".\resultats"
.venv\Scripts\python.exe -m mlflow ui --backend-store-uri "sqlite:///C:/temp/p13-mlflow.db" --port 5000
```

Ouvrir ensuite `http://127.0.0.1:5000`.

Le script lit `evaluation_vision_modes.csv` en priorité. Si seul
`evaluation_vision.csv` existe, il publie les mesures disponibles avec le
tag `format_source=ancien` et indique que seul le mode avec détection est
connu. Les fichiers JSON ne sont joints que si leur empreinte correspond au
CSV.

## Comparer deux runs

Dans l’interface MLflow :

1. ouvrir l’expérience `p13-detection-opencv` ou
   `p13-optimisation-ortools` ;
2. cocher deux runs compatibles ;
3. choisir **Compare** ;
4. vérifier les métriques, les paramètres, les tags `plan_sha256`,
   `code_version` et les artefacts.

Pour une étude applicative, utiliser l’expérience `p13-etudes` et filtrer
sur `tags.analyse_id`. Lorsque `analyse_id` est encore inconnu, filtrer sur
`tags.generation_id`. Le `run_id` est l’identifiant à conserver dans la
session frontend.

## Démonstration de deux minutes

1. Générer les CSV temporaires avec les scripts `evaluer_vision.py` et
   `comparer_ortools.py`.
2. Lancer `suivi_mlflow.py` avec une base SQLite temporaire.
3. Dans MLflow, comparer les modes `sans_detection` et `avec_detection`.
4. Comparer les angles 45°, 60° et 90° et vérifier les chiffres avec les CSV
   sources.
5. Arrêter MLflow ou désactiver le suivi avec `P13_MLFLOW_DISABLED=1`, puis
   vérifier que l’application continue à fonctionner.

Le script retourne 0 en cas de succès, 2 lorsqu’aucun suivi n’est effectué,
et 1 pour une erreur réelle.

## Raccordement backend

Le module `parking/suivi_application.py` expose
`suivre_etude(etude: dict) -> str | None`. Il utilise une URI configurable
avec `MLFLOW_TRACKING_URI`, crée au plus un run par `generation_id`, puis
réutilise ce run lors de la sauvegarde pour ajouter `analyse_id` et
`version_dvc`. Il n’envoie ni dessin privé, ni chemin personnel, ni
géométrie brute.

Le backend doit appeler la fonction après la transaction SQLite, jamais
pendant celle-ci. Une erreur de suivi doit être signalée sans perdre l’étude.
