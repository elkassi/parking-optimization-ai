# Contribuer au projet 13

Retrouvez votre branche dans le [README](README.md) et les critères de votre tâche dans la [feuille de route V3](ROADMAP.md). L’exemple suit la branche `opencv` et la [tâche #3](https://github.com/elkassi/parking-optimization-ai/issues/3). Adaptez la branche, les fichiers et le numéro à votre travail.

## 1. Préparer son poste une seule fois

Acceptez l’invitation GitHub avec votre propre compte pour pouvoir publier vos changements. Sous Windows, ouvrez PowerShell. Si le dépôt est déjà cloné, ouvrez son dossier et passez directement au réglage de votre identité.

```powershell
git clone https://github.com/elkassi/parking-optimization-ai.git
cd parking-optimization-ai
```

Dans [GitHub → Settings → Emails](https://github.com/settings/emails), copiez votre adresse privée se terminant par `@users.noreply.github.com`. Les commandes suivantes vous demandent votre identifiant et cette adresse pour associer vos commits à votre compte. Elles s’appliquent uniquement à ce dépôt.

```powershell
git config --local user.name (Read-Host "Votre identifiant GitHub")
git config --local user.email (Read-Host "Votre adresse GitHub noreply")
git config user.name
git config user.email
```

## 2. Rejoindre sa branche avant chaque séance

À la racine du dépôt, lancez `git status`. S’il reste des modifications, sauvegardez-les sur la bonne branche avant de continuer.

```powershell
git fetch origin
git switch opencv
git pull --ff-only
git status -sb
```

La branche existe déjà sur GitHub. Au premier passage, Git configure le suivi de `origin/opencv`. Vérifiez que la dernière commande affiche `opencv...origin/opencv` avant de modifier les fichiers.

## 3. Tester son travail

Lancez une première fois `Demarrer.bat` dans le dossier de l’application pour préparer Python. Puis, depuis la racine du dépôt, exécutez les tests. Les commandes `ensurepip` et `pip install` servent uniquement au premier lancement.

```powershell
cd "Projet 13 - Application"
.\.venv\Scripts\python.exe -m ensurepip --upgrade
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
cd ..
```

Conservez le bilan des tests pour la demande de fusion. Le test DWG peut être ignoré si LibreDWG est absent.

## 4. Publier une modification

Faites un petit commit par changement cohérent. Dans cet exemple, on ajoute un test de détection et on vérifie son contenu avant de l’enregistrer.

```powershell
git status -sb
git add -- "Projet 13 - Application/tests/test_vision.py"
git diff --cached
git commit -m "Tester le comptage des détections en double"
git push
```

Si GitHub demande une connexion, utilisez votre propre compte. Si un collègue a publié entre-temps et que Git refuse l’envoi, coordonnez-vous pour intégrer ses changements sans forcer le push.

## 5. Proposer la fusion dans `main`

1. Sur GitHub, ouvrez **Pull requests → New pull request**. Sélectionnez `main` dans **base** et `opencv` dans **compare**. Les prochains push sur la même branche mettront à jour la demande ouverte.
2. Décrivez le changement, le plan testé et le résultat des tests. Écrivez `Refs #3` si la tâche avance ou `Closes #3` si tous ses critères sont remplis.
3. Après vérification, utilisez **Create a merge commit** pour conserver les commits de chacun. **Gardez la branche après la fusion** pour la prochaine séance.

Le dépôt est public. Gardez les clés, bases locales, archives et dessins confidentiels hors du dépôt.
