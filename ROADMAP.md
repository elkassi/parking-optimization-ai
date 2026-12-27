# Projet 13 · Feuille de route V3

La [répartition dans le README](README.md#répartition-de-la-v3) indique qui travaille sur chaque branche. Les six tâches V3 sont désormais intégrées dans `main` (Parkform et Streamlit) et vérifiées par 384 tests automatisés. Voir le [guide du backend](Projet%2013%20-%20Application/BACKEND.md) et le [guide Parkform](Projet%2013%20-%20Application/PARKFORM.md). Les chemins ci-dessous partent du dossier `Projet 13 - Application`.

## Par où commencer

| Branche | Premier essai | Résultat à partager |
| --- | --- | --- |
| `backend` | Sauvegarder l’analyse du garage puis redémarrer l’API. | Retrouver les mêmes indicateurs par identifiant. Passer ensuite au suivi des versions avec DVC. |
| `opencv` | Annoter les objets du plan `exemples/plan_vision.dxf` et tester la détection. | Un tableau par classe des détections correctes, erronées et manquées. |
| `ortools` | Tester les trois angles sur le même garage avec deux places PMR minimum. | Un tableau par angle des capacités, trajets PMR et temps de calcul. |
| `mlflow` | Commencer avec les [résultats V2](Projet%2013%20-%20Recette%20v2/Resultats%20V2/indicateurs.json). | Une commande reproductible pour enregistrer et comparer les essais dans MLflow. |
| `frontend` | Utiliser la commande « Comparer les trois meilleures implantations ». | Un export des variantes affichées avec les mêmes identifiants et le même ordre. |

Les personnes qui travaillent sur `opencv`, `ortools` et `mlflow` peuvent convenir des noms de colonnes dès le premier essai. Pour chaque tâche, joindre le résultat des tests à la [demande de fusion](CONTRIBUTING.md#5-proposer-la-fusion-dans-main).

## [#1](https://github.com/elkassi/parking-optimization-ai/issues/1) · Backend · Enregistrer les plans et les analyses avec FastAPI et SQLite

Étendre `parking_api.py` avec une seule base SQLite pour les plans, les versions des jeux de données et l’historique des analyses. Pour un plan du jeu d’essai, utiliser l’empreinte du fichier afin de retrouver sa version DVC (tâche #2).

- [x] Conserver les champs existants de `POST /analyser` et ajouter un identifiant d’analyse. Enregistrer la date, l’empreinte du plan, les paramètres et les indicateurs de chaque variante.
- [x] Exposer `GET /analyses/{id}`. Un test avec une base temporaire vérifie que les indicateurs du garage annoté restent identiques après réouverture de la base.
- [x] Tester un identifiant inconnu (HTTP 404) et un fichier invalide (HTTP 422, aucune analyse créée).

## [#2](https://github.com/elkassi/parking-optimization-ai/issues/2) · Backend · Versionner les jeux de plans avec DVC

Gérer les données dans la même branche et la même base que la tâche #1. DVC suit les fichiers du jeu d’essai dérivé des plans synthétiques. Conserver les exemples intégrés à la V2 pour que la démonstration reste autonome.

- [x] Produire un jeu de données normalisées avec `parking/cad.py`. Enregistrer dans la base de la tâche #1 la version du jeu, le fichier source, son empreinte, son unité et les dimensions obtenues pour chaque plan.
- [x] Suivre ce jeu avec DVC. Documenter le stockage choisi et vérifier qu’une seconde copie du projet peut récupérer la même version avec `dvc pull`, sans publier de secrets.
- [x] Vérifier que les trois DXF du garage en mètres, centimètres et millimètres donnent tous une emprise de 34 × 22 m à 1 mm près. Signaler les unités incertaines du DWG enseignant.

## [#3](https://github.com/elkassi/parking-optimization-ai/issues/3) · OpenCV · Évaluer la détection des obstacles

Partir de `exemples/plan_vision.dxf` et de `tests/test_vision.py`.

- [x] Annoter manuellement les 12 objets à reconnaître sur les calques anonymes du plan synthétique, avec leur classe et leur position. Exclure les accès et la rampe déjà identifiés par calque.
- [x] Comparer les résultats avec et sans détection. Associer chaque prédiction à un seul objet de même classe selon un seuil de recouvrement documenté.
- [x] Produire les nombres de détections correctes, erronées et manquées par classe pour le suivi MLflow (tâche #6). Tester un doublon et une omission pour vérifier le comptage.

## [#4](https://github.com/elkassi/parking-optimization-ai/issues/4) · OR-Tools · Comparer les implantations à 45°, 60° et 90°

Utiliser `parking/optimize.py` et les indicateurs de `parking/models.py` sur `01_plan_test_m.dxf`.

- [x] Exécuter les essais à 45°, 60° et 90° avec le même minimum de deux places PMR et la même durée limite de résolution.
- [x] Fournir au suivi MLflow (tâche #6) l’empreinte du plan, l’angle, les paramètres, le temps de calcul et, par variante disponible, la capacité, le nombre de places PMR, la circulation et le trajet PMR moyen.
- [x] Vérifier par un test que les mesures correspondent aux résultats du moteur. Signaler explicitement un essai sans solution et l’exclure du classement.

## [#5](https://github.com/elkassi/parking-optimization-ai/issues/5) · Frontend · Exporter les variantes choisies dans Streamlit

Relier la comparaison de `app.py` aux exports de `parking/exports.py`.

- [x] Après « Comparer les trois meilleures implantations », proposer un export limité aux variantes affichées, dans le même ordre. Conserver l’option d’export complet.
- [x] Vérifier sur le garage annoté que les trois identifiants et les nombres de places concordent entre l’écran, le PDF et `indicateurs.json`. Le ZIP de la sélection contient exactement les trois DXF correspondants.
- [x] Tester une sélection de moins de trois variantes. Afficher le nombre réellement disponible et conserver la mention de validation professionnelle dans les documents.

## [#6](https://github.com/elkassi/parking-optimization-ai/issues/6) · MLflow · Suivre les essais OpenCV et OR-Tools

Créer un script de suivi des essais. Pour commencer, utiliser les résultats de référence de la V2 et un exemple de détections annotées.

- [x] Enregistrer le plan testé, son empreinte, les paramètres et la durée de chaque essai. Distinguer les essais OpenCV des essais OR-Tools.
- [x] Comparer dans MLflow les résultats avec et sans détection par classe, puis les implantations à 45°, 60° et 90°. Vérifier la concordance avec les mesures produites par les tâches #3 et #4.
- [x] Documenter la commande de lancement et tester le suivi avec un stockage temporaire. Vérifier que la démonstration V2 reste utilisable sans serveur MLflow.

## Limites

Les essais portent sur des cas identifiés. Ils ne garantissent ni le meilleur aménagement possible pour tout plan ni sa conformité réglementaire. Les dimensions, les accès et la conformité restent à valider par un professionnel.
