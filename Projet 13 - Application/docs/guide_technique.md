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

Python 3.11 ou plus récent est recommandé. Un double-clic sur `Demarrer.bat`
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
