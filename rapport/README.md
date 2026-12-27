# Rapport Parkform · Projet 13

**[Lire la première version PDF](apercu/Parkform.pdf)** · [Source principale](main.tex) · [Répartition et prompts](prompts/)

Le rapport est rédigé en français, au format A4, sous LaTeX. Cette version de travail s’appuie sur le code de l’application au commit [9017903](https://github.com/elkassi/parking-optimization-ai/tree/9017903). Les valeurs des campagnes archivées et les observations faites dans l’interface ont des origines distinctes. Conserver cette distinction lors des ajouts.

## Répartition proposée

| Membre | Responsabilité | Chapitres | Prompt à copier dans Gemini, Antigravity ou Codex |
|---|---|---|---|
| Noureddine El Kassi | Backend, données et coordination | 1, 2, 4 | [noureddine.txt](prompts/noureddine.txt) |
| Sara Akrouh | Vision et apprentissage automatique | 3 et 5 | [sara.txt](prompts/sara.txt) |
| Haitham Azemmour | Optimisation et comparaison des moteurs | 3 et 5 | [haitham.txt](prompts/haitham.txt) |
| Maissae El Hilal | MLflow, suivi et protocole expérimental | 2, 4 et 5 | [maissae.txt](prompts/maissae.txt) |
| Aya Dkiouak | Interfaces et parcours de recette | 4 et 5 | [aya.txt](prompts/aya.txt) |

Chaque membre travaille dans les fichiers `sections/prenom-*.tex` qui existent déjà et ajoute ses nouvelles figures dans `figures/prenom/`. Les chapitres rassemblent ces sections par thème. Les quatre captures initiales dans `figures/interface/` restent communes. Noureddine assure la coordination des fichiers partagés et la validation finale de la couverture, du sommaire, des références et de la pagination.

## Démarrer sans modifier son travail sur l’application

Depuis un dossier parent, cloner une copie réservée au rapport. Remplacer `sara` dans l’exemple par son prénom en minuscules sans accent, parmi `noureddine`, `sara`, `haitham`, `maissae` et `aya`.

```powershell
git clone --branch rapport https://github.com/elkassi/parking-optimization-ai.git Parkform-rapport
cd Parkform-rapport
git switch --no-track -c redaction-sara origin/rapport
code -n rapport rapport/main.tex
```

Pour reprendre une branche déjà publiée, utiliser `git fetch origin` puis `git switch redaction-sara` dans la copie réservée au rapport. Vérifier `git status -sb` avant toute modification. Les permissions du dépôt existant s’appliquent aussi à ces branches.

## Voir le code et le PDF côte à côte

Sous Windows, le double-clic sur `ouvrir.cmd` prépare un premier PDF si nécessaire et ouvre le bon dossier dans VS Code. Une fois dans `main.tex`, utiliser **Ctrl+Alt+V**.

1. Ouvrir le **dossier rapport** dans VS Code afin de charger ses réglages. Utiliser MiKTeX ou TeX Live avec pdfLaTeX et l’extension **LaTeX Workshop** de James Yu. MkDocs n’intervient pas dans ce projet.
2. Depuis `main.tex`, lancer **Ctrl+Alt+B**. La recette locale exécute deux passes pour actualiser le sommaire et les renvois. Avec MiKTeX, installer les paquets LaTeX manquants si le gestionnaire le propose.
3. Dans le fichier source, utiliser **Ctrl+Alt+V** pour afficher le PDF à droite. **Ctrl+S** relance la compilation après une modification. **Ctrl+Alt+J** rejoint dans le PDF la position du curseur dans le code.
4. Ouvrir sa section à gauche. Conserver sa première ligne `% !TeX root = ../main.tex`. Pour compiler sans extension sous Windows, exécuter `.\compiler.cmd` depuis `rapport`. Dans Antigravity, ouvrir le projet entier pour permettre la vérification des affirmations dans les sources de l’application.

## Règles de rédaction et de mise en page

- Relier une hypothèse à un exemple, puis expliquer ce que montrent les chiffres. Ne jamais inventer de mesure, de référence ou de contribution. Une vérification prévue et un essai exécuté doivent être identifiables.
- Donner à chaque illustration une légende, un identifiant unique et une explication. Privilégier les diagrammes vectoriels et les captures nettes, sans données personnelles.
- Relire chaque page touchée et ses voisines à taille réelle. Éviter les grands blancs, les titres en bas de page, les images illisibles et les légendes isolées. Déplacer une figure, reprendre une explication utile ou réorganiser le texte avant de modifier les dimensions. Conserver les marges, le pied de page et les respirations typographiques. Ne pas remplir avec du texte artificiel.
- Après deux compilations, lire `main.log`. Pour un contrôle facultatif, installer PyMuPDF dans un environnement Python puis exécuter `python verifier_pages.py`. Le script signale notamment les vides supérieurs à 30 mm au-dessus de la marge basse, hors couverture. Une relecture humaine reste nécessaire.
- Comparer les chiffres aux fichiers du répertoire `Projet 13 - Application/recette`. Le chapitre 4 présente Streamlit et Parkform avec les mêmes réglages du garage de 34 × 22 m. Le chapitre 5 distingue objets synthétiques, schémas estimés et contours de sites réels. La validation professionnelle reste indispensable.

## Publier sa contribution après relecture

Exemple pour Sara, depuis la racine de cette copie. Adapter les chemins aux fichiers réellement modifiés. Inclure aussi les nouvelles images utiles si nécessaire.

```powershell
git status -sb
git diff --check
git add rapport/sections/sara-vision.tex rapport/sections/sara-resultats.tex
git diff --cached --stat
git commit -m "Rapport - préciser le protocole de détection et les résultats"
git push -u origin redaction-sara
```

Sur GitHub, ouvrir une pull request avec **base = rapport** et **compare = redaction-sara**. Vérifier ces deux menus avant la création. Le commit appartient à la personne qui a rédigé, vérifié et publié la modification avec son propre compte. La fusion est réservée à la revue collective. Ne rien envoyer sur `main` ou les branches applicatives pour ce travail.

Le fichier `main.pdf` est local et se régénère à chaque compilation. Seul le coordinateur actualise l’instantané `apercu/Parkform.pdf` après une revue. Les fichiers auxiliaires restent exclus de Git. L’habillage EMSI reprend les éléments graphiques fournis pour ce rapport. Les rapports d’exemple ne sont pas inclus.
