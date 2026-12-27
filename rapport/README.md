# Parkform · Rapport collaboratif V2

**[Lire le rapport intégré](apercu/Parkform.pdf)** · [Fichier maître](main.tex) · [Sources PlantUML](diagrammes/) · [Code étudié au commit 9017903](https://github.com/elkassi/parking-optimization-ai/tree/9017903)

Les cinq chapitres ont déjà un texte de départ, une introduction et une conclusion. Le PDF est une version de travail commune. Chacun vérifie et développe les passages liés à son domaine dans plusieurs chapitres. Les contributions peuvent arriver dans n'importe quel ordre.

## 1. Commencer par son prompt

**Pour Gemini dans Antigravity**, ouvrir un dossier vide en dehors de la copie de l'application. Cliquer sur son prénom ci-dessous, copier le fichier entier puis le coller dans la conversation avec Gemini. Le prompt contient les contrôles du poste, la récupération de la bonne branche, les fichiers autorisés, la compilation et la remise. Si une copie de rédaction existe déjà, indiquer son chemin. Ne pas lancer en même temps une deuxième installation manuelle.

| Prompt individuel | Branche déjà créée | Chapitres | Contribution à vérifier et développer |
|---|---|---|---|
| [Noureddine El Kassi](prompts/noureddine.txt) | `redaction-noureddine` | 1, 2, 4, 5 | Besoins, architecture, classes, séquence globale, API, SQLite, DVC et validation |
| [Sara Akrouh](prompts/sara.txt) | `redaction-sara` | 2, 3, 4, 5 | Reconnaissance, OpenCV, classification, intégration et évaluation du modèle |
| [Haitham Azemmour](prompts/haitham.txt) | `redaction-haitham` | 2, 3, 4, 5 | Optimisation, accès, OR-Tools, essais multi-allées et circulation |
| [Maissae El Hilal](prompts/maissae.txt) | `redaction-maissae` | 2, 4, 5 | Architecture MLOps, MLflow, traçabilité et protocole expérimental |
| [Aya Dkiouak](prompts/aya.txt) | `redaction-aya` | 2, 4, 5 | Cas d'utilisation, interfaces, assistant et contrôle des exports |

## 2. Comprendre la répartition

Dans le chapitre 2, les sections 2.1 et 2.9 sont communes. La structure est fixée dans [02-conception.tex](chapitres/02-conception.tex).

| Section | Responsable | Fichier dans `sections/` |
|---|---|---|
| 2.2 Architecture | Noureddine | `noureddine-architecture.tex` |
| 2.3 Cas d'utilisation | Aya | `aya-cas.tex` |
| 2.4 Classes et données | Noureddine | `noureddine-donnees.tex` |
| 2.5 Reconnaissance | Sara | `sara-conception.tex` |
| 2.6 Optimisation | Haitham | `haitham-conception.tex` |
| 2.7 MLOps | Maissae | `maissae-mlops.tex` |
| 2.8 Séquence globale | Noureddine | `noureddine-sequence.tex` |

Si Noureddine termine la section 2.4 avant Aya, la section 2.3 conserve son contenu actuel. LaTeX ajuste les pages et les renvois. Aya peut travailler en parallèle sur sa copie. Après la première fusion, sa branche peut encore afficher le texte initial de Noureddine. Cela est normal. Une pull request qui ne modifie que les fichiers d'Aya laisse ceux de Noureddine intacts. Ne pas copier le dossier entier d'une branche sur une autre.

Les fichiers communs `main.tex`, `style.tex`, `equipe.tex`, `chapitres/`, `liminaires/`, les scripts, les captures de départ et l'aperçu sont gérés séparément par le coordinateur après revue. Les fichiers personnels sont énumérés dans les prompts. Les titres et numéros sont automatiques. Pour développer une section de conception, utiliser des sous-sections sans renuméroter les sections existantes.

## 3. Installer et compiler sous Windows

Ces indications servent aussi de procédure manuelle si l'assistant ne peut pas agir sur le poste. **Git et une distribution LaTeX avec pdfLaTeX suffisent pour le rapport.** Les huit diagrammes vectoriels et les quatre captures d'écran sont fournis. Il n'est pas nécessaire d'installer les dépendances Python de l'application, Java, Docker ou MLflow pour lire et compiler la maquette.

1. Vérifier `Get-Command git,winget,pdflatex,code,antigravity -ErrorAction SilentlyContinue` dans PowerShell. Vérifier aussi le menu Démarrer. Installer seulement les outils manquants, avec l'accord de la personne qui utilise le poste.
2. Utiliser [Git pour Windows](https://git-scm.com/download/win) et [MiKTeX](https://miktex.org/download). Choisir l'installation par utilisateur si nécessaire. Garder une distribution TeX Live existante si elle fonctionne. Fermer et rouvrir PowerShell après installation.
3. Antigravity peut servir d'éditeur. Pour la prévisualisation intégrée sous [VS Code](https://code.visualstudio.com/), utiliser l'extension [LaTeX Workshop](https://marketplace.visualstudio.com/items?itemName=James-Yu.latex-workshop). Les commandes d'installation exactes figurent dans chaque prompt.
4. Depuis un dossier parent extérieur au dépôt, cloner sa branche. Exemple pour Sara, à adapter aux noms du tableau. Si le dossier existe, reprendre la copie après vérification de sa branche et de son état.

```powershell
git clone --branch redaction-sara https://github.com/elkassi/parking-optimization-ai.git Parkform-sara
Set-Location .\Parkform-sara
git status -sb
Set-Location .\rapport
.\diagnostic.cmd
.\compiler.cmd
```

Le premier lancement peut proposer des paquets LaTeX manquants. Vérifier la demande de MiKTeX, ajouter les paquets requis et relancer la compilation. Ceux-ci comprennent notamment Babel français et anglais, Latin Modern, microtype, geometry, graphicx, booktabs, tabularx, amsmath, fancyhdr, titlesec, caption, PGF/TikZ pour le graphique chiffré et hyperref. Aucun service distant de compilation n'est requis.

**Dans VS Code**, lancer `.\ouvrir.cmd` depuis `rapport`. Dans `main.tex`, utiliser **Ctrl+Alt+V** pour afficher le PDF à droite, puis ouvrir sa section à gauche. **Ctrl+S** déclenche la compilation. **Ctrl+Alt+B** relance la recette et **Ctrl+Alt+J** rejoint le passage correspondant dans le PDF. Conserver la première ligne de chaque section qui indique le fichier maître. Dans Antigravity, ouvrir `main.pdf` à côté de la section ou dans un lecteur externe et relancer `.\compiler.cmd` après une modification.

Le fichier `main.pdf` est la copie locale actualisée. L'aperçu `apercu/Parkform.pdf` est un instantané du rapport commun. Il ne change pas lorsqu'on enregistre une section.

## 4. Modifier un diagramme

La [notice PlantUML](diagrammes/README.md) détaille l'installation facultative et les commandes. Modifier uniquement son propre fichier `.puml` et produire son PDF correspondant. Les graphiques de mesures et les captures de l'application ont une fonction différente des diagrammes de conception. Aucune image générée par IA n'est nécessaire.

## 5. Rédiger et relire

- Employer un français académique cohérent. Expliquer les décisions par leurs effets sur le cas étudié. Les auteurs figurent sur la couverture. Dans le corps, décrire le système et les résultats sans phrases attribuant les fonctions aux membres.
- Distinguer les données synthétiques, les plans de cours et les contours adaptés. Conserver la provenance, la révision et les unités des mesures. Une procédure de vérification à exécuter ne constitue pas un essai réussi. La validation professionnelle des dimensions et de la conformité reste nécessaire.
- Introduire chaque figure, lui donner une légende et un identifiant unique, puis expliquer ce que le lecteur doit en déduire. Éviter toute répétition. Une figure peut être réduite ou déplacée tant que ses libellés restent lisibles.
- Compiler avant et après les modifications. Lire `main.log`, puis relire les pages modifiées et les pages voisines à taille réelle. Corriger les grands blancs, légendes isolées, titres en pied de page et débordements. Ne pas tricher avec les marges, des espaces négatifs ou des paragraphes de remplissage.
- Avec Python et PyMuPDF, exécuter `python verifier_pages.py` depuis `rapport`. Le contrôle facultatif signale les blancs supérieurs à 30 mm au-dessus de la marge basse hors couverture, les renvois suspects et les débordements. Il complète la relecture visuelle.

## 6. Remettre uniquement son travail

Revenir à la racine de la copie du rapport. Vérifier sa branche et les différences. Exemple limité à un fichier relu par Sara.

```powershell
Set-Location ..
git status -sb
git diff --check
git diff -- rapport/sections/sara-vision.tex
git add -- rapport/sections/sara-vision.tex
git diff --cached --name-only
git diff --cached --check
git commit -m "Rapport - expliquer le seuil de décision du classifieur"
git push origin redaction-sara
```

Ajouter par chemin exact les autres fichiers réellement modifiés dans son périmètre, y compris la paire source et PDF d'un diagramme modifié. Exclure `main.pdf`, les fichiers auxiliaires et tout secret. Utiliser son propre compte GitHub et relire avant de publier.

Sur GitHub, choisir **base = rapport** et **compare = sa branche redaction-prenom**. Vérifier ces deux menus, ouvrir la pull request et envoyer son lien à Noureddine. Ne rien fusionner. Si une divergence, un conflit ou une branche manquante est signalé, conserver le travail et contacter le coordinateur. Aucune contribution au rapport ne doit cibler `main` ou les branches applicatives.
