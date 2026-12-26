# Modèle de classification de formes (`shape_classifier`)

## Objectif
Classer automatiquement les formes géométriques issues de la détection OpenCV dans les 5 catégories : `mur`, `poteau`, `porte`, `escalier`, `autre`.

## Données & provenance
- **Origine** : données synthétiques générées de manière reproductible par `train_shape_classifier.py` (graine fixe `42`).
- **Volume** : 600 échantillons (120 par classe), séparés en entraînement (75 %, 450) et test (25 %, 150) avec stratification.
- **Traçabilité** : l'empreinte SHA-256 des données d'entraînement (`donnees.sha256`) et celle du fichier modèle (`sha256_modele`) sont enregistrées dans `models/shape_classifier.json`.

## Prétraitement & caractéristiques
Chaque forme est représentée par 8 caractéristiques géométriques en mètres (dans cet ordre exact) :
1. `width_m` : largeur minimale du rectangle englobant orienté.
2. `length_m` : longueur du rectangle englobant orienté.
3. `aspect_ratio` : rapport `length_m / width_m`.
4. `area_m2` : aire de la forme.
5. `circularity` : `4π × aire / périmètre²`.
6. `rectangularity` : `aire / (width_m × length_m)`.
7. `nb_vertices` : nombre de sommets du polygone approximé.
8. `nb_steps` : nombre de marches transversales détectées (pour les escaliers).

## Modèle & résultats (jeu de test synthétique)
- **Algorithme** : `RandomForestClassifier` (`n_estimators=100`, `random_state=42`).
- **Artefacts** : `models/shape_classifier.joblib` et `models/shape_classifier.json`.
- **Métriques** : précision, rappel et F1 macro = **1.0** (30/30 pour chacune des 5 classes sur le jeu de test synthétique).

## Intégration & repli
- Si `models/shape_classifier.joblib` est absent, corrompu ou reçoit des entrées invalides, la détection OpenCV se replie automatiquement sur les règles heuristiques de `parking/vision.py`.
- Les formes ambiguës (ex. grand cercle isolé > 1,00 m) ne sont pas forcées et restent signalées pour revue manuelle.

## Limites connues
- Le score parfait (`F1 = 1.0`) est obtenu sur des **données synthétiques bien séparées** : il ne garantit pas les mêmes performances sur des plans CAO réels bruités, incomplets ou atypiques.
- Aucun accès ni règle de sécurité incendie n'est déduit de cette classification.
- Validation professionnelle requise avant usage en production.
