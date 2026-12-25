# Six dessins synthétiques pour les essais V3

Les six géométries sont originales et définies à la main dans **generer.py**. Elles permettent de tester la lecture des unités, des emprises, des obstacles et des accès sur des cas différents. Aucun dessin ne représente un bâtiment construit. Aucun n’a fait l’objet d’une validation professionnelle ou d’un comptage manuel de places. Ce lot complète les essais techniques. Le sous-sol réel annoté requis au § 11.8 reste à documenter séparément.

| Dessin | DXF | Unité source | Aire de l’emprise | Particularité |
| --- | --- | --- | ---: | --- |
| S01 | R2000 | m | 520 m² | Traversée horizontale, colonnes rondes et porte d’escalier |
| S02 | R2004 | cm | 579 m² | Aile en L, traversée verticale, ascenseur et poteaux carrés |
| S03 | R2007 | mm | 528 m² | Terrain trapézoïdal, une seule entrée automobile, réserve oblique |
| S04 | R2010 | m | 648 m² | Cour en U, deux accès piétons et rampe exclue |
| S05 | R2013 | cm | 646,5 m² | Angles coupés, portails décalés et voie à dévier |
| S06 | R2018 | mm | 603 m² | Emprise en T, entrée au sud et coordonnées négatives |

## Vérification

Dans l’application, choisissez **Importer mon plan** et ouvrez un DXF. Gardez les unités automatiques, deux places PMR minimum et les autres réglages par défaut. Les calques indiquent directement le rôle de chaque objet. Ces dessins ne mesurent donc pas la capacité d’OpenCV à interpréter des calques anonymes.

**annotations.json** contient les empreintes SHA-256, les unités de chaque fichier, les limites, les superficies et les objets attendus, accès compris. Les coordonnées des annotations sont en mètres. Les quatre valeurs de chaque emprise indiquent dans l’ordre les abscisse et ordonnée minimales puis maximales. Les éléments sont associés à leur identifiant DXF. La valeur nulle de **capacite_manuelle** indique une référence absente.

**controle_lecture.txt** consigne les vérifications de lecture avec le moteur de la branche integration-v3. Le contrôle rapproche les annotations et les entités relues par **parking.cad.load_plan**, puis vérifie les unités, l’aire, les dimensions et le classement. Il est indépendant du lancement de l’optimisation et ne garantit ni la faisabilité des manœuvres ni la conformité d’une implantation.

Depuis ce dossier, sous PowerShell, adaptez le premier chemin si le dépôt est ailleurs.

~~~powershell
$app = (Resolve-Path "..\..").Path
& "$app\.venv\Scripts\python.exe" ".\generer.py" --app "$app" --verifier-seulement
~~~

Pour reconstruire les six dessins et les annotations dans ce dossier, retirez l’option **--verifier-seulement**. L’environnement de génération utilise ezdxf 1.4.5 et Shapely. Toute régénération remplace les six DXF et leur fichier d’annotations.
