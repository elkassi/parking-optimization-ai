# Contribuer au projet 13

Chaque membre utilise son propre compte GitHub. Après avoir accepté l’invitation, clonez le dépôt une seule fois. Si vous êtes déjà dans le dossier de travail connecté à GitHub, passez directement au choix de la tâche.

```powershell
git clone https://github.com/elkassi/parking-optimization-ai.git
cd parking-optimization-ai
```

## Rejoindre une branche existante

La [feuille de route V3](ROADMAP.md) associe chaque tâche à l’une des cinq branches déjà créées sur GitHub — `backend`, `opencv`, `mlflow`, `ortools` et `frontend`. Indiquez dans l’issue ce que vous prenez en charge. Si vous partagez une branche, répartissez les fichiers à modifier avant de commencer.

Vérifiez votre identité avec `git config user.name` et `git config user.email`. Pour que GitHub associe vos commits à votre profil, utilisez une adresse liée à votre compte ou votre adresse privée GitHub disponible dans [Emails](https://github.com/settings/emails).

Depuis la racine du dépôt, remplacez `backend` par le nom de votre branche. Si `git status` indique des modifications en cours, sauvegardez-les sur la bonne branche avant de changer de tâche.

```powershell
git status
git fetch origin
git switch backend
git pull --ff-only
```

Au premier passage, `git switch backend` configure automatiquement le suivi de `origin/backend`. Répétez ces commandes avant chaque séance pour récupérer le travail de vos collègues.

## Vérifier le changement

Sous Windows, lancez une première fois `Demarrer.bat` depuis le dossier de l’application pour préparer Python. Puis, dans PowerShell à la racine du dépôt, exécutez les tests.

```powershell
cd "Projet 13 - Application"
.\.venv\Scripts\python.exe -m ensurepip --upgrade
.\.venv\Scripts\python.exe -m pip install pytest pypdf
.\.venv\Scripts\python.exe -m pytest -q
cd ..
```

Le test de conversion DWG peut être ignoré si LibreDWG est absent. Précisez les tests ignorés dans la demande de fusion. Pour un changement de calcul, indiquez le plan, les paramètres et les mesures avant et après.

## Publier son travail

Chaque membre publie ses propres commits. Vérifiez la branche et les fichiers avec `git status`. Dans cet exemple pour le backend, adaptez les chemins et le message à votre travail réel. Contrôlez les changements affichés par `git diff --cached` avant de valider.

```powershell
git add -- "Projet 13 - Application/parking_api.py" "Projet 13 - Application/tests/test_historique.py"
git diff --cached
git commit -m "Enregistrer les analyses et tester leur relecture"
git push
```

Si Git refuse l’envoi parce qu’un collègue a publié entre-temps, coordonnez-vous pour intégrer ses changements. Ne forcez jamais l’envoi sur une branche partagée.

Sur GitHub, ouvrez une **pull request** de votre branche vers `main` ou complétez celle déjà ouverte pour cette branche. Indiquez le numéro de l’issue, par exemple [#1](https://github.com/elkassi/parking-optimization-ai/issues/1) pour le backend, le résultat des tests et une capture si l’interface change. Après vérification, choisissez **Create a merge commit** pour conserver les commits de chaque auteur dans l’historique de `main`.

Gardez les clés, fichiers de configuration privés, bases locales, archives et dessins confidentiels hors du dépôt. Lorsqu’un nouveau plan est nécessaire pour un test, privilégiez un exemple synthétique.
