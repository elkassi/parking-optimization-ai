# Parkform · Étude de parking

## Ouvrir l’application sous Windows

1. Installez Python 3.11 ou plus récent si nécessaire. Python 3.13 est recommandé. Conservez tous les fichiers du projet ensemble.
2. Double-cliquez sur **Ouvrir Parkform.bat**. Au premier lancement, une connexion Internet est nécessaire si le lanceur doit installer les bibliothèques Python dans `.venv`.
3. Le navigateur ouvre [Parkform sur ce poste](http://127.0.0.1:8517/). Gardez la console ouverte. Un deuxième double-clic rouvre la session en cours.
4. Essayez **Garage annoté**, comparez les variantes et exportez votre sélection. Pour étudier votre propre dessin, importez un DXF. Le format DWG nécessite aussi [LibreDWG](Installer%20DWG.ps1).

Pensez à enregistrer ou à exporter l’étude avant d’arrêter le serveur avec **Ctrl+C** dans la console. Les calculs en mémoire expirent à l’arrêt. Faites valider les dimensions et la conformité du plan par un professionnel.

Si le navigateur ne s’ouvre pas, vérifiez les messages de la console et ouvrez [l’adresse locale](http://127.0.0.1:8517/) dès que le serveur est prêt. Pour utiliser l’ancienne interface Streamlit, lancez **Demarrer.bat** et ouvrez [le port 8515](http://127.0.0.1:8515/). Le [guide du projet](README.md) décrit aussi les outils de suivi facultatifs.

## Parcours de démonstration

1. **Conception** s’ouvre sur l’emprise adaptée de la rue d’Angleterre à Tanger. Basculez entre la maquette 3D et le plan 2D. Faites glisser pour tourner, utilisez Maj et le glissement pour déplacer, puis la molette pour zoomer. Un survol ou un appui sur une place indique son numéro, ses dimensions et son angle.
2. **Comparaison** montre les résultats issus du même dessin. L’exemple initial comporte 51 places en A et 49 en B. Les deux places en moins donnent un gain de 9,3 points sur l’indice de circulation. Cet indice mesure des propriétés géométriques. Il ne constitue pas une simulation du trafic.
3. Cliquez sur le nom du plan en haut à gauche et choisissez **Détection OpenCV**. Dans **Analyse**, utilisez **Comparer avec et sans OpenCV**. Les éléments en orange sont des hypothèses à vérifier. Seul le dessin annoté fourni permet de mesurer ici les détections correctes, erronées et manquées.
4. Dans **Conception**, ouvrez **Assistant** et choisissez « Prévoir 3 places PMR ». Le minimum passe à trois. L’assistant reconnaît des commandes en français. Vérifiez vos paramètres, puis choisissez **Générer les variantes** pour lancer le solveur. Les variantes A à D privilégient respectivement la capacité, la circulation, la proximité des accès PMR et un compromis.
5. Pour tester le sujet du cours, choisissez **Importer mon plan**, puis le fichier `exemples/terrain-exemple.dxf`. Choisissez l’unité si elle manque et vérifiez l’affectation des calques. L’ouverture montre le contour. Lancez la génération pour obtenir des implantations.
6. **Exporter** produit le PDF, les données JSON, le DXF individuel ou un dossier ZIP pour les variantes cochées. **Enregistrer** conserve l’étude dans SQLite et déclenche le suivi MLflow si le module est disponible. **Données et versions** affiche l’état local du jeu DVC et de la base. L’icône d’historique permet de relire une archive et de télécharger son JSON. Pour les autres formats, exportez avant de quitter l’étude.

### Ce que montre la maquette

Le [catalogue de 23 dessins](recette/README.md) comprend huit cas précalculés. Les autres s’ouvrent en aperçu, puis le bouton **Générer les variantes** lance le calcul. Un DWG nécessite le convertisseur local. Rechercher **Mghogha** pour accéder aux deux sous-sols estimés de Tanger. Pour actualiser les références après un changement du moteur, utilisez par exemple `python studio_snapshot.py t01` dans l’environnement du projet.

Les places, allées et cheminements proviennent de la géométrie calculée sur un niveau 2D. Les arbres, voitures, rues voisines, volumes bâtis et hauteurs sont illustratifs. Le menu **Calques** permet de masquer le décor. Les accès proposés sur une simple emprise doivent être contrôlés sur le plan réel. Dans **Réglages avancés**, l’option **Accès adaptatif** (désactivée par défaut) teste un chemin de raccordement rectiligne ou en virage (gabarit 1,90 × 4,70 m, marge latérale 0,30 m, largeur utile ≥ 2,50 m, rayon d’axe ≥ 5,00 m avec surlargeur de balayage avant) ainsi qu’une zone de manœuvre réservée entre un seuil étroit et une allée intérieure à pleine largeur, sans valider les pentes ; un monte-voitures dont la plateforme ou le dégagement n’est pas documenté renvoie « Étude spécifique requise ». Les résultats dépendent des angles et des voies testés et du temps de recherche. Ils ne garantissent ni un optimum global ni une conformité réglementaire.

## Reconstruire l’interface après modification

Les fichiers livrés dans `studio` permettent d’utiliser Parkform sans Node.js. Pour reconstruire le module JavaScript, installez Node.js avec npm et exécutez ces commandes depuis le dossier de l’application.

```shell
cd studio_src
npm ci
npm run build
```

Rechargez la page avec **Ctrl+F5**. Si un fichier statique comme `studio/index.html` manque, restaurez-le depuis le dépôt.

## Licences

L’interface utilise la police [Inter](studio/licenses/Inter.txt) (SIL OFL 1.1), les icônes [Lucide](studio/licenses/Lucide.txt) (ISC et MIT pour les éléments issus de Feather) et [Three.js](studio/licenses/Three.txt) (MIT) pour la 3D. [esbuild](studio/licenses/esbuild.txt) (MIT) assemble les fichiers. Conservez ces notices lors de la redistribution.
