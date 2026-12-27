# Projet 13 | Étude de parking

Cette application aide à choisir une implantation de parking sur un niveau 2D. Elle lit un dessin d’architecture, recherche les surfaces disponibles, propose des places et compare plusieurs solutions. Les calculs restent sur le poste de travail.

## Présenter le backend dans Parkform

Sous Windows, installez Python 3.12 au minimum (3.13 recommandé). Consultez le [guide de démarrage](PARKFORM.md) si votre dossier `.venv` utilise un ancien Python. Ouvrez **Ouvrir Parkform.bat** pour accéder à Parkform ou **Ouvrir les deux interfaces.bat** pour voir aussi Streamlit. **Verifier API.bat** illustre les réponses HTTP 200, 401 et 429 avec une base temporaire. Le [guide du backend](BACKEND.md) détaille le parcours SQLite et DVC, la clé API, les anciennes adresses et le lancement Docker.

## Tester la V3 intégrée

Dans une copie Git de `integration-final`, double-cliquez sur **Lancer V3.bat**. Sous Windows, Git et Python 3.13 sont recommandés. Prévoyez une connexion Internet au premier démarrage et quelques minutes pour les calculs de référence. Gardez les trois fenêtres de service ouvertes pendant la démonstration. Fermez-les pour arrêter la session. L’installation de [LibreDWG](Installer%20DWG.ps1) est nécessaire pour le DWG uniquement.

1. Dans [l’application](http://127.0.0.1:8515), gardez **Garage annoté** et les paramètres initiaux. Vérifiez les quatre profils A à D. Ouvrez **Tableau de bord** pour comparer les essais OR-Tools à 45°, 60° et 90°, puis les combinaisons d’angles. Les mesures préenregistrées dépendent du contenu du plan et des réglages. Un changement du minimum PMR peut donc masquer ces références.
2. Cliquez sur **Enregistrer l’étude** une fois. Retrouvez-la dans **Historique local**, puis dans **Données et versions**. Les trois fichiers du jeu DVC représentent le même garage en mètres, centimètres et millimètres. Les autres plans peuvent être étudiés sans figurer dans cette version du jeu.
3. Au bas du **Tableau de bord**, repérez l’identifiant MLflow et les effectifs par variante. Dans [MLflow](http://127.0.0.1:5002), choisissez **Experiments**, puis **p13-etudes**. Vérifiez que cette exécution porte le même identifiant d’étude. [FastAPI](http://127.0.0.1:8514/docs) donne aussi accès à l’historique via `GET /api/v1/analyses`.
4. Dans **Démo OpenCV**, ouvrez **Lecture du plan** et activez **Comparer sans et avec détection**. Les repères confrontent les hypothèses aux annotations de ce plan. Les résultats sur cet exemple ne garantissent pas les mêmes performances sur un dessin inédit.
5. Utilisez le **Tableau de bord** pour exporter uniquement deux variantes. Vérifiez les deux DXF, le PDF et le JSON dans le ZIP. **Exports** permet de récupérer le dossier complet.

Pour renouveler les mesures après une évolution du code, arrêtez les services et exécutez `& ".\Lancer V3.bat" --recalculer` dans PowerShell. Les rapports et les bases restent sur votre poste. Si la récupération DVC échoue, relancez **Synchroniser DVC.bat**. **Demarrer.bat** ouvre l’interface seule et permet de travailler avec les exemples disponibles hors ligne une fois les dépendances installées.

## Lancer la démonstration simple

1. Ouvrez le dossier de l’application dans le dépôt ou extrayez tout le ZIP dans un nouveau dossier. Sous Windows, installez Python 3.12 ou plus récent si nécessaire.
2. Double-cliquez sur **Demarrer.bat**. Le premier lancement télécharge les bibliothèques Python. Le navigateur ouvre [l’application locale](http://127.0.0.1:8515). Gardez la fenêtre du lanceur ouverte.
3. Le garage annoté se calcule automatiquement. Le bouton **Assistant** se trouve à droite du titre. Dans une fenêtre étroite, ouvrez le panneau des réglages avec les chevrons en haut à gauche.
4. Pour voir les résultats sans installation, ouvrez le [rapport de référence](../Projet%2013%20-%20Recette%20v2/Resultats%20V2/Resultat%20attendu%20-%20Projet%2013.pdf) du dépôt ou le PDF du dossier **resultats** dans le ZIP. Il contient la comparaison et un plan par variante.

## Démonstration de trois minutes avec les mesures V2

**1. Comprendre un plan.** Dans **Lecture du plan**, montrez les 7 murs, 3 poteaux, 2 portes, 1 escalier et les accès du garage de 34 × 22 m. Le DXF est un format d’échange de dessins techniques. Le DWG est un format de dessin AutoCAD que l’application convertit localement en DXF. Une place PMR est destinée aux personnes à mobilité réduite. Le calcul lui associe une bande de transfert et un cheminement vers un accès piéton.

**2. Choisir une implantation.** Dans **Comparaison**, montrez les essais automatiques à 90°, 60° et 45°. Sur ce garage, ils ont donné respectivement 24, 17 et 14 places au mieux. Les quatre variantes finales conservent au moins 90 % de la meilleure capacité trouvée. C’est pourquoi elles sont ici toutes à 90°. Pour visualiser une implantation oblique, choisissez 45° ou 60° dans le panneau des réglages et cliquez sur **Générer les variantes**.

| Variante | Total | Dont PMR | Trajet PMR moyen | Recul en bout de rangée | Score global |
|---|---:|---:|---:|---:|---:|
| A · Capacité | 24 | 2 | 8,04 m | 0,50 m | 72,88 / 100 |
| B · Circulation | 22 | 2 | 13,65 m | 1,50 m | 70,07 / 100 |
| C · Accès PMR | 23 | 2 | 3,90 m | 0,50 m | 75,17 / 100 |
| D · Compromis | 24 | 2 | 3,91 m | 0,50 m | 77,00 / 100 |

Les résultats du tableau correspondent aux [fichiers de référence](../Projet%2013%20-%20Recette%20v2/Resultats%20V2). Avec D, on garde les 24 places de A tout en réduisant le trajet PMR moyen de 4,13 m. Par rapport à A, la variante B laisse un mètre de recul supplémentaire en bout de rangée. En contrepartie, elle perd deux places et allonge le trajet PMR moyen de 5,61 m.

**3. Piloter la recherche.** Ouvrez **Assistant** et essayez une commande française à la fois. Les boutons de **Commandes en français** envoient les mêmes demandes.

| Demande | Effet à vérifier |
|---|---|
| « Maximiser le nombre de places » | Affiche A. |
| « Améliorer la circulation des véhicules » | Affiche B. |
| « Comparer les trois meilleures implantations » | Classe les résultats selon le score global et ouvre la comparaison. |
| « Ajouter 3 places réservées aux PMR » | Part du nombre affiché et recalcule toutes les variantes. Avec 2 PMR au départ, le nouveau minimum est 5. |
| « Prévoir 2 places PMR » | Rétablit le minimum de deux. |
| « Aide » | Présente les demandes prises en charge. |

L’assistant local reconnaît des intentions et des quantités avec des règles de langue. Il fonctionne sans clé API. Une demande impossible conserve le dernier calcul valide. Un minimum PMR de zéro désactive les places réservées et la variante C.

**4. Démontrer la vision par ordinateur.** Sélectionnez **Démo OpenCV · 38 × 26 m**. Le fichier de test contient des formes sur des calques anonymes. Dans **Lecture du plan**, vérifiez les 12 hypothèses d’OpenCV, dont 7 murs, 3 poteaux, 1 escalier et 1 porte. La rampe et les accès sont identifiés par leurs calques. Désactivez le bouton de détection puis relancez le calcul pour observer la différence. Avant de retenir un résultat, réactivez la détection et vérifiez les hypothèses.

**5. Exporter.** **Plan DXF** produit le dessin de la variante sélectionnée. **Rapport PDF** regroupe la comparaison et les plans. **Dossier complet ZIP** réunit ces fichiers et les géométries, paramètres et indicateurs dans `indicateurs.json`. Le calque `R_RESIDUEL` matérialise la surface disponible restante. Les fichiers exportés portent la mention de validation professionnelle.

## Utiliser un autre dessin

Choisissez **Importer mon plan** puis un DXF ou DWG d’un seul niveau. Dans **Unités et calques**, contrôlez l’échelle en comparant une longueur connue et affectez les calques non reconnus. Un contour fermé, des obstacles bien identifiés et des accès explicites améliorent la fiabilité. Réglez les gabarits et la largeur de voie avant de lancer le calcul.

**DWG sous Windows.** Pour ouvrir un DWG sur un autre poste, installez le convertisseur LibreDWG avec le script fourni. Le téléchargement est contrôlé par une empreinte SHA-256. La démonstration DXF fonctionne sans cet outil.

    powershell -NoProfile -ExecutionPolicy Bypass -File ".\Installer DWG.ps1"

Le moteur accepte aussi `dwg2dxf` installé dans le PATH. [Distribution LibreDWG 0.15](https://github.com/LibreDWG/libredwg/releases/tag/0.15)

**Origine des exemples.** Le contour DXF et le terrain DWG proviennent du dossier enseignant. Leur géométrie seule ne permet pas de valider une détection complète de sous-sol. Les accès inférés sont signalés. Le fichier **terrain-01.dwg** déclare des pouces. Le choix de mètres dans cet exemple est une hypothèse d’essai à confirmer. Le garage annoté et la démo OpenCV sont deux jeux d’essai synthétiques créés pour le projet. Les 22 places de référence du fichier **exemples/resultats_attendus.json** correspondent à une implantation manuelle du garage annoté.

## Comparer une voie et plusieurs allées

Dans **Plan à analyser**, choisissez **Contour enseignant · DXF**. Dépliez **Dimensions et circulation**, décochez **Tester plusieurs allées reliées** et cliquez sur **Générer les variantes**. Notez le total de la variante A et son indice de circulation. Réactivez l’option, puis relancez sans changer les dimensions, les calques ni le minimum PMR. Le test du 25 décembre 2026 a donné 46 puis 76 places, dont deux PMR dans chaque cas. Le profil B privilégie le dégagement et peut retenir moins de places.

Le menu propose également trois contours à Tanger et un à Agadir. Les DXF en mètres sont adaptés de données © les contributeurs d’OpenStreetMap, sous [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). [Origines et transformations](exemples/maroc/README.md). Ces contours ne précisent ni les obstacles ni les accès réels. Les résultats mesurent le comportement du logiciel sur ces géométries.

Le paramètre API `multi_aisle` vaut `true` par défaut. Envoyez `false` pour reproduire la recherche à une voie. Le champ JSON `axe_voie` est une LineString pour une voie et une MultiLineString pour un réseau. Le nombre d’allées figure dans `indicateurs.nb_allees`. Les axes sont séparés dans `axes_allees` et `axes_liaison` et sur les calques DXF `R_AXE` et `R_LIAISON`.

### Circulation et nombre de places

Sur une implantation à plusieurs allées, **Capacité visée pour B (%)** règle la part de la capacité A à conserver. La valeur par défaut est de 95 %. Pour 76 places en A, l’objectif de B est donc d’en garder au moins 73. Le curseur accepte de 90 à 100 %. Le paramètre API est `circulation_retention`. Si aucune variante distincte ne satisfait le seuil, B reste disponible et l’interface indique que l’objectif est manqué. Les variantes à une seule voie conservent la règle initiale de 90 %.

Sur les rangées à 90°, le moteur fige les places PMR et leurs cheminements pour chaque disposition candidate. Il projette les obstacles et les zones réservées sur toute la profondeur des rangées. Il répartit les places standard entre les intervalles restants et recentre chaque groupe pour augmenter le recul minimal en bout de rangée ou avant la liaison. La formule de circulation reste inchangée. L’indice mesure des dégagements géométriques. Il ne prédit ni la fluidité réelle ni les trajectoires des véhicules.

Le modèle actuel suppose qu’un accès explicite permet le passage de toute la largeur de voie dès le seuil. Une rampe étroite ou un monte-voitures peut donc conduire à une absence de solution. Le plan reste visible et un diagnostic indique la largeur concernée. Les deux schémas de Mghogha sont fournis dans [le catalogue de test](recette/README.md). Leur échelle et leurs annotations restent à contrôler.

## Méthode et limites

- **Lecture.** ezdxf extrait les entités et développe les blocs. OpenCV, en option, examine les contours et les symboles géométriques des calques inconnus. Les seuils de forme servent à émettre des hypothèses. Aucun modèle YOLO n’a été entraîné. L’entrée est un dessin vectoriel, sans import de photo ou de plan scanné.
- **Géométrie.** Le moteur examine jusqu’à cinq voies simples, puis jusqu’à trois réseaux de plusieurs allées parallèles reliées par une voie transversale. Il cherche les orientations compatibles avec le contour et les accès, réserve la largeur de la liaison et compare des rangées sans chevauchement. Si le terrain est trop étroit ou si aucune proposition plus dense ne convient, il conserve une voie simple. Les places PMR restent à 90°. L’angle de 0° permet de tester le stationnement parallèle en mode manuel.
- **Sélection.** OR-Tools CP-SAT écarte les conflits entre places et avec les cheminements PMR. Il traite des positions discrètes avec une durée limitée. Le résultat peut varier selon les paramètres, la machine et le délai. Si deux objectifs aboutissent à la même disposition, le logiciel cherche une alternative distincte et signale un éventuel compromis. Il peut afficher moins de quatre plans si les contraintes sont fortes.
- **Surface libre.** Le calcul enlève de la surface disponible l’union des places, de la voie et des cheminements. Le diagnostic repère les surfaces trop petites, trop étroites ou insuffisamment en contact avec la voie. Les zones restantes demandent une étude supplémentaire.
- **Circulation.** Le recul minimal des places aux extrémités ou aux virages rapporte jusqu’à 50 points dès une demi-largeur de voie. La distance entre le cœur de la voie et les obstacles ou limites rapporte jusqu’à 25 points dès 1 m. La rectitude rapporte 25 points divisés par un plus le nombre de virages. Dans un réseau, chaque jonction avec la voie transversale compte pour un virage. L’étude expérimentale des angles mixtes reste limitée à une voie.
- **Compromis.** Parmi les propositions étudiées, le score pondère la capacité relative au meilleur total (40 %), la circulation (25 %), la proximité des PMR (25 %, calculée par 10 / (10 + trajet moyen en mètres)) et la proportion de surface disponible affectée aux places (10 %). Sans PMR, les autres poids sont renormalisés. Ces choix servent à la démonstration. Les règles et les gabarits ne constituent pas une norme réglementaire.

Les trajectoires de braquage, le trafic, les pentes et les liaisons entre étages restent à étudier. Toute exploitation réelle exige de vérifier les hypothèses, les dimensions, les accès et la conformité avec un professionnel.

## Historique local

Cliquez sur **Enregistrer l’étude** après un calcul. Ouvrez **Historique local** pour consulter les indicateurs et télécharger le résultat complet en JSON, même après redémarrage. Le choix d’une étude dans l’historique laisse le dessin en cours intact.

Le [guide du backend](BACKEND.md) détaille SQLite, les routes FastAPI et le jeu d’essai DVC.

## Développement

Les interfaces Streamlit et FastAPI utilisent le même calcul. Depuis le dossier de l’application, après le premier lancement, les commandes suivantes permettent de démarrer chaque service séparément.

    .venv\Scripts\python.exe -m streamlit run app.py
    $env:P13_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Clé API' -AsSecureString)).Password
    .venv\Scripts\python.exe -m uvicorn parking_api:app --no-proxy-headers --host 127.0.0.1 --port 8514

La [documentation de l’API](http://127.0.0.1:8514/docs) est disponible quand FastAPI fonctionne. Cliquez sur **Authorize** et saisissez la clé de cette session. Les paramètres incluent `angle` (valeur `"auto"`, 90, 60, 45 ou 0), `min_pmr`, `vision` et `variants` (1 à 4).

    .venv\Scripts\python.exe -m ensurepip --upgrade
    .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    .venv\Scripts\python.exe -m pytest -q
    .venv\Scripts\python.exe produire_demo.py

## Suivi MLflow optionnel

La [fiche MLflow](MLFLOW.md) explique l’installation sous Windows, la
comparaison des runs, la récupération d’une étude par `analyse_id` et le
raccordement du backend. Le suivi n’est pas nécessaire au fonctionnement de
l’application.
