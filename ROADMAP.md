# Projet 13 · Feuille de route V3

Les cinq branches partent de la V2. Les six tâches ci-dessous restent à réaliser. La branche `backend` regroupe les deux tâches liées aux données. SQLite conserve les informations sur les plans et les analyses. DVC suit les versions des fichiers de plans.

| Branche | Travail prévu | Tâches GitHub |
| --- | --- | --- |
| [`backend`](https://github.com/elkassi/parking-optimization-ai/tree/backend) | FastAPI, base SQLite commune et jeux de plans suivis avec DVC | [#1](https://github.com/elkassi/parking-optimization-ai/issues/1) et [#2](https://github.com/elkassi/parking-optimization-ai/issues/2) |
| [`opencv`](https://github.com/elkassi/parking-optimization-ai/tree/opencv) | Détection des obstacles et mesure des erreurs | [#3](https://github.com/elkassi/parking-optimization-ai/issues/3) |
| [`ortools`](https://github.com/elkassi/parking-optimization-ai/tree/ortools) | Calcul et comparaison des implantations | [#4](https://github.com/elkassi/parking-optimization-ai/issues/4) |
| [`mlflow`](https://github.com/elkassi/parking-optimization-ai/tree/mlflow) | Suivi des essais OpenCV et OR-Tools | [#6](https://github.com/elkassi/parking-optimization-ai/issues/6) |
| [`frontend`](https://github.com/elkassi/parking-optimization-ai/tree/frontend) | Streamlit, assistant et exports DXF et PDF | [#5](https://github.com/elkassi/parking-optimization-ai/issues/5) |

Choisissez votre tâche dans GitHub et suivez le [guide de contribution](CONTRIBUTING.md). Pour commencer seul, écrivez le test de sauvegarde et de relecture de la tâche #1. Les chemins ci-dessous partent de `Projet 13 - Application`.

## [#1](https://github.com/elkassi/parking-optimization-ai/issues/1) · Backend · Enregistrer les plans et les analyses avec FastAPI et SQLite

Étendre `parking_api.py` avec une seule base SQLite pour les plans, les versions des jeux de données et l’historique des analyses. Pour un plan du jeu d’essai, utiliser l’empreinte du fichier afin de retrouver sa version DVC (tâche #2).

- [ ] Conserver les champs existants de `POST /analyser` et ajouter un identifiant d’analyse. Enregistrer la date, l’empreinte du plan, les paramètres et les indicateurs de chaque variante.
- [ ] Exposer `GET /analyses/{id}`. Un test avec une base temporaire vérifie que les indicateurs du garage annoté restent identiques après réouverture de la base.
- [ ] Tester un identifiant inconnu (HTTP 404) et un fichier invalide (HTTP 422, aucune analyse créée).

## [#2](https://github.com/elkassi/parking-optimization-ai/issues/2) · Backend · Versionner les jeux de plans avec DVC

Gérer les données dans la même branche et la même base que la tâche #1. DVC suit les fichiers du jeu d’essai dérivé des plans synthétiques. Conserver les exemples intégrés à la V2 pour que la démonstration reste autonome.

- [ ] Produire un jeu de données normalisées avec `parking/cad.py`. Enregistrer dans la base de la tâche #1 la version du jeu, le fichier source, son empreinte, son unité et les dimensions obtenues pour chaque plan.
- [ ] Suivre ce jeu avec DVC. Documenter le stockage choisi et vérifier qu’une seconde copie du projet peut récupérer la même version avec `dvc pull`, sans publier de secrets.
- [ ] Vérifier que les trois DXF du garage en mètres, centimètres et millimètres donnent tous une emprise de 34 × 22 m à 1 mm près. Signaler les unités incertaines du DWG enseignant.

## [#3](https://github.com/elkassi/parking-optimization-ai/issues/3) · OpenCV · Évaluer la détection des obstacles

Partir de `exemples/plan_vision.dxf` et de `tests/test_vision.py`.

- [ ] Annoter manuellement les 12 objets à reconnaître sur les calques anonymes du plan synthétique, avec leur classe et leur position. Exclure les accès et la rampe déjà identifiés par calque.
- [ ] Comparer les résultats avec et sans détection. Associer chaque prédiction à un seul objet de même classe selon un seuil de recouvrement documenté.
- [ ] Produire les nombres de détections correctes, erronées et manquées par classe pour le suivi MLflow (tâche #6). Tester un doublon et une omission pour vérifier le comptage.

## [#4](https://github.com/elkassi/parking-optimization-ai/issues/4) · OR-Tools · Comparer les implantations à 45°, 60° et 90°

Utiliser `parking/optimize.py` et les indicateurs de `parking/models.py` sur `01_plan_test_m.dxf`.

- [ ] Exécuter les essais à 45°, 60° et 90° avec le même minimum de deux places PMR et la même durée limite de résolution.
- [ ] Fournir au suivi MLflow (tâche #6) l’empreinte du plan, l’angle, les paramètres, le temps de calcul et, par variante disponible, la capacité, le nombre de places PMR, la circulation et le trajet PMR moyen.
- [ ] Vérifier par un test que les mesures correspondent aux résultats du moteur. Signaler explicitement un essai sans solution et l’exclure du classement.

## [#5](https://github.com/elkassi/parking-optimization-ai/issues/5) · Frontend · Exporter les variantes choisies dans Streamlit

Relier la comparaison de `app.py` aux exports de `parking/exports.py`.

- [ ] Après « Comparer les trois meilleures implantations », proposer un export limité aux variantes affichées, dans le même ordre. Conserver l’option d’export complet.
- [ ] Vérifier sur le garage annoté que les trois identifiants et les nombres de places concordent entre l’écran, le PDF et `indicateurs.json`. Le ZIP de la sélection contient exactement les trois DXF correspondants.
- [ ] Tester une sélection de moins de trois variantes. Afficher le nombre réellement disponible et conserver la mention de validation professionnelle dans les documents.

## [#6](https://github.com/elkassi/parking-optimization-ai/issues/6) · MLflow · Suivre les essais OpenCV et OR-Tools

Créer un script de suivi des essais. Pour commencer, utiliser les résultats de référence de la V2 et un exemple de détections annotées.

- [ ] Enregistrer le plan testé, son empreinte, les paramètres et la durée de chaque essai. Distinguer les essais OpenCV des essais OR-Tools.
- [ ] Comparer dans MLflow les résultats avec et sans détection par classe, puis les implantations à 45°, 60° et 90°. Vérifier la concordance avec les mesures produites par les tâches #3 et #4.
- [ ] Documenter la commande de lancement et tester le suivi avec un stockage temporaire. Vérifier que la démonstration V2 reste utilisable sans serveur MLflow.

## Limites

Les essais portent sur des cas identifiés. Ils ne garantissent ni le meilleur aménagement possible pour tout plan ni sa conformité réglementaire. Les dimensions, les accès et la conformité restent à valider par un professionnel.
