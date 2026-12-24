# Projet 13 · Analyse de plans et optimisation de parkings

**Cahier des charges V3.0 du 23 décembre 2026** — [Lire le PDF](Projet%2013%20-%20Recette%20v3/Cahier%20des%20charges%20-%20Projet%2013%20-%20v3.0.pdf) ou [ouvrir la version Word modifiable](Projet%2013%20-%20Recette%20v3/Cahier%20des%20charges%20-%20Projet%2013%20-%20v3.0.docx). Le périmètre figure page 2, les critères de recette pages 13 à 18 et la répartition des cinq branches page 20.

**V3 en cours.** Dans la barre latérale, **Données et versions** affiche les plans, l’état du jeu DVC et les études SQLite. Le backend prend en charge le raccordement au module facultatif de suivi MLflow. [Démonstration et vérifications](Projet%2013%20-%20Application/BACKEND.md).

Depuis la revue du § 11.7, la branche `frontend` a ajouté les [exports PDF et ZIP de la sélection dans Comparaison](https://github.com/elkassi/parking-optimization-ai/commit/3fd7aaff857d2fd0d7275efcd92c942651416140). Ce parcours reste à vérifier avec les autres branches avant la fusion.

**Essayer le même jeu de plans que l’équipe.** Dans une copie de `backend`, ouvrez **Projet 13 - Application** et lancez **Synchroniser DVC.bat**, puis **Demarrer.bat**. La synchronisation récupère le garage synthétique et l’indexe dans votre propre base. [Guide pour les membres sur une autre branche](Projet%2013%20-%20Application/BACKEND.md#pour-chaque-membre-de-léquipe)

[Voir la démo en PDF](Projet%2013%20-%20Recette%20v2/Resultats%20V2/Resultat%20attendu%20-%20Projet%2013.pdf) · [Cahier des charges V2](Projet%2013%20-%20Recette%20v2/Cahier%20des%20charges%20-%20Projet%2013%20-%20v2.0.pdf) · [Tâches GitHub](https://github.com/elkassi/parking-optimization-ai/issues) · [Critères de recette](ROADMAP.md)

## Ce qui fonctionne déjà

- La V2 lit un DXF ou un DWG converti avec LibreDWG. Elle repère les obstacles et les zones disponibles sur un niveau. Les [exemples](Projet%2013%20-%20Application/exemples) incluent deux plans de l’enseignant.
- Sur un même plan, elle teste trois angles et propose jusqu’à quatre variantes selon la capacité, la circulation, l’accès des personnes à mobilité réduite (PMR) et le compromis global.
- Sur le garage de démonstration, on obtient 22 à 24 places, dont deux PMR. On peut comparer les variantes avec l’assistant en français, puis exporter les plans DXF et le rapport PDF.
- Pour garder un résultat sur ce poste, cliquez sur **Enregistrer l’étude**. Après un redémarrage, ouvrez **Historique local** pour retrouver les indicateurs et télécharger le JSON.

La V2 a été développée avec l’aide de Codex. Les résultats dépendent du plan. Les dimensions et la conformité restent à valider par un professionnel. [Guide de démonstration](Projet%2013%20-%20Application/README.md)

## Répartition de la V3

Sur GitHub, `main` contient la version commune, les tests, les plans et les documents. Une **branche** permet de travailler sans changer `main`. Les cinq branches de travail existent déjà. Chaque **issue** décrit une tâche et les vérifications attendues.

| Responsable | Branche | Travail à livrer | Issue |
| --- | --- | --- | --- |
| **elkassi** | [`backend`](https://github.com/elkassi/parking-optimization-ai/tree/backend) | Sauvegarder et retrouver une analyse avec FastAPI et SQLite. Puis versionner les jeux de plans avec DVC. | [#1](https://github.com/elkassi/parking-optimization-ai/issues/1) et [#2](https://github.com/elkassi/parking-optimization-ai/issues/2) |
| **saraak13** | [`opencv`](https://github.com/elkassi/parking-optimization-ai/tree/opencv) | Annoter les 12 objets du plan de test. Compter les détections correctes, erronées et manquées avec et sans OpenCV. | [#3](https://github.com/elkassi/parking-optimization-ai/issues/3) |
| **haitham200444** | [`ortools`](https://github.com/elkassi/parking-optimization-ai/tree/ortools) | Comparer les essais à 45°, 60° et 90° sur le même garage. Vérifier les places, les accès PMR et le temps de calcul. | [#4](https://github.com/elkassi/parking-optimization-ai/issues/4) |
| **maissae403** | [`mlflow`](https://github.com/elkassi/parking-optimization-ai/tree/mlflow) | Enregistrer et comparer les essais dans MLflow. Commencer avec les résultats V2, puis intégrer les mesures OpenCV et OR-Tools. | [#6](https://github.com/elkassi/parking-optimization-ai/issues/6) |
| **ayadkiouak** | [`frontend`](https://github.com/elkassi/parking-optimization-ai/tree/frontend) | Permettre d’exporter uniquement les variantes sélectionnées dans Streamlit. Vérifier que le PDF et les DXF correspondent à l’écran. | [#5](https://github.com/elkassi/parking-optimization-ai/issues/5) |

## Comment travailler et publier sur GitHub

### 1. Récupérer le projet une seule fois

Installez Git et Python 3.11 ou plus récent. Dans PowerShell, récupérez le dépôt. Si vous l’avez déjà cloné, ouvrez son dossier et passez à l’étape 2.

```powershell
git clone https://github.com/elkassi/parking-optimization-ai.git
cd parking-optimization-ai
```

### 2. Passer sur votre branche avant de modifier les fichiers

Exemple pour **saraak13**. Remplacez `opencv` par votre branche. Depuis le dossier du dépôt, lancez ces commandes au début de chaque séance.

```powershell
git fetch origin
git switch opencv
git pull --ff-only
git status
```

Vérifiez le nom de la branche affichée. Utilisez votre propre compte GitHub et [configurez votre identité Git](CONTRIBUTING.md#1-préparer-son-poste-une-seule-fois) pour que vos commits portent votre nom.

### 3. Lancer et tester

Sous Windows, ouvrez **Projet 13 - Application** et double-cliquez sur **Demarrer.bat**. Gardez la fenêtre ouverte et consultez [l’application locale](http://127.0.0.1:8515). Après vos modifications, [lancez les tests](CONTRIBUTING.md#3-tester-son-travail).

### 4. Enregistrer et envoyer vos modifications

Un **commit** enregistre vos changements sur votre ordinateur. Un **push** les envoie sur GitHub. Adaptez le fichier et le message de cet exemple. Répétez `git add` pour chaque fichier utile.

```powershell
git status
git add -- "Projet 13 - Application/tests/test_vision.py"
git diff --cached
git commit -m "Tester la détection d’un obstacle en double"
git push
```

**Le dépôt est public.** Gardez les mots de passe, les bases locales et les plans confidentiels hors du dépôt.

### 5. Proposer le changement à l’équipe

Dans [Pull requests](https://github.com/elkassi/parking-optimization-ai/pulls), cliquez sur **New pull request**. Choisissez **base** = `main` et **compare** = votre branche. Décrivez le changement, les tests et l’issue concernée. Écrivez `Closes #3` si la tâche 3 est terminée.

Le professeur peut y consulter les commits et les fichiers modifiés. La fusion intègre ensuite le travail dans `main`. **Publiez uniquement sur votre branche.**

## Suivi MLflow (Issue #6)

Depuis le dossier `Projet 13 - Application` :

```
python evaluer_vision.py
python comparer_ortools.py
python suivi_mlflow.py
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

Puis ouvrir http://127.0.0.1:5000.

Expériences enregistrées :
- `p13-reference-v2` : résultats de référence V2 (45°, 60°, 90°)
- `p13-detection-opencv` : évaluation OpenCV (précision, rappel, F1)
- `p13-optimisation-ortools` : comparaison OR-Tools (capacité, PMR, temps de calcul)

Test avec stockage temporaire :

```
python suivi_mlflow.py --tracking-uri sqlite:///C:/temp/mlflow_test.db
```

Le suivi est optionnel : si MLflow est absent ou indisponible, le script
affiche un avertissement et l'application V2 fonctionne normalement.
