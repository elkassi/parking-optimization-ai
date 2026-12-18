# Projet 13 · Feuille de route V3

Ces cinq tâches restent à réaliser. Elles sont ouvertes à tous, sans attribution préalable. Chacun peut commencer avec les exemples de la V2, sans attendre les autres tâches. Les chemins ci-dessous partent de `Projet 13 - Application`.

Pour démarrer seul, prendre la tâche 1 et écrire d’abord le test de sauvegarde d’une analyse. Pour travailler en équipe, indiquer la tâche choisie dans GitHub et joindre à chaque demande de fusion la commande de test et le résultat obtenu.

## 1. Retrouver une analyse après redémarrage

Étendre `parking_api.py` avec une base locale SQLite pour le premier prototype.

- [ ] Conserver les champs existants de `POST /analyser` et ajouter un identifiant d’analyse. Enregistrer la date, l’empreinte du plan, les paramètres et les indicateurs de chaque variante.
- [ ] Exposer `GET /analyses/{id}`. Un test avec une base temporaire vérifie que les indicateurs du garage annoté restent identiques après réouverture de la base.
- [ ] Tester un identifiant inconnu (HTTP 404) et un fichier invalide (HTTP 422, aucune analyse créée).

## 2. Versionner un jeu d’essai avec DVC et vérifier les unités

Conserver les exemples intégrés à la V2 pour que la démonstration reste autonome. Utiliser DVC pour un nouveau jeu d’essai dérivé des plans synthétiques.

- [ ] Produire un jeu de données normalisées avec `parking/cad.py`. Documenter le fichier source, son empreinte, son unité et les dimensions obtenues pour chaque plan.
- [ ] Suivre ce jeu avec DVC. Documenter le stockage choisi et vérifier qu’une seconde copie du projet peut récupérer la même version avec `dvc pull`, sans publier de secrets.
- [ ] Vérifier que les trois DXF du garage en mètres, centimètres et millimètres donnent tous une emprise de 34 × 22 m à 1 mm près. Signaler les unités incertaines du DWG enseignant.

## 3. Mesurer la reconnaissance OpenCV avec MLflow

Partir de `exemples/plan_vision.dxf` et de `tests/test_vision.py`.

- [ ] Annoter manuellement les 12 objets à reconnaître sur les calques anonymes du plan synthétique, avec leur classe et leur position. Exclure les accès et la rampe déjà identifiés par calque.
- [ ] Comparer les résultats avec et sans détection. Associer chaque prédiction à un seul objet de même classe selon un seuil de recouvrement documenté.
- [ ] Enregistrer dans MLflow les paramètres, les détections correctes, les erreurs et les objets manqués par classe. Tester un doublon et une omission pour vérifier le comptage.

## 4. Comparer les implantations avec MLflow

Utiliser `parking/optimize.py` et les indicateurs de `parking/models.py` sur `01_plan_test_m.dxf`.

- [ ] Exécuter les essais à 45°, 60° et 90° avec le même minimum de deux places PMR et la même durée limite de résolution.
- [ ] Enregistrer dans MLflow l’empreinte du plan, l’angle, les paramètres, le temps de calcul et, par variante disponible, la capacité, le nombre de places PMR, la circulation et le trajet PMR moyen.
- [ ] Vérifier par un test que les mesures correspondent aux résultats du moteur. Signaler explicitement un essai sans solution et l’exclure du classement.

## 5. Exporter la sélection faite avec l’assistant

Relier la comparaison de `app.py` aux exports de `parking/exports.py`.

- [ ] Après « Comparer les trois meilleures implantations », proposer un export limité aux variantes affichées, dans le même ordre. Conserver l’option d’export complet.
- [ ] Vérifier sur le garage annoté que les trois identifiants et les nombres de places concordent entre l’écran, le PDF et `indicateurs.json`. Le ZIP de la sélection contient exactement les trois DXF correspondants.
- [ ] Tester une sélection de moins de trois variantes. Afficher le nombre réellement disponible et conserver la mention de validation professionnelle dans les documents.

Les essais portent sur des cas identifiés. Ils ne garantissent ni le meilleur aménagement possible pour tout plan ni sa conformité réglementaire. Les dimensions, les accès et la conformité restent à valider par un professionnel.
