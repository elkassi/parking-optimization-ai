# Projet 13 · Analyse de plans et optimisation de parkings

**Cahier des charges V3.0 (édition intégrée du 27 décembre 2026)** — [Lire le PDF](Projet%2013%20-%20Recette%20v3/Cahier%20des%20charges%20-%20Projet%2013%20-%20v3.0.pdf) ou [ouvrir la version Word modifiable](Projet%2013%20-%20Recette%20v3/Cahier%20des%20charges%20-%20Projet%2013%20-%20v3.0.docx). Le périmètre figure page 2, les critères de recette pages 13 à 18 et la répartition des cinq branches page 20.

## Ouvrir Parkform

[Catalogue des 23 dessins et résultats des essais](Projet%2013%20-%20Application/recette/README.md) · [Consigne pour Haitham](Projet%2013%20-%20Application/PROMPT-HAITHAM.txt)

Dans cette copie du projet, double-cliquez sur [Ouvrir Parkform.bat](Projet%2013%20-%20Application/Ouvrir%20Parkform.bat) pour lancer l’espace de travail 2D et 3D sur [le port 8517](http://127.0.0.1:8517/). Le [guide de démonstration](Projet%2013%20-%20Application/PARKFORM.md) présente les calculs, les commandes et les limites de la maquette. Ce lanceur utilise le moteur Python commun du projet.

Pour la soutenance, **Ouvrir les deux interfaces.bat** lance simultanément Parkform (port 8517) et Streamlit (port 8515). **Verifier API.bat** montre les réponses HTTP 200, 401 et 429 sur une base temporaire. Consultez le [guide du backend](Projet%2013%20-%20Application/BACKEND.md) pour la démonstration SQLite et DVC, la clé API et Docker.

## Tester la version intégrée

La branche principale `main` réunit désormais les contributions intégrées et vérifiées de `backend`, `opencv`, `ortools`, `mlflow` et `frontend` (384 tests automatisés réussis). Chaque auteur conserve l’historique de ses commits.

Pour lancer la version complète sous Windows avec Git et Python 3.13 (3.12 minimum), ouvrez PowerShell dans un dossier libre :

```powershell
git clone https://github.com/elkassi/parking-optimization-ai.git
cd "parking-optimization-ai/Projet 13 - Application"
& ".\Ouvrir Parkform.bat"
```

Pour préparer également la synchronisation DVC, les comparaisons OR-Tools / OpenCV, le serveur MLflow local et l’interface Streamlit sur [le port 8515](http://127.0.0.1:8515), lancez `& ".\Lancer V3.bat"`. [Parcours de vérification et dépannage](Projet%2013%20-%20Application/README.md#tester-la-v3-intégrée).

[Voir la démo en PDF](Projet%2013%20-%20Recette%20v2/Resultats%20V2/Resultat%20attendu%20-%20Projet%2013.pdf) · [Cahier des charges V2](Projet%2013%20-%20Recette%20v2/Cahier%20des%20charges%20-%20Projet%2013%20-%20v2.0.pdf) · [Tâches GitHub](https://github.com/elkassi/parking-optimization-ai/issues) · [Critères de recette](ROADMAP.md)

## Repères de la version de référence V2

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

Installez Git et Python 3.12 ou plus récent. Dans PowerShell, récupérez le dépôt. Si vous l’avez déjà cloné, ouvrez son dossier et passez à l’étape 2.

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

Dans [Pull requests](https://github.com/elkassi/parking-optimization-ai/pulls), cliquez sur **New pull request**. Choisissez **base** = `integration-v3` et **compare** = votre branche. Décrivez le changement, les tests et l’issue concernée. Écrivez `Closes #3` si la tâche 3 est terminée.

Le professeur peut y consulter les commits et les fichiers modifiés. Après la recette, l’équipe décidera du passage dans `main`. **Publiez uniquement sur votre branche.**

## Suivi des essais

Dans [MLflow](http://127.0.0.1:5002), ouvrez **Experiments**. Les essais de référence sont distincts des calculs réalisés dans l'application.

| Expérience | Ce que l’on peut vérifier |
| --- | --- |
| `p13-etudes` | Un calcul par génération, puis son identifiant SQLite après l’enregistrement |
| `p13-modele-formes` | Versions, empreintes SHA-256, métriques et artefacts du classifieur Random Forest |
| `p13-detection-opencv` | La détection par classe et par mode sur le dessin annoté |
| `p13-reference-v2` | Les mesures V2 obtenues avec un pas de 0,50 m |
| `p13-optimisation-ortools` | Les essais à 45°, 60° et 90° avec un pas de 0,25 m |

Les données de travail et les historiques restent locaux. Consultez la [fiche MLflow](Projet%2013%20-%20Application/MLFLOW.md) et le [guide du backend](Projet%2013%20-%20Application/BACKEND.md) pour les détails.
