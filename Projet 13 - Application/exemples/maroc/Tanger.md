# Tanger — trois emprises de parkings pour les essais

Les trois polygones proviennent de la carte OpenStreetMap. La catégorie **amenity=parking** est renseignée dans les trois cas. Les noms des secteurs ont été ajoutés pour repérer chaque emplacement et ne constituent pas des dénominations commerciales. Chaque DXF représente le seul contour au sol, sans identification d’un étage.

| Fichier | Secteur indicatif | Objet OpenStreetMap | Sommets | Aire approximative |
| --- | --- | --- | ---: | ---: |
| T01_Rue_Angleterre.dxf | Rue d’Angleterre, près du Grand Socco | [307233052, v3](https://www.openstreetmap.org/way/307233052) | 6 | 1 585 m² |
| T02_Malabata.dxf | Malabata, avenue Mohammed VI, secteur du parc Villa Harris | [1110427327, v2](https://www.openstreetmap.org/way/1110427327) | 4 | 4 588 m² |
| T03_Zone_sportive.dxf | Secteur de la cité sportive, à proximité du stade Ahmed Al Zaidi | [1326295413, v2](https://www.openstreetmap.org/way/1326295413) | 11 | 6 218 m² |

## Provenance et licence

© les contributeurs d’OpenStreetMap. Source et attribution à conserver lors de la diffusion des données et des figures dérivées, https://www.openstreetmap.org/copyright. Les données géographiques et les contours adaptés de ce lot sont mis à disposition sous [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/).

Le fichier **contours_osm.geojson** conserve les coordonnées WGS84 originales des trois emprises, les attributs cartographiques, les versions et les liens directs vers les objets et l’API publique OSM. Les coordonnées et l’ordre des nœuds ont été recoupés sur les réponses individuelles de l’API pour les trois objets. Les versions plus récentes en ligne peuvent différer. **inventaire.json** documente les transformations et les empreintes SHA-256 des DXF fournis.

## Méthode et utilisation

La conversion des longitudes et latitudes en mètres repose sur les rayons de courbure de l’ellipsoïde WGS84 au centre de chaque polygone. Le contour est ensuite tourné pour aligner le grand axe de son rectangle englobant minimal sur l’horizontale, puis déplacé vers une origine locale. La rotation est documentée dans l’inventaire. Les coordonnées sont arrondies au millimètre pour l’export, sans garantie de précision du relevé initial. Tous les sommets sont conservés. Le DXF n’est pas géoréférencé.

Dans l’application, utiliser **Importer mon plan** et garder les unités automatiques. Les trois fichiers sont des DXF R2010 en mètres avec un seul contour fermé sur le calque **EMPRISE**. La lecture par le module de l’application et l’audit ezdxf ont réussi. Pour comparer les moteurs, employer exactement le même fichier et les mêmes réglages de part et d’autre.

Pour reproduire la conversion hors ligne dans une copie du lot, utiliser le Python de l’application avec le dossier Projet 13 - Application sur PYTHONPATH et exécuter **generer_tanger.py**. La régénération remplace les DXF et actualise leurs empreintes car ezdxf peut modifier les métadonnées. Conserver les fichiers de la campagne initiale pour les comparaisons historiques.

## Réserves

L’échelle, les accès réels, les voies de circulation, les obstacles, les pentes et les éléments de structure restent à vérifier sur un plan coté et sur site. Les accès générés par le moteur sont des hypothèses. Le champ cartographique capacity de T02 indique 100, mais aucune donnée vérifiée ne permet d’établir la méthode de comptage ni l’équivalence des contraintes. Aucun de ces trois cas ne fournit une capacité manuelle de référence ou un plan de sous-sol annoté.

Dimensions et conformité à faire valider par un professionnel.
