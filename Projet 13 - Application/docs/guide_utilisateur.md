# Guide utilisateur — Projet 13 (Parkform et Streamlit)

Cette application assiste l’étude préliminaire d’implantation d’un parking sur un seul niveau 2D à partir d’un dessin CAO (**DXF** ou **DWG**). Tous les calculs s’exécutent localement sur votre poste.

---

## 1. Les deux lanceurs sous Windows

Depuis le dossier `Projet 13 - Application` :

1. **Interface Parkform Studio (recommandée, maquette 3D et plan 2D)** :
   - Double-cliquez sur **`Ouvrir Parkform.bat`**.
   - Le navigateur ouvre **http://127.0.0.1:8517/**. Gardez la fenêtre du serveur ouverte pendant toute la session.
2. **Interface classique Streamlit** :
   - Double-cliquez sur **`Demarrer.bat`**.
   - Le navigateur ouvre **http://127.0.0.1:8515/** (onglets *Accueil*, *Implantations*, *Comparaison*, *Tableau de bord*, *Lecture du plan* et *Exports*).

> [!NOTE]
> La lecture directe de fichiers `.dwg` nécessite le convertisseur local LibreDWG (`Installer DWG.ps1`). Tous les exemples `.dxf` fonctionnent immédiatement sans cet outil.

---

## 2. Repères de l’interface Parkform (`http://127.0.0.1:8517/`)

- **Aide et version** : le bouton **Aide** en haut à droite ouvre à tout moment le rappel de l’objectif, des cinq étapes, des limites et de la **version réelle de l’application** (`3.0.0-dev`), sans masquer le plan au démarrage.
- **Conception (`2D / 3D`)** :
  - Choisissez un dessin parmi les 23 exemples via le sélecteur de projet en haut à gauche ou cliquez sur **Importer mon plan**.
  - Réglez l’angle (`Auto`, `90°`, `60°`, `45°` ou `Parallèle`), les dimensions, le quota **Places PMR min.**, la largeur de voie, **Allées multiples** et, dans **Réglages avancés**, la détection **OpenCV** ou **Accès adaptatif**.
  - Consultez dans le panneau de gauche la répartition de la **Surface libre par cause** (*Trop petit ou trop étroit*, *Sans façade sur la voie*, *À étudier*) pour la variante affichée.
  - Le bouton **Assistant** permet d’envoyer des consignes en français (*« Maximiser le nombre de places »*, *« Prévoir 3 places PMR »*, *« Comparer les trois meilleures implantations »*) et conserve **l’historique des commandes de la session**.
- **Comparaison** :
  - **Sélection libre des profils A à D** : cochez ou décochez librement les variantes à comparer (sélection distincte du classement de l’assistant).
  - **Filtre multisélection des angles testés** : filtrez les angles déjà évalués (`90°`, `60°`, `45°`) instantanément, **sans relancer le solveur**.
  - **Graphiques et tableaux détaillés** : comparez la capacité, les places PMR, le score global, la circulation, le trajet PMR moyen, la surface libre (ainsi que le nombre d’allées et la longueur totale des axes sur les réseaux multi-allées), puis le tableau complet incluant **places standard**, **recul minimal** et **virages**.
- **Analyse** :
  - Inspectez les éléments reconnus sur le dessin, les hypothèses OpenCV, les diagnostics d’accès véhicules et de manœuvres, la traçabilité SQLite / DVC / MLflow et la **Fiche du modèle** (`shape_classifier`).
  - La fiche distingue explicitement la **version de l’application**, la **version de la fiche du modèle**, l’état réel du binaire (**modèle non disponible** ou disponible) et son usage sur le plan courant (**modèle non sollicité** lorsque OpenCV est désactivé).
- **Exporter et Enregistrer** :
  - **Exporter** reprend automatiquement les variantes actuellement sélectionnées dans **Comparaison** (tout en vous laissant modifier ce choix avant téléchargement) et génère le **Rapport PDF**, le **Plan DXF** (pour une variante), les **Données JSON** ou le **Dossier ZIP** (contenant `Resultat attendu - Projet 13.pdf`, `indicateurs.json` et les plans `.dxf` des profils cochés).
  - **Enregistrer** sauvegarde l’étude dans la base SQLite locale pour consultation ultérieure via l’icône d’historique.

---

## 3. Parcours de démonstration vérifié

1. **Ouvrir le plan de référence** : dans Parkform (`http://127.0.0.1:8517/`), cliquez sur le nom du plan en haut à gauche et sélectionnez **Garage annoté** (`01_plan_test_m.dxf`, 24 places en A et D, 22 en B, 23 en C).
2. **Vérifier la surface libre** : dans **Conception**, observez dans la colonne de gauche le détail de la surface libre par cause pour la variante sélectionnée.
3. **Filtrer dans Comparaison sans recalcul** :
   - Ouvrez **Comparaison**.
   - Dans **Profils à comparer**, gardez uniquement **A · Capacité** et **C · Accès PMR** : les cartes, les graphiques comparatifs et le tableau se mettent immédiatement à jour sur A et C.
   - Dans **Angles testés à afficher**, gardez uniquement **45°** et **90°** : le graphique **Capacité par angle** affiche uniquement 45° (14 places) et 90° (24 places) sans relancer le solveur.
4. **Contrôler la cohérence de l’export** :
   - Cliquez sur **Exporter** : les profils **A** et **C** sont déjà précochés (vous pouvez modifier la sélection si besoin).
   - Choisissez **Dossier ZIP** : l’archive téléchargée contient exactement `variante-01.dxf` (A), `variante-03.dxf` (C), `Resultat attendu - Projet 13.pdf` et `indicateurs.json` limités à ces deux variantes.
5. **Piloter avec l’assistant et vérifier l’historique** :
   - Dans **Conception → Assistant**, envoyez *« Prévoir 3 places PMR »*, puis rouvrez **Assistant** pour constater que la demande et sa réponse figurent dans l’historique de la session.
6. **Changer de plan** :
   - Ouvrez **Tanger · Rue d’Angleterre** (`T01_Rue_Angleterre.dxf`) puis revenez dans **Comparaison** : la sélection des profils et le filtre d’angles sont automatiquement remis à zéro sur les variantes et angles du nouveau plan.

---

## 4. Limites et validation professionnelle

- **Étude géométrique 2D sur un seul niveau** : les pentes, hauteurs libres, structures porteuses, règles incendie et trajectoires réelles de braquage ne sont pas simulées.
- **Modèle de formes synthétiques** : les métriques de précision, rappel et F1 figurant dans la fiche du modèle `shape_classifier` proviennent d’un jeu de formes synthétiques séparées ; elles ne garantissent pas la précision sur des plans d’architecture réels. La présence de la fiche JSON ne prouve pas non plus que le classifieur binaire est installé ni sollicité.
- **Validation obligatoire** : toutes les dimensions, hypothèses d’accès et implantations générées doivent être vérifiées et validées par un professionnel qualifié avant toute exécution.
