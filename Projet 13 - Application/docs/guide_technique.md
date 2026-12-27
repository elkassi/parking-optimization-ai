# Guide technique · Projet 13

Ce guide décrit la copie locale de l’application dans
`Projet 13 - Application`. Les commandes Windows sont exécutées depuis ce
dossier.

## Structure du projet

- `app.py` lance l’interface Streamlit principale.
- `parking_api.py` expose les routes FastAPI.
- `parking/` contient le moteur, les interfaces, l’historique et les
  raccordements facultatifs.
- `exemples/` contient les plans et les données de démonstration.
- `donnees/garage.json.dvc` est le pointeur DVC du jeu de données.
- `models/` doit contenir les fichiers du classificateur de formes
  `shape_classifier.joblib` et `shape_classifier.json`.
- `tests/` contient les tests pytest.
- `suivi_mlflow.py` publie les essais OpenCV, OR-Tools et les versions du
  modèle dans MLflow.
- `MLFLOW.md` donne les commandes détaillées du suivi MLflow.

## Installation

Python 3.12 est le minimum requis. Python 3.13 est recommandé. Un double-clic sur `Demarrer.bat`
crée `.venv`, installe les dépendances principales puis ouvre l’application.
Pour préparer aussi les outils de développement et MLflow, utilisez :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

`requirements-dev.txt` inclut les dépendances MLflow et pytest. Le suivi
MLflow reste facultatif : l’application peut fonctionner sans lui.

## Lancer l’application

Double-cliquez sur `Demarrer.bat` ou lancez :

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Le premier démarrage peut télécharger les dépendances. `Demarrer.bat` ouvre
la version Streamlit locale sur le port 8515.

## Lancer les tests

Depuis `Projet 13 - Application` :

```powershell
python -m pytest -q
```

Les tests utilisent des dossiers temporaires et des bases SQLite temporaires.
Ils ne doivent pas écrire dans `models/`, `mlruns/` ou `mlflow.db`.

## DVC

DVC contrôle la version du jeu de données `donnees/garage.json`. Le lanceur
`Synchroniser DVC.bat` installe l’outil local puis télécharge le fichier
référencé par le pointeur DVC. Une synchronisation manuelle peut aussi être
effectuée avec :

```powershell
.\.tools\dvc\Scripts\dvc.exe pull -r equipe donnees/garage.json.dvc
```

Le cache DVC, les bases SQLite et les fichiers téléchargés restent locaux.
Ils ne doivent pas être ajoutés au dépôt.

## MLflow

Le suivi utilise une expérience dédiée pour chaque famille de résultats.
La base locale par défaut est `sqlite:///mlflow.db`. Une autre URI peut être
fournie avec `--tracking-uri`.

Pour lancer l’interface :

```powershell
.\.venv\Scripts\python.exe -m mlflow ui --backend-store-uri "sqlite:///mlflow.db" --host 127.0.0.1 --port 5002
```

Ouvrez `http://127.0.0.1:5002`. Ne versionnez ni `mlflow.db`, ni `mlruns/`,
ni `mlartifacts/`.

## Suivre les versions du modèle de formes

La responsable OpenCV place les deux fichiers dans `models/` :

- `shape_classifier.joblib`
- `shape_classifier.json`

La commande suivante lit ces fichiers et crée un run dans l’expérience
`p13-modele-formes` :

```powershell
python suivi_mlflow.py --modele --tracking-uri "sqlite:///mlflow.db"
```

Sans chemin après `--modele`, le script utilise `models/`. Pour tester avec
un dossier temporaire, fournissez son chemin :

```powershell
python suivi_mlflow.py --modele "C:\chemin\temporaire" --tracking-uri "sqlite:///mlflow.db"
```

Le JSON fournit les paramètres, les métriques globales et par classe, ainsi
que les informations de version. Le script calcule le SHA-256 du `.joblib`
avant l’enregistrement et vérifie `sha256_modele`. Une empreinte différente
annule l’enregistrement.

Dans MLflow, chaque run porte notamment les tags `version`, `algorithme`,
`date`, `donnees_sha256`, `sha256_modele` et `code_version`. Les métriques
par classe utilisent des noms comme `f1_mur`. Une valeur absente reste
inconnue : le script ne remplace pas une mesure manquante par zéro.

Une même version ne produit pas deux runs. Si une version existe déjà, le
script réutilise cette information et affiche que la version est déjà
enregistrée.

## Revenir à une version précédente du modèle

1. Ouvrez MLflow et l’expérience `p13-modele-formes`.
2. Filtrez avec le tag `version`, puis choisissez le run voulu.
3. Dans la section **Artifacts**, téléchargez `shape_classifier.joblib`.
4. Remplacez le fichier local `models/shape_classifier.joblib` par ce
   téléchargement.
5. Téléchargez aussi `shape_classifier.json` si vous devez restaurer les
   métadonnées correspondantes, puis remplacez le JSON local.
6. Vérifiez que le SHA-256 du `.joblib` correspond à `sha256_modele` dans le
   JSON avant de relancer l’application.

Cette procédure restaure le binaire du modèle. Elle ne modifie pas
l’historique MLflow.

## Suivi MLflow dans Parkform

Parkform (`Ouvrir Parkform.bat`, http://127.0.0.1:8517/) affiche le suivi à deux endroits :

- **Analyse → Traçabilité** : pour l’étude ouverte, l’état de lecture du run, l’expérience
  `p13-etudes`, l’état du run et un tableau des places et PMR par profil A à D. Les colonnes
  SQLite viennent de l’historique local, les colonnes MLflow des métriques réelles
  `profil_A_total`, `profil_A_pmr`, etc. Un profil absent reste vide.
- **Historique et données → Données et versions** : le suivi des études (`p13-etudes`) et,
  séparément, le suivi du modèle (`p13-modele-formes`) avec la version, l’algorithme, les
  paramètres, l’empreinte des données, les métriques globales et par classe et la présence
  des artefacts `.joblib` et `.json`.

La lecture passe par deux routes en lecture seule :

| Route | Rôle |
|---|---|
| `GET /studio-api/tracking/{analyse_id}` | Suivi d’une étude enregistrée |
| `GET /studio-api/tracking` | Résumé des deux expériences |

Règles appliquées par le lecteur `parking/tracking_details.py` :

- L’étude est retrouvée dans SQLite, puis son `run_id`. Le dernier run global n’est jamais utilisé
  à la place d’un run manquant.
- Les identifiants `generation_id`, `plan_sha256` et `analyse_id` du run sont comparés à SQLite.
  En cas d’écart, un avertissement s’affiche et les métriques sont masquées. Si un ou plusieurs
  de ces trois identifiants manquent, la vue affiche « Vérification impossible » et masque les
  métriques non confirmées.
- Une fiche `models/shape_classifier.json` ne prouve pas qu’un run existe : la version n’est
  déclarée « enregistrée » que si un run de même version et de même empreinte est trouvé.
- Les scores du modèle sont mesurés sur des formes synthétiques. Ils ne sont ni la confiance
  d’un objet détecté, ni une performance sur des plans réels.
- Aucune URI de suivi, aucun chemin local et aucun secret ne sont renvoyés au navigateur.

### Quand un run est-il créé ?

| Interface | Moment |
|---|---|
| Parkform | Uniquement à « Enregistrer ». Générer, prévisualiser ou afficher ne crée aucun run. Un deuxième enregistrement du même calcul renvoie la même étude et le même run. |
| Streamlit | Un run est créé à chaque nouveau calcul accepté (`generation_id`), puis complété avec `analyse_id` à l’enregistrement. |

### Variables d’environnement

| Variable | Effet |
|---|---|
| `MLFLOW_TRACKING_URI` | Stockage MLflow (par défaut `sqlite:///mlflow.db`) |
| `PARKING_DB_PATH` | Base SQLite des études |
| `P13_MLFLOW_DISABLED=1` | Désactive le suivi. L’enregistrement, l’interface et les exports continuent. |
| `P13_MLFLOW_UI` | Adresse HTTP(S) de l’interface MLflow (nom d’hôte et port `1..65535` vérifiés). Une adresse absente ou mal formée masque « Ouvrir MLflow » sans bloquer la lecture SQLite. |

### Essai dans un stockage temporaire (PowerShell)

```powershell
$essai = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $essai | Out-Null
$env:MLFLOW_TRACKING_URI = "sqlite:///$($essai -replace '\\','/')/mlflow.db"
$env:PARKING_DB_PATH = "$essai\parking.sqlite3"
$env:P13_MLFLOW_UI = "http://127.0.0.1:5000"
python -m pip install -r requirements-mlflow.txt
python -m uvicorn studio_api:app --host 127.0.0.1 --port 8527
```

Ouvrir http://127.0.0.1:8527/, choisir « Garage annoté », générer, enregistrer, puis ouvrir
Analyse. Dans une autre fenêtre, avec les mêmes variables :
`mlflow ui --backend-store-uri $env:MLFLOW_TRACKING_URI`.
