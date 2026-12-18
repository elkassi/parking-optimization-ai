# Projet 13 · Analyse de plans et optimisation de parkings

À partir du plan 2D d’un niveau, l’application repère les obstacles, propose des implantations et compare leur capacité, la circulation et les cheminements des personnes à mobilité réduite (PMR).

**[Voir les quatre variantes en PDF](Projet%2013%20-%20Recette%20v2/Resultats%20V2/Resultat%20attendu%20-%20Projet%2013.pdf)** · [Cahier des charges V2](Projet%2013%20-%20Recette%20v2/Cahier%20des%20charges%20-%20Projet%2013%20-%20v2.0.pdf) · [Guide de démonstration](Projet%2013%20-%20Application/README.md)

## Essayer la V2

Sous Windows, installez Python 3.11 ou plus récent. Depuis la racine du dépôt, ouvrez **Projet 13 - Application** et double-cliquez sur **Demarrer.bat**. Au premier lancement, le script installe les dépendances. Gardez la fenêtre ouverte et accédez à [l’application locale](http://127.0.0.1:8515).

Le garage annoté s’ouvre par défaut. Dans **Comparaison**, regardez le nombre de places et la distance moyenne entre les places PMR et l’accès piéton. Voici les mesures du [calcul de référence](Projet%2013%20-%20Recette%20v2/Resultats%20V2/indicateurs.json) sur ce garage de 34 × 22 m.

| Objectif | Places au total | Dont PMR | Trajet PMR moyen |
| --- | ---: | ---: | ---: |
| A · Capacité | 24 | 2 | 8,04 m |
| B · Circulation | 22 | 2 | 13,65 m |
| C · Accès PMR | 23 | 2 | 3,90 m |
| D · Compromis | 24 | 2 | 3,91 m |

La variante D conserve les 24 places de A et réduit le trajet moyen de 4,13 m. Les résultats peuvent varier selon le plan, les contraintes et le temps de calcul.

## Plans et limites

- Les [exemples](Projet%2013%20-%20Application/exemples) comprennent le même garage en trois unités, une démonstration OpenCV et deux dessins fournis par l’enseignant. Les variantes A à D sont des résultats calculés à partir du plan sélectionné.
- Le DXF se lit directement. Le DWG demande un convertisseur LibreDWG local. Vérifiez les unités, les calques et les accès avant de lancer la recherche.
- La V2 associe ezdxf et OpenCV pour la lecture, Shapely pour les surfaces et OR-Tools pour la sélection de places. L’assistant en français utilise des règles. Le moteur explore un ensemble limité de positions et peut produire moins de quatre variantes.
- **Les dimensions, les accès et la conformité doivent être validés par un professionnel.**

## Travailler sur la V3

La V2 constitue le point de départ du dépôt. Ce prototype a été développé avec l’aide de Codex. La base de données, DVC pour les jeux de données et MLflow pour le suivi des essais sont prévus en V3.

| Branche | Travail prévu | Tâches GitHub |
| --- | --- | --- |
| [`backend`](https://github.com/elkassi/parking-optimization-ai/tree/backend) | FastAPI, base SQLite commune et jeux de plans suivis avec DVC | [#1](https://github.com/elkassi/parking-optimization-ai/issues/1) et [#2](https://github.com/elkassi/parking-optimization-ai/issues/2) |
| [`opencv`](https://github.com/elkassi/parking-optimization-ai/tree/opencv) | Détection des obstacles et mesure des erreurs | [#3](https://github.com/elkassi/parking-optimization-ai/issues/3) |
| [`ortools`](https://github.com/elkassi/parking-optimization-ai/tree/ortools) | Calcul et comparaison des implantations | [#4](https://github.com/elkassi/parking-optimization-ai/issues/4) |
| [`mlflow`](https://github.com/elkassi/parking-optimization-ai/tree/mlflow) | Suivi des essais OpenCV et OR-Tools | [#6](https://github.com/elkassi/parking-optimization-ai/issues/6) |
| [`frontend`](https://github.com/elkassi/parking-optimization-ai/tree/frontend) | Streamlit, assistant et exports DXF et PDF | [#5](https://github.com/elkassi/parking-optimization-ai/issues/5) |

Choisissez une branche et indiquez dans la tâche GitHub ce que vous prenez en charge. Chaque membre utilise son propre compte pour publier ses commits et ouvre une demande de fusion vers `main`.

[Consulter les critères de recette](ROADMAP.md) · [Rejoindre une branche et publier son travail](CONTRIBUTING.md)
