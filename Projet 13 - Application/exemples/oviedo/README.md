# Oviedo, parking 1 du HUCA, niveau −2

**Une adaptation d’un sous-sol réel pour tester l’import.** Le fichier traduit la géométrie visible sur le dessin publié en 2022. Aucun relevé coté, fichier CAO d’origine ou contrôle sur place n’a été obtenu. Ces annotations servent au test de lecture du logiciel. Elles restent à vérifier avant la qualification.

## Origine et droits

Hector Garcia-Gonzalez, Maida Domat, Teresa Lopez-Pola, Pilar Fernandez-Rubio et Pablo Fernandez-Rodriguez, [Particulate Matter Characterization in a Hospital’s Underground Car Park](https://www.mdpi.com/2674-0516/1/4/13), *Powders*, vol. 1, n° 4, 2022, p. 194–206, [doi:10.3390/powders1040013](https://doi.org/10.3390/powders1040013), § 2 et figure 1, partie gauche. © 2022 les auteurs. Article publié sous [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Conserver cette attribution et la mention des modifications avec l’adaptation. La photo aérienne de droite et la figure d’origine ne font pas partie des livrables à diffuser.

Les auteurs situent le parking à l’Hospital Universitario Central de Asturias, à Oviedo en Espagne. Ils décrivent deux niveaux de 9 643 m² chacun. Le niveau −2 est entièrement souterrain. Les 722 places automobiles et 22 places moto concernent les deux niveaux cumulés. La capacité de référence de ce seul niveau reste inconnue. La division par deux ne constituerait pas une mesure.

## Méthode et réserves

1. Sur le dessin de gauche de la figure de 3 277 × 1 842 pixels, le contour extérieur a été relevé à six sommets. Les axes du repère local suivent les grands côtés après une rotation d’environ 22,6°. Le décroché est conservé. Les côtés ont été rectifiés et les coordonnées arrondies. Le dessin local n’est pas géoréférencé.
2. Le tracé simplifié mesure 1 049 × 1 562 pixels avec un retrait de 156 × 65 pixels. Le facteur appliqué est la racine carrée de 9 643 divisée par l’aire du polygone en pixels carrés. Il vaut environ 0,07695 m par pixel. Les dimensions hors tout estimées sont 80,72 × 120,20 m. La restitution de l’aire publiée est imposée par cette méthode. Elle ne vérifie donc pas l’échelle de manière indépendante.
3. Le dessin présente de petits anneaux, des noyaux de circulation, des locaux et des zones latérales de liaison entre niveaux. Leur report manuel utilise 148 poteaux présumés, sept enveloppes d’exclusion dont quatre noyaux, et deux rampes probables. Les centres des symboles sont arrondis par rangée. Le rayon de chaque poteau est une approximation graphique de 3,5 pixels, soit 0,27 m environ. Les codes DXF décrivent ces hypothèses. La liste des objets, des positions et des identifiants se trouve dans le JSON.
4. Le plan d’étude exclut les marquages et les places existantes, la signalétique et le point rouge de mesure. Les détails des portes et des escaliers, les enveloppes exactes des poteaux, l’épaisseur des parois, le sens des voies et les pentes restent à établir. Les limites des ouvertures piétonnes et automobiles ne sont pas cotées. Aucun accès n’a été posé comme certain. Le moteur peut donc proposer ses propres accès ou ne trouver aucune implantation.

## Contrôle du fichier

Le fichier **Oviedo_HUCA_N2_approximation.dxf** utilise les mètres et le format R2013. Le contrôle avec ezdxf puis parking.cad.load_plan a relu 158 entités classées, sans calque inconnu. Cela vérifie la lecture des annotations préparées. Les détections automatiques, la capacité et les manœuvres ne sont pas validées par cette vérification.

**Oviedo_HUCA_N2_annotations.json** décrit le fichier fourni. **tracer_oviedo.py** reproduit le tracé sans accéder à la photo ni à Internet. Lancer le script avec les dépendances de l’application et le dossier Projet 13 - Application sur PYTHONPATH. Une nouvelle génération peut modifier les métadonnées DXF et l’empreinte du fichier. Utiliser une copie si vous souhaitez préserver le lot initial.

Dimensions et conformité à faire valider par un professionnel.
