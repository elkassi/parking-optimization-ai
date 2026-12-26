# Suivi MLflow · Projet 13

## Installation sous Windows

Dans le dossier `Projet 13 - Application`, installer les dépendances du suivi.

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-mlflow.txt
```

Le suivi est optionnel. Sans MLflow, l’application et les scripts V2 restent
utilisables.

## Lancer le suivi reproductible

```powershell
.venv\Scripts\python.exe evaluer_vision.py
.venv\Scripts\python.exe comparer_ortools.py --compare-v2
.venv\Scripts\python.exe suivi_mlflow.py
.venv\Scripts\python.exe suivi_mlflow.py --modele --tracking-uri "sqlite:///mlflow.db"
.venv\Scripts\python.exe -m mlflow ui --backend-store-uri "sqlite:///mlflow.db" --host 127.0.0.1 --port 5002
```

Ouvrir ensuite `http://127.0.0.1:5002`. Le script, le serveur et Streamlit
doivent utiliser la même base. Les commandes ci-dessus utilisent la base
par défaut dans le dossier de l’application. Si `MLFLOW_TRACKING_URI` est
défini, employer sa valeur pour `--backend-store-uri`.

## Suivre une version du modèle de formes

La commande `--modele` lit `models/shape_classifier.joblib` et
`models/shape_classifier.json`. Un chemin temporaire peut être fourni après
l’option pour un test local :

```powershell
.venv\Scripts\python.exe suivi_mlflow.py --modele "C:\chemin\temporaire" --tracking-uri "sqlite:///mlflow.db"
```

Le script crée au besoin l’expérience `p13-modele-formes`. Chaque run porte
les paramètres du JSON, les métriques globales et par classe, puis les tags
`version`, `algorithme`, `date`, `donnees_sha256`, `sha256_modele` et
`code_version`. Les deux fichiers sont joints comme artefacts.

Avant l’enregistrement, le SHA-256 du `.joblib` est comparé à
`sha256_modele`. Une différence empêche l’enregistrement. Une valeur absente
reste inconnue et n’est pas remplacée par zéro. Une même version enregistrée
deux fois ne crée pas de run supplémentaire.

Le script lit `evaluation_vision_modes.csv` en priorité. Si seul
`evaluation_vision.csv` existe, il publie les mesures disponibles avec le
tag `format_source=ancien` et indique que seul le mode avec détection est
connu. Les fichiers JSON ne sont joints que si leur empreinte correspond au
CSV.

## Référence V2 mesurée

Le CSV `comparaison_ortools.csv` donne le pas de grille `grid_step` en
mètres. Le suivi conserve les anciens CSV sans inventer de valeur manquante.
Avec `--compare-v2`, le moteur produit aussi
`comparaison_v2_vs_ameliore_<plan>.json`. Le suivi vérifie le plan, les
angles, les paramètres et les résultats du moteur amélioré par rapport au CSV.

- `reference_v2=mesuree` indique qu’un essai par angle apparaît dans
  `p13-reference-v2`. Les essais de `p13-optimisation-ortools` indiquent le pas
  V2 et sa durée. Quand les deux essais sont réalisables, `delta_capacite`
  donne la meilleure capacité améliorée moins la meilleure capacité V2.
- `reference_v2=absente` ou `incompatible` indique que cette importation
  n’a créé aucun essai V2. Relancer `comparer_ortools.py --compare-v2` puis
  `suivi_mlflow.py` depuis le même dossier.

## Comparer deux runs

Ouvrir **Experiments** dans l’interface MLflow.

1. Ouvrir l’expérience `p13-detection-opencv` ou
   `p13-optimisation-ortools`.
2. Cocher deux runs compatibles.
3. Choisir **Compare**.
4. Vérifier les métriques, les paramètres `plan_sha256`,
   `code_version` et les artefacts.

Pour une étude applicative, utiliser l’expérience `p13-etudes` et filtrer
sur `tags.analyse_id`. Lorsque `analyse_id` est encore inconnu, filtrer sur
`tags.generation_id`. Le `run_id` est l’identifiant à conserver dans la
session frontend.

## Démonstration de deux minutes

1. Générer les CSV temporaires avec les scripts `evaluer_vision.py` et
   `comparer_ortools.py --compare-v2`.
2. Lancer `suivi_mlflow.py` avec une base SQLite temporaire.
3. Dans MLflow, comparer les modes `sans_detection` et `avec_detection`.
4. Comparer les angles 45°, 60° et 90° et vérifier les chiffres avec les CSV
   sources.
5. Pour tester le mode sans suivi, définir `$env:P13_MLFLOW_DISABLED="1"`
   avant de lancer Streamlit dans une autre console PowerShell. Arrêter
   l’interface web MLflow laisse les écritures SQLite locales actives.

Le script retourne 0 en cas de succès, 2 lorsqu’aucun suivi n’est effectué,
et 1 pour une erreur réelle.

## Raccordement backend

Le module `parking/suivi_application.py` expose
`suivre_etude(etude: dict) -> str | None`. Il utilise une URI configurable
avec `MLFLOW_TRACKING_URI`, crée au plus un run par `generation_id`, puis
réutilise ce run lors de la sauvegarde pour ajouter `analyse_id` et
`version_dvc`. Il n’envoie ni dessin privé, ni chemin personnel, ni
géométrie brute.

Après la génération, le run passe à `FINISHED`. L’enregistrement SQLite
ajoute ensuite les identifiants au même run sans réécrire ses métriques.
Pour le vérifier, comparer le `run_id` de l’historique avec celui de
`p13-etudes`. Le suivi a lieu hors de la transaction SQLite et une panne
MLflow ne supprime pas l’étude.

## Suivi visible dans Parkform

Le détail d’une étude s’affiche dans **Analyse → Traçabilité** et le résumé des expériences
`p13-etudes` et `p13-modele-formes` dans **Données et versions**. Routes en lecture seule :
`GET /studio-api/tracking/{analyse_id}` et `GET /studio-api/tracking`. Le bouton
« Ouvrir MLflow » n’apparaît que si `P13_MLFLOW_UI` contient une adresse HTTP(S) valide.
Voir `docs/guide_technique.md`, section « Suivi MLflow dans Parkform ».
