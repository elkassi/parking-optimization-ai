# Contribuer au projet 13

Chaque membre utilise son propre compte GitHub. Après avoir accepté l’invitation, clonez le dépôt une seule fois. Si vous êtes déjà dans le dossier de travail connecté à GitHub, passez directement au choix de la tâche.

```powershell
git clone https://github.com/elkassi/parking-optimization-ai.git
cd parking-optimization-ai
```

## Choisir une tâche

1. Consultez la [feuille de route V3](ROADMAP.md). Ouvrez ou choisissez une issue et indiquez ce que vous prenez en charge.
2. Vérifiez votre identité avec `git config user.name` et `git config user.email`. Utilisez une adresse associée à votre compte GitHub ou votre adresse privée GitHub disponible dans [Emails](https://github.com/settings/emails).
3. Depuis une copie propre de `main`, créez une branche courte et descriptive. Cet exemple concerne la première tâche.

```powershell
git switch main
git pull --ff-only
git switch -c feature/historique-analyses
```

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

Vérifiez les fichiers avec `git status`. Ajoutez uniquement les fichiers que vous avez modifiés pour la tâche. Adaptez les chemins et le message à votre travail réel.

```powershell
git add -- "Projet 13 - Application/parking_api.py" "Projet 13 - Application/tests/test_historique.py"
git diff --cached
git commit -m "Enregistrer les analyses et tester leur relecture"
git push -u origin HEAD
```

Sur GitHub, ouvrez une pull request vers `main` et reliez-la à l’issue. Ajoutez le résultat des tests et une capture si l’interface change. Si vous travaillez seul, vous pouvez fusionner votre demande après vérification.

Gardez les clés, fichiers de configuration privés, bases locales, archives et dessins confidentiels hors du dépôt. Lorsqu’un nouveau plan est nécessaire pour un test, privilégiez un exemple synthétique.
