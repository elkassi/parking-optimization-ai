# Diagrammes de conception

Le rapport inclut huit PDF vectoriels produits localement à partir des sources PlantUML. Les sources et leurs rendus sont livrés ensemble. **Pour compiler le rapport ou modifier du texte, passer directement à `compiler.cmd`.** Les outils ci-dessous ne sont utiles que pour modifier un schéma.

## Première modification d'un diagramme

Depuis le dossier `rapport`, vérifier `java -version`, `python --version` et `python -c "import pymupdf"`. Le générateur a été testé sous Windows avec Java 21, PlantUML 1.2025.4 et PyMuPDF 1.28.2. Utiliser Python 3.10 ou plus récent, de préférence 3.12, et un JDK 17 ou 21. Les exemples utilisent le prénom de Sara.

Si des outils manquent, après accord, installer uniquement les composants nécessaires. Les commandes ci-dessous sont indépendantes.

```powershell
winget install --exact --id EclipseAdoptium.Temurin.21.JDK
winget install --exact --id Python.Python.3.12
```

Après installation, rouvrir PowerShell dans `rapport`. Si PyMuPDF manque, utiliser un environnement virtuel hors dépôt ou l'environnement de rédaction déjà préparé.

```powershell
python -m pip install PyMuPDF
python diagrammes/generer.py sara --installer
```

L'option `--installer` télécharge le JAR manquant depuis Maven Central et vérifie son empreinte SHA-256 avant son utilisation. Le fichier est mis en cache dans le profil utilisateur. Les dessins ne sont pas transmis à un service web. Les diagrammes déclarent leur propre mise en page et n'exigent pas d'installation séparée de Graphviz.

## Après modification

1. Modifier uniquement le texte PlantUML des fichiers à son prénom. Conserver le nom du fichier et les légendes déjà référencées. Employer des intitulés courts, un alignement clair, un fond blanc et des traits sobres.
2. Lancer les commandes suivantes en remplaçant `sara` par son prénom.

```powershell
python diagrammes/generer.py sara
.\compiler.cmd
python verifier_pages.py
```

3. Examiner les flèches, cardinalités et libellés dans le PDF final à taille A4. Chaque schéma est suivi de son interprétation. Relire le paragraphe si une relation a changé.
4. Ajouter au commit la source `.puml` modifiée et le PDF correspondant dans `diagrammes/pdf/`. Les PDF de schémas sont distincts du `main.pdf` local et de l'aperçu collectif. Ne pas versionner de JAR, de répertoire d'environnement ou de SVG temporaire.

## Coordination

La commande `python diagrammes/generer.py tous` est réservée à la régénération complète par le coordinateur. Le générateur place ses SVG dans un dossier temporaire et vérifie les huit rendus avant de remplacer les PDF correspondants. Les noms d'auteur servent à répartir les modifications du code source et n'apparaissent pas dans les légendes.

Le graphique quantitatif de circulation du chapitre 5 est tracé directement à partir des mesures par le code LaTeX du rapport. Les captures du chapitre 4 proviennent des interfaces effectivement exécutées.
