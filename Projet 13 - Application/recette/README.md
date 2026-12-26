# Plans et résultats de référence

Dans Parkform, cliquez sur le nom du plan en haut à gauche. Saisissez par exemple **Mghogha**, **Agadir**, **Oviedo** ou **S04**. Un aperçu sans places est normal pour un exemple sans calcul enregistré. Utilisez **Générer les variantes** puis **Analyse**. Les fichiers se trouvent dans [exemples](../exemples).

## Inventaire des 23 dessins

| Groupe | Nombre | Origine et précautions |
|---|---:|---|
| [Tanger](../exemples/maroc/Tanger.md) et [Agadir](../exemples/maroc/README_Agadir.md) | 4 | Rue d’Angleterre, Malabata, Zone sportive et Stade Adrar. Contours adaptés des données © les contributeurs d’[OpenStreetMap](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Les accès proposés ne sont pas relevés sur place. |
| [Sous-sols de Mghogha](../exemples/maroc/mghogha) | 2 | Deux schémas pédagogiques estimés d’un même projet. Leurs JSON contiennent le tracé, les hypothèses, la source et les essais sans solution. |
| [Cours](../exemples/cours) | 4 | Contour DXF et terrain 01 DWG dans [exemples](../exemples), réaménagement et contour extrait du terrain 02 dans [cours](../exemples/cours). DWG lu en mètres malgré des pouces déclarés. L’échelle issue du PDF est hypothétique. Pour le réaménagement, les arbres sont exclus et le marquage existant est ignoré. |
| [Garage et vision](../exemples) | 4 | Garage annoté en m, cm et mm, plus le dessin annoté pour OpenCV. Les trois unités représentent une même géométrie. |
| [Cas synthétiques et charge](../exemples/synthetiques) | 8 | S01 à S06 avec annotations, plus les bancs de 142 et 220 m. |
| [Oviedo](../exemples/oviedo) | 1 | Approximation du niveau −2 du HUCA. Adaptation de la figure 1 de [Garcia-Gonzalez et al., 2022](https://doi.org/10.3390/powders1040013), © les auteurs, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). |

Le dossier inclut les dessins de travail utilisés pour les tests. Les documents d’architecture d’origine, les captures et les dossiers de cours complets ne sont pas redistribués. Conserver les sources et les limites de précision indiquées dans chaque dossier.

## Comparer les résultats

La campagne compare 19 fichiers. Elle exclut les deux duplications d’unité du garage et les deux diagnostics de Mghogha. Pour un même nom de cas, les trois JSON indiquent les paramètres, les résultats et l’empreinte SHA-256 du fichier utilisé.

| Moteur testé | Mesures enregistrées |
|---|---|
| [32d2111](https://github.com/elkassi/parking-optimization-ai/commit/32d2111) | [Calcul initial](initial) |
| [8f5ab4a](https://github.com/elkassi/parking-optimization-ai/commit/8f5ab4a) | [Allées multiples](allees) |
| [15448cc](https://github.com/elkassi/parking-optimization-ai/commit/15448cc) | [Circulation](circulation) et 19 dossiers ZIP contenant les références PDF, JSON et quatre DXF par cas |

- [Comparaison des allées](Comparaison-19-plans.csv) et [détail des 76 variantes](Comparaison-76-variantes.csv)
- [Capacité et circulation](Circulation-19-plans.csv). Le seuil de conservation de 95 % vise les configurations à plusieurs allées. L’indice de circulation ne simule pas le passage d’un véhicule.
- [Contrôle des exports multi-allées](allees-audit.json) et [contrôle après optimisation](circulation-audit.json)
- [Essais de détection](detection.json) sur les dessins annotés.

Les temps et les solutions peuvent varier avec la charge du poste. Pour vérifier les fichiers sans refaire les 57 calculs, exécuter depuis le dossier de l’application, avec les dépendances de développement installées, `.\.venv\Scripts\python.exe -m pytest -q tests/test_catalogue_equipe.py`. Ne pas remplacer ces références par de nouveaux calculs. Les dimensions, les accès et la conformité restent à vérifier par un professionnel.

## Travail sur les accès

La [consigne pour Haitham](../PROMPT-HAITHAM.txt) décrit la branche et les essais. Les deux ouvertures estimées de Mghogha mesurent 4,70 m et 2,37 m. Le moteur de référence ne trouve pas de tracé à largeur constante de 6 m. Cette limite du modèle ne démontre pas l’impossibilité d’aménager ces sous-sols.
