# Agadir, parking 2 à proximité du stade Adrar

**Le dessin est une emprise cartographique de stationnement.** Pour la comparaison avant et après, charger **Agadir_parking_2_OSM.dxf** en unité automatique. Le dessin contient une polyligne fermée de dix sommets sur le calque EMPRISE. Il s’agit d’un terrain identifié dans la région d’Agadir, au Maroc. Le libellé « 2 » provient de la carte.

## Origine

Données © les contributeurs d’OpenStreetMap, sous [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). [Attribution et droits](https://www.openstreetmap.org/copyright).

- [Objet OpenStreetMap 385412451](https://www.openstreetmap.org/way/385412451), version 8 du 29 mai 2026. La source indique « amenity=parking » et « name=2 ».
- [Extrait de l’API OSM](https://api.openstreetmap.org/api/0.6/way/385412451/full.json), collecté le 25 décembre 2026. Les données de géométrie et de version sont conservées dans **Agadir_OSM_385412451.json** sans données de compte des cartographes.
- [Localisation sur Mapcarta](https://mapcarta.com/fr/W385412451). Seuls les sommets fournis par OpenStreetMap servent au calcul.

Les données adaptées de cette emprise, y compris les coordonnées métriques dérivées, sont diffusées sous ODbL 1.0. Conserver les mentions de source et de licence avec le dessin. Pour une carte ou un extrait visuel, indiquer « © les contributeurs d’OpenStreetMap » et https://www.openstreetmap.org/copyright.

## Conversion et contrôle

Chaque sommet WGS 84 est projeté sur un plan tangent est-nord, centré sur la moyenne des coordonnées des dix nœuds. Une rotation de +7,776° aligne le grand côté du rectangle englobant de surface minimale sur l’axe horizontal. Une translation ramène les coordonnées minimales à zéro. Le contour n’a été ni régularisé ni redimensionné. Conserver cette orientation commune pour les deux moteurs.

Le fichier en mètres au format DXF R2013 couvre environ 4 818 m². Son encombrement dans le repère local est de 74,90 × 65,70 m. Le contrôle avec ezdxf et le lecteur de la version 32d2111 retrouve les dix sommets, une emprise et aucun avertissement de lecture. Le détail de la transformation et l’empreinte numérique figurent dans **Agadir_annotations.json**. Le script **tracer_agadir.py** reconstruit le DXF à partir de l’extrait local avec les dépendances de l’application et le dossier de celle-ci dans PYTHONPATH. Le relancer dans une copie car la régénération réécrit le DXF et ses métadonnées.

## Limites

La précision cartographique n’est pas celle d’un relevé de géomètre. Les arrondis de coordonnées du fichier servent uniquement à la reproductibilité. Les données de ce seul polygone ne confirment ni la position des entrées ni les obstacles, les circulations, les niveaux ou le nombre de places existantes. Les voies et les accès que propose le logiciel sont hypothétiques. Les résultats servent à comparer les algorithmes sur la même géométrie. Ils ne mesurent pas la capacité réelle du parking et ne valident pas un plan de sous-sol.

Dimensions et conformité à faire valider par un professionnel.
