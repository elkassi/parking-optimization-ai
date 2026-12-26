# Conception technique et optimisation OR-Tools — Projet 13

Ce document décrit l'architecture logicielle réelle du **Projet 13 (Implantation automatisée de parking 2D)** dans le dossier `Projet 13 - Application`, la modélisation du moteur géométrique et du solveur **Google OR-Tools CP-SAT**, les critères et pondérations exacts des variantes **A à D**, ainsi que les performances mesurées.

---

## 1. Architecture en couches

L'application est structurée en quatre couches découplées. Les trois interfaces clientes (**Parkform Studio**, **Streamlit** et les **scripts CLI**) partagent exactement le même noyau métier dans le paquet `parking/`, sans duplication de règles géométriques ni d'appels au solveur.

```mermaid
flowchart TD
    subgraph Presentation["1. Couche Présentation et CLI"]
        UI_Studio["Interface Web Parkform (studio/index.html)"]
        UI_Streamlit["Interface Streamlit (app.py, view.py, dashboard.py, detection_view.py, history_ui.py)"]
        CLI_Bench["Scripts CLI (comparer_ortools.py, mesurer_performances.py, produire_demo.py, evaluer_vision.py)"]
    end

    subgraph Orchestration["2. Couche API et Orchestration"]
        StudioAPI["Serveur Studio FastAPI (studio_api.py, studio_snapshot.py)"]
        ParkingAPI["API REST FastAPI (parking_api.py : /sante, /demo, /analyser, /analyses, /exporter)"]
    end

    subgraph Metier["3. Couche Métier, Géométrie et Optimisation"]
        CAD["Lecture CAO DXF et DWG (parking/cad.py : ezdxf, LibreDWG)"]
        Vision["Détection de formes sur calques inconnus (parking/vision.py : OpenCV)"]
        Optimize["Moteur d'optimisation CP-SAT (parking/optimize.py : OR-Tools, Shapely STRtree)"]
        Roads["Réseaux et accès (multi_aisle.py, adaptive_access.py, circulation.py, mixed.py)"]
        Assistant["Assistant linguistique local FR (parking/assistant.py)"]
        Exports["Rendu et livrables DXF, PDF, ZIP, JSON (parking/exports.py, comparison_chart.py)"]
    end

    subgraph Donnees["4. Couche Modèles, Persistance et Traçabilité"]
        Models["Modèles immuables du domaine (parking/models.py : Settings, Plan, Layout, Analysis)"]
        SQLite["Historique et catalogue SQLite (parking/history.py, catalog.py, schema.sql)"]
        DVC["Versionnement des plans de référence (parking/dataset.py, dvc_status.py, gerer_donnees.py)"]
        MLflow["Suivi expérimental optionnel (parking/tracking.py, suivi_application.py, suivi_mlflow.py)"]
    end

    UI_Studio --> StudioAPI
    StudioAPI --> ParkingAPI
    UI_Streamlit --> CAD
    UI_Streamlit --> Optimize
    UI_Streamlit --> Assistant
    UI_Streamlit --> Exports
    UI_Streamlit --> SQLite
    CLI_Bench --> CAD
    CLI_Bench --> Optimize

    StudioAPI --> CAD
    StudioAPI --> Optimize
    StudioAPI --> Assistant
    StudioAPI --> Exports
    StudioAPI --> SQLite

    ParkingAPI --> CAD
    ParkingAPI --> Optimize
    ParkingAPI --> Exports
    ParkingAPI --> SQLite

    CAD --> Vision
    Optimize --> Roads
    CAD --> Models
    Optimize --> Models
    Roads --> Models
    Exports --> Models

    SQLite --> DVC
    SQLite --> MLflow
```

---

## 2. Diagramme des cas d’utilisation

Le diagramme ci-dessous représente les fonctionnalités réelles exposées par l'application aux trois profils d'utilisateurs (architecte/concepteur, évaluateur/enseignant, responsable MLOps/qualité).

```mermaid
flowchart LR
    Architecte["Utilisateur / Architecte"]
    Evaluateur["Enseignant / Évaluateur"]
    MLOps["Équipe MLOps / Qualité"]

    subgraph Systeme["Système Projet 13 — Implantation de parking"]
        UC_Import["Importer un plan DXF ou DWG et classer les calques (load_plan, inspect_layers)"]
        UC_Vision["Détecter les obstacles sur calques non classés via OpenCV (infer_shapes)"]
        UC_Solve["Générer et comparer jusqu'à 4 variantes A à D sous contraintes PMR (analyse)"]
        UC_Adapt["Raccorder un accès étroit, une rampe ou diagnostiquer un monte-voitures (adaptive_roads)"]
        UC_NLP["Piloter le choix ou le quota PMR en français (assistant.parse_request)"]
        UC_Export["Exporter les plans cotés DXF, le rapport PDF et l'archive ZIP/JSON (exports.py)"]
        UC_Save["Sauvegarder et relire une étude sans recalcul dans SQLite (history.py)"]
        UC_Track["Associer une étude à une version DVC et un run MLflow (tracking.py, dataset.py)"]
        UC_Bench["Mesurer les angles, la latence moyenne, le P95 et le taux d'échec (comparer_ortools.py, mesurer_performances.py)"]
    end

    Architecte --> UC_Import
    Architecte --> UC_Solve
    Architecte --> UC_Adapt
    Architecte --> UC_NLP
    Architecte --> UC_Export
    Architecte --> UC_Save

    UC_Import -. "si vision=True" .-> UC_Vision
    UC_Solve -. "si adaptive_access=True" .-> UC_Adapt
    UC_Save -. "liaison optionnelle" .-> UC_Track

    Evaluateur --> UC_Solve
    Evaluateur --> UC_Export
    Evaluateur --> UC_Bench

    MLOps --> UC_Track
    MLOps --> UC_Bench
```

---

## 3. Diagramme de séquence d’une analyse complète

Ce diagramme retrace l'exécution réelle d'une étude depuis la réception du fichier CAO et des paramètres JSON (par exemple via `POST /analyser` dans `parking_api.py` ou `POST /studio-api/solve` suivi de `POST /studio-api/save/{token}` dans `studio_api.py`) jusqu'à la persistance SQLite et la journalisation MLflow.

```mermaid
sequenceDiagram
    autonumber
    actor Client as "Client (Parkform / Streamlit / REST)"
    participant API as "API (parking_api.py / studio_api.py)"
    participant CAD as "cad.load_plan"
    participant CV as "vision.infer_shapes"
    participant OPT as "optimize.analyse"
    participant NET as "multi_aisle / adaptive_access"
    participant CPSAT as "OR-Tools CpSolver (_solve)"
    participant CIRC as "circulation.refine"
    participant HIST as "history.save_analysis"
    participant MLF as "tracking.track / suivre_etude"

    Client->>API: Fichier DXF/DWG + paramètres JSON
    API->>API: Settings.model_validate_json(parametres)
    API->>CAD: load_plan(nom, octets, settings)
    CAD->>CAD: Conversion DWG éventuelle (LibreDWG) + classification des calques
    opt settings.vision == True et calques non classés présents
        CAD->>CV: infer_shapes(unknown, boundary)
        CV-->>CAD: Éléments inférés (murs, poteaux, portes, escaliers)
    end
    CAD-->>API: Plan (boundary, features, warnings)

    API->>OPT: analyse(plan, settings)
    OPT->>OPT: Calcul de physical_obstacles et de la surface disponible usable
    OPT->>NET: Génération des voies (_roads, networks multi-allées, repli adaptive_roads)
    NET-->>OPT: Voies candidates (Road) + diagnostics d'accès

    loop Pour chaque voie candidate et chaque angle (90°, 60°, 45° ou angle fixé)
        OPT->>OPT: _candidates() (places standard + PMR à 90° + cheminements piétons)
        OPT->>OPT: _conflicts() via index spatial Shapely STRtree
        OPT->>CPSAT: _solve(profile="A", minimum=1)
        CPSAT-->>OPT: Capacité maximale par voie et angle
    end

    alt Capacité maximale == 0
        OPT-->>API: Analysis(layouts=(), notes, trials, access_diagnostics)
    else Capacité maximale > 0 (seuil minimum = ceil(0.90 * capacity))
        loop Pour chaque recherche éligible et chaque profil B, C (si min_pmr > 0), D
            OPT->>CPSAT: _solve(profile, minimum, previous) (solution optimale + alternative distincte)
            CPSAT-->>OPT: Sélections d'indices sans chevauchement
            OPT->>OPT: _score_layout() (circulation /100, score global /100, surface libre)
        end
        OPT->>OPT: _assign(pool) -> affectation distincte A, B, C, D
        opt Réseau multi-allées et places standard à 90°
            OPT->>CIRC: refine() -> allocation max-min des reculs pour B (rétention >= 95 %)
            CIRC-->>OPT: Variante B reconditionnée
        end
        OPT-->>API: Analysis(layouts=(A, B, C, D), elapsed, notes, trials)
    end

    opt Sauvegarde demandée (POST /analyser ou POST /studio-api/save/{token})
        API->>HIST: save_analysis(analysis, raw)
        HIST->>HIST: Transaction SQLite (tables plans, analyses, variantes, suivi_analyses)
        HIST->>MLF: track(analysis, generation, analyse_id)
        MLF-->>HIST: run_id MLflow (ou état dégradé sans annuler la sauvegarde)
        HIST-->>API: Résultat JSON enrichi (analyse_id, version_dvc, run_id, suivi_mlflow)
    end
    API-->>Client: Payload JSON / exports DXF, PDF, ZIP
```

---

## 4. Diagramme des classes principales

Toutes les structures de données métier de `parking/models.py` sont immuables (`frozen=True`), garantissant qu'aucune étape d'export, d'affichage ou d'historisation ne peut altérer une géométrie validée par le solveur.

```mermaid
classDiagram
    class Settings {
        +str units
        +dict layer_overrides
        +str_or_int angle
        +bool vision
        +float width
        +float depth
        +float pmr_width
        +float transfer_width
        +float pedestrian_width
        +bool multi_aisle
        +bool adaptive_access
        +int circulation_retention
        +float aisle_width
        +float clearance
        +int min_pmr
        +int variants
        +float solve_seconds
    }

    class PlanError {
        <<ValueError>>
    }

    class Feature {
        +str id
        +str layer
        +str kind
        +BaseGeometry geometry
        +bool inferred
    }

    class Plan {
        +str name
        +str source_units
        +BaseGeometry boundary
        +tuple~Feature~ features
        +dict unclassified_layers
        +tuple~str~ warnings
        +str attribution
        +of_kind(kinds) tuple~Feature~
    }

    class AccessPath {
        +str portal_id
        +LineString threshold
        +LineString path
        +BaseGeometry connector_area
        +BaseGeometry manoeuvre_area
        +float portal_width
        +float connector_width
        +float aisle_width
        +str mode
        +float turn_radius
    }

    class Road {
        +Geometry axis
        +BaseGeometry area
        +bool inferred
        +float margin
        +int bends
        +tuple~LineString~ aisles
        +tuple~LineString~ connectors
        +tuple~AccessPath~ accesses
        +int aisle_count
        +float axis_length
    }

    class Space {
        +BaseGeometry shape
        +LineString aisle_contact
        +int angle
        +float width
        +float depth
        +float obstacle_distance
        +BaseGeometry strip
        +BaseGeometry walkway
        +float walking_distance
        +float setback
        +bool accessible
    }

    class Layout {
        +str id
        +str title
        +tuple~Space~ spaces
        +Road road
        +BaseGeometry walkway
        +str score_status
        +str profile
        +BaseGeometry residual
        +float circulation
        +float score
        +float walk
        +int pmr
        +int count
    }

    class Analysis {
        +Plan plan
        +Settings settings
        +BaseGeometry usable
        +tuple~Layout~ layouts
        +float elapsed
        +tuple~str~ notes
        +tuple~dict~ trials
        +tuple~dict~ access_diagnostics
        +diagnostics_for(layouts) tuple~dict~
        +residual_areas(layout) dict
        +indicators(layout) dict
    }

    class _Search {
        +Road road
        +list~Space~ candidates
        +set conflicts
        +list selections
    }

    class Generation {
        +str generation_id
        +str plan_sha256
        +str version_dvc
        +str run_id
        +str suivi_mlflow
        +new(digest, version) Generation
    }

    Plan "1" *-- "*" Feature : contient
    Road "1" *-- "*" AccessPath : raccorde
    Layout "1" *-- "1" Road : emprunte
    Layout "1" *-- "*" Space : implante
    Analysis "1" *-- "1" Plan : étudie
    Analysis "1" *-- "1" Settings : applique
    Analysis "1" *-- "0..4" Layout : retient
    _Search "1" o-- "1" Road : évalue
    _Search "1" o-- "*" Space : filtre
    Generation ..> Analysis : trace
```

---

## 5. Critères, objectifs CP-SAT et poids des variantes A à D

Cette section documente la formulation mathématique exacte implémentée dans `parking/optimize.py` (`_solve`, `_score_layout`, `_assign`), `parking/circulation.py` (`refine`) et `parking/exports.py` (`WEIGHTS`, `_weights`).

### 5.1 Contraintes communes à toutes les variantes (`_solve`)

Pour une voie candidate `road` et un angle de stationnement standard ($\theta \in \{90^\circ, 60^\circ, 45^\circ\}$ en mode `"auto"`, ou $0^\circ$ en créneau manuel), `_candidates()` discrétise les positions le long des façades d'allées avec un pas par défaut `DEFAULT_GRID_STEP = 0.25 m`. Les places PMR sont **toujours implantées à $90^\circ$**, accompagnées de leur bande de transfert (`transfer_width = 0.8 m`) et d'un cheminement piéton continu (`pedestrian_width = 1.5 m`) relié à un accès piéton sans traverser aucune autre place.

Soit $N$ le nombre de places candidates et $x_i \in \{0, 1\}$ la variable booléenne CP-SAT indiquant si la candidate $i$ est retenue :

1. **Non-chevauchement géométrique (`_conflicts`)** : pour toute paire $(a, b)$ dont les emprises se recouvrent sur plus de `AREA_EPS = 1e-6 m²` ou dont le cheminement PMR `walkway` empiète sur une autre place de plus de `1e-6 m²` :
   $$x_a + x_b \le 1$$
2. **Plancher de capacité** :
   - Lors de la passe initiale (profil **A**) qui détermine la capacité maximale globale $C_{\max}$ tous angles et toutes voies confondus : $\sum_i x_i \ge 1$.
   - Lors de la génération des variantes alternatives (**B**, **C**, **D**) :
     $$\sum_{i=0}^{N-1} x_i \ge \max\!\bigl(1,\; \lceil 0{,}90 \cdot C_{\max} \rceil\bigr)$$
     Toute variante alternative conserve ainsi **au moins 90 %** de la meilleure capacité trouvée sur le plan.
3. **Respect du quota PMR** : en notant $\mathcal{P}$ l'ensemble des indices de places PMR candidates :
   - Profils **A**, **B**, **D** : $\sum_{i \in \mathcal{P}} x_i \ge \text{min\_pmr}$.
   - Profil **C** : $\sum_{i \in \mathcal{P}} x_i = \text{min\_pmr}$ (si $\text{min\_pmr} = 0$, la variante **C** est désactivée et une note explicite est ajoutée).
4. **Diversité entre variantes (`previous`)** : lorsqu'une seconde passe cherche une alternative distincte sur la même voie, une distance de Hamming d'au moins 2 places est imposée vis-à-vis de chaque sélection précédente $V$ :
   $$\sum_{i \in V} (1 - x_i) + \sum_{i \notin V} x_i \ge 2$$
5. **Paramétrage déterministe du solveur** : `num_search_workers = 1`, `random_seed = 13`, budget `max_time_in_seconds = settings.solve_seconds` (`3,0 s` par défaut, réglable de `1` à `30 s` par appel CP-SAT).

### 5.2 Fonctions objectifs locales CP-SAT par profil (`_solve`)

Le solveur manipule des coefficients entiers. Le code définit trois sommes linéaires auxiliaires et une constante de séparation lexicographique `tie_bound` :

- $\text{total} = \sum_{i=0}^{N-1} x_i$ et $\text{pmr} = \sum_{i \in \mathcal{P}} x_i$ ;
- $\text{gap} = \sum_{i=0}^{N-1} \text{round}\bigl(100 \cdot \min(d_{\text{obs}, i},\; 3)\bigr) \, x_i$ (dégagement aux obstacles/limites plafonné à $3\text{ m}$, exprimé en centimètres, donc borné par $300 N$) ;
- $\text{walk} = \sum_{i \in \mathcal{P}} \text{round}(100 \cdot d_{\text{marche}, i}) \, x_i$ (distance de marche PMR cumulée en centimètres) ;
- $\text{tie\_bound} = 1 + 301 N$ (strictement supérieur à toute valeur possible de $\text{gap}$, ce qui garantit un ordre lexicographique exact) ;
- $\text{setback} \in \{0, \dots, 1000\}$, variable entière bornée pour toute place active ($x_i = 1$) par :
  $$\text{setback} \le \text{round}\!\left(1000 \cdot \min\!\left(1,\; \frac{\text{setback}_i}{L_{\text{voie}} / 2}\right)\right)$$

| Variante | Objectif maximisé dans CP-SAT (`optimize.py:401-421`) | Rôle exact et compromis |
|---|---|---|
| **A · Capacité** | $\text{tie\_bound} \cdot \text{total} + \text{gap} - 40 \cdot \text{pmr}$ | Maximise **strictement en priorité le nombre total de places**, départage les ex æquo par l'éloignement aux obstacles (`gap`), et pénalise légèrement (`-40`) l'ajout de places PMR surnuméraires plus larges (`3,30 m` contre `2,50 m`) au-delà du quota demandé. |
| **B · Circulation** | $\bigl(\text{setback} \cdot (N + 1) + \text{total}\bigr) \cdot \text{tie\_bound} + \text{gap} - 40 \cdot \text{pmr}$ | Maximise **en priorité le recul minimal en bout de rangée et aux virages** (`setback`, jusqu'à une demi-largeur de voie), puis la capacité ($\ge 90\ \% \text{ de } C_{\max}$), puis `gap`. Sur un réseau multi-allées à $90^\circ$, `circulation.refine()` reconditionne en outre les travées standard par allocation **max-min** en conservant au moins `circulation_retention` (**95 %** par défaut) des places de A. |
| **C · Accès PMR** | $\bigl(\text{total} - (N + 1) \cdot \text{walk}\bigr) \cdot \text{tie\_bound} + \text{gap}$ | Active uniquement si $\text{min\_pmr} \ge 1$. Le nombre de PMR étant fixé à `min_pmr`, minimiser `walk` **minimise exactement le trajet PMR moyen vers les accès piétons** en priorité absolue (sous $\text{total} \ge \lceil 0{,}90 \cdot C_{\max} \rceil$), puis maximise le nombre de places et `gap`. |
| **D · Compromis** | $\text{round}\!\left(\frac{400\,000}{C_{\max}}\right) \text{total} + 125\,\text{setback} + \text{footprint} - \max\!\left(1, \text{round}\!\left(\frac{86}{\max(\text{min\_pmr}, 1)}\right)\right)\text{walk}$ | Substitut linéaire entier ($\times 10\,000$) du score global `/100`, où $\text{footprint} = \sum_i \text{round}(100\,000 \cdot \text{aire}(s_i) / \text{aire}(\text{usable})) x_i$ et où le coefficient $86$ linéarise localement $25 \cdot \frac{10}{10 + \bar{d}}$ autour d'un trajet PMR de référence ($\approx 7\text{ m}$). Toutes les solutions candidates sont ensuite réévaluées avec la formule non linéaire exacte. |

### 5.3 Indice de circulation (`/100`) et Score global (`/100`)

Une fois une sélection issue du solveur, `_score_layout()` (`optimize.py:453-468`) calcule sur le plan complet deux indicateurs normalisés sur 100 :

#### Indice de circulation géométrique (`circulation`, sur 100 points)

$$\text{Circulation} = \underbrace{50 \cdot \min\!\left(1,\; \frac{\min_{s \in \text{places}} \text{setback}(s)}{L_{\text{voie}} / 2}\right)}_{\text{Recul aux extrémités et virages (50 pts)}} + \underbrace{25 \cdot \min\bigl(1,\; \text{margin}_{\text{voie}}\bigr)}_{\text{Marge latérale aux obstacles (25 pts)}} + \underbrace{\frac{25}{1 + \text{bends}}}_{\text{Rectitude du réseau (25 pts)}}$$

- **Recul des places (0 à 50 pts)** : atteint le maximum de 50 points dès que la place la plus exposée laisse au moins une demi-largeur d'allée ($L_{\text{voie}} / 2$, soit $3{,}00\text{ m}$ pour une voie de $6{,}00\text{ m}$) avant l'extrémité ou le virage.
- **Marge latérale de voie (0 à 25 pts)** : distance minimale hors seuils entre la voie et les murs/obstacles, saturée à $1{,}00\text{ m}$.
- **Rectitude (0 à 25 pts)** : vaut $25$ pour une allée droite sans virage ($\text{bends} = 0$), $12{,}5$ pour un coude ($\text{bends} = 1$), etc. Dans un réseau multi-allées, chaque jonction avec la voie transversale ajoute un virage.

#### Pondération du score global (`score`, sur 100 points)

Les poids nominaux déclarés dans `exports.py` (`WEIGHTS = {"capacite": 40, "circulation": 25, "acces_pmr": 25, "occupation": 10}`) se traduisent dans `_score_layout()` par :

| Composante | Clé JSON (`notation.poids_normalises`) | Poids si `min_pmr >= 1` | Poids renormalisé si `min_pmr == 0` | Formule exacte (points avant renormalisation) |
|---|---|---:|---:|---|
| **Capacité relative** | `capacite` | **40,00 %** (`0.40`) | **53,33 %** (`40 / 75`) | $40 \times \dfrac{\text{count}}{C_{\max}}$ |
| **Circulation** | `circulation` | **25,00 %** (`0.25`) | **33,33 %** (`25 / 75`) | $0{,}25 \times \text{Circulation}$ |
| **Accès PMR** | `acces_pmr` | **25,00 %** (`0.25`) | **0,00 %** (`0`) | $25 \times \dfrac{10}{10 + \bar{d}_{\text{PMR}}}$ (avec $\bar{d}_{\text{PMR}}$ trajet moyen en m) |
| **Occupation du sol** | `occupation` | **10,00 %** (`0.10`) | **13,33 %** (`10 / 75`) | $10 \times \dfrac{\text{aire}(\bigcup_{s} \text{shape}(s))}{\text{aire}(\text{usable})}$ |

> [!IMPORTANT]
> Seule l'aire occupée par les **places de stationnement** (`taken.area`) entre au numérateur du critère d'occupation (10 %). Les surfaces de voirie et de cheminement piéton n'y sont volontairement pas récompensées afin qu'un tracé détourné ne puisse jamais gonfler artificiellement le score global. Lorsque `min_pmr == 0`, le score partiel sur 75 points est divisé par `0.75` (`score /= 0.75`) pour rester exprimé sur 100.

### 5.4 Sélection finale et unicité des variantes (`_assign`)

Toutes les implantations distinctes (au sens de l'empreinte WKB normalisée des places standard et PMR) générées à travers les voies et angles éligibles sont réunies dans `pool`. La fonction `_assign()` (`optimize.py:471-497`) extrait **sans remise** une solution unique par profil demandé dans l'ordre **A → B → C → D** selon les clés de tri lexicographiques suivantes :

- **A · Capacité (`variante-01`)** : `(layout.count, sum(min(s.obstacle_distance, 3) for s in layout.spaces), -layout.pmr)`
- **B · Circulation (`variante-02`)** : `(layout.circulation, layout.count, layout.score)` (suivi de `circulation.refine` sur réseau multi-allées à $90^\circ$)
- **C · Accès PMR (`variante-03`, si `min_pmr > 0`)** : `(-layout.walk, layout.count, layout.score)`
- **D · Compromis (`variante-04`)** : `(layout.score, layout.count, layout.circulation)`

Si l'optimum intrinsèque d'un profil a déjà été attribué à un profil prioritaire (par exemple lorsque la solution de capacité maximale possède aussi le meilleur score global), `_assign()` sélectionne la meilleure implantation distincte restante dans `pool` et consigne une observation explicite dans `analysis.notes`.

---

## 6. Gestion des cas limites et garanties géométriques

Les tests automatisés (`tests/test_cas_limites_ortools.py`, `tests/test_access_regressions.py`, `tests/test_ortools_benchmark.py`) vérifient le comportement défensif du moteur face aux entrées extrêmes :

1. **Aucun plan réalisable** : emprise saturée d'obstacles/exclusions, terrain trop étroit pour inscrire une voie et une rangée, accès véhicule plus étroit que l'allée en mode classique, mur bloquant derrière un seuil en mode adaptatif ou monte-voitures sans spécification de plateforme. Le moteur ne lève aucune exception non gérée : il retourne `Analysis(layouts=())`, marque chaque angle testé `"Sans solution"` dans `trials`, documente la cause dans `notes` / `access_diagnostics`, et l'API d'export renvoie `HTTP 422`.
2. **Quota PMR excessif ou irréalisable** : lorsque `min_pmr` dépasse le nombre de candidats PMR géométriquement constructibles, lorsque les candidats PMR individuels se chevauchent mutuellement (incompatibilité prouvée `INFEASIBLE` par CP-SAT), ou lorsqu'un accès piéton est isolé par des murs, aucune variante partielle ne déroge jamais au quota : `layouts` reste vide (`()`).
3. **Dimensions et paramètres invalides** :
   - Validation déclarative **Pydantic (`Settings`)** rejetant par `ValidationError` toute dimension hors gabarit (`width` $\notin [1{,}8;\,4{,}0]\text{ m}$, `depth` $\notin [3{,}5;\,8{,}0]\text{ m}$, `pmr_width` $\notin [2{,}8;\,5{,}0]\text{ m}$, `transfer_width` $\notin [0{,}5;\,1{,}8]\text{ m}$, `pedestrian_width` $\notin [0{,}9;\,3{,}0]\text{ m}$, `aisle_width` $\notin [3{,}0;\,9{,}0]\text{ m}$, `clearance` $\notin [0{,}0;\,2{,}0]\text{ m}$, `min_pmr` $\notin [0;\,20]$, `solve_seconds` $\notin [1;\,30]\text{ s}$).
   - Garde-fous métier **`PlanError`** dans `cad.load_plan` (emprise $< 10\text{ m}^2$ ou envergure $> 600\text{ m}$, fichier vide ou $> 100\text{ Mo}$, $> 100\,000$ entités) et dans `optimize.analyse` (`transfer_width >= pmr_width`), traduits en `HTTP 422` par FastAPI.

---

## 7. Campagne de performance (latence moyenne, P95 et taux d’échec)

Le script `mesurer_performances.py` répète la chaîne complète (`cad.load_plan` + `optimize.analyse`) sur 5 plans représentatifs couvrant l'ensemble des modes du moteur (angles automatiques, vision OpenCV, réseau multi-allées, géométrie non convexe en L et accès adaptatif sur rampe étroite) et exporte les mesures brutes dans `resultats/performances_ortools.json` et `resultats/performances_ortools.csv` (hors suivi Git).

Commande de reproduction :

```powershell
.\.venv\Scripts\python.exe .\mesurer_performances.py --repetitions 5
```

### Résultats mesurés (commit de référence `07ce68d`, 5 plans × 5 répétitions = 25 calculs)

Centiles calculés par interpolation linéaire (`interpolation_lineaire_R7`), avec `solve_seconds = 3.0 s`, `min_pmr = 2`, `variants = 4` et `grid_step = 0.25 m` :

| Identifiant | Fichier CAO et mode testé | Succès | Taux d’échec | Latence moyenne | P95 | Médiane (P50) | Min .. Max | Lecture CAO | Optimisation | Capacité max | Score max |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `garage` | `01_plan_test_m.dxf` (auto 90/60/45°) | 5 / 5 | **0,00 %** | **984,87 ms** (`0,9849 s`) | **1 037,42 ms** (`1,0374 s`) | `0,9643 s` | `0,955 .. 1,048 s` | `19,2 ms` | `965,6 ms` | 24 | 77,00 |
| `vision` | `plan_vision.dxf` (`vision=True`, OpenCV) | 5 / 5 | **0,00 %** | **1 519,25 ms** (`1,5193 s`) | **1 572,76 ms** (`1,5728 s`) | `1,5202 s` | `1,463 .. 1,585 s` | `34,4 ms` | `1 484,8 ms` | 26 | 78,03 |
| `contour` | `terrain-exemple.dxf` (multi-allées, grand parc) | 5 / 5 | **0,00 %** | **39 695,68 ms** (`39,6957 s`) | **39 913,45 ms** (`39,9135 s`) | `39,7465 s` | `39,327 .. 39,951 s` | `6,3 ms` | `39 689,4 ms` | 76 | 74,22 |
| `aile_l` | `synthetiques/S02_aile_L.dxf` (forme en L) | 5 / 5 | **0,00 %** | **446,98 ms** (`0,4470 s`) | **460,03 ms** (`0,4600 s`) | `0,4428 s` | `0,434 .. 0,460 s` | `15,0 ms` | `432,0 ms` | 13 | 74,97 |
| `rampe_adaptative` | `Tanger_Mghogha_05_rampe_estimation.dxf` (`adaptive_access=True`) | 5 / 5 | **0,00 %** | **420,90 ms** (`0,4209 s`) | **442,92 ms** (`0,4429 s`) | `0,4178 s` | `0,403 .. 0,448 s` | `17,2 ms` | `403,7 ms` | 5 | 57,09 |
| **GLOBAL** | **Ensemble de la campagne (25 exécutions)** | **25 / 25** | **0,00 %** | **8 613,54 ms** (`8,6135 s`) | **39 760,19 ms** (`39,7602 s`) | **`0,9643 s`** | `0,403 .. 39,951 s` | `18,4 ms` | `8 595,1 ms` | — | — |

### Analyse technique des mesures

- **Plans courants de sous-sol et garages (5 à 26 places)** : le pipeline complet s'exécute entre **0,42 s et 1,52 s** en moyenne (médiane globale à **0,96 s**), avec une très faible dispersion entre répétitions (écart-type $< 40\text{ ms}$) grâce au paramétrage déterministe de CP-SAT (`num_search_workers = 1`, `random_seed = 13`).
- **Grand terrain multi-allées (`terrain-exemple.dxf`, 76 places)** : la présence de plusieurs réseaux multi-allées denses amène plusieurs sous-problèmes CP-SAT (angles × réseaux × profils A–D et alternatives distinctes) jusqu'au budget unitaire `solve_seconds = 3.0 s`, plafonnant la latence totale autour de **39,7 s** (P95 global à **39,76 s**). Ce plafond temporel garantit que le calcul termine toujours en temps borné tout en livrant 4 variantes valides.
- **Part de la lecture CAO et d'OpenCV** : l'extraction vectorielle `ezdxf` et la détection OpenCV représentent en moyenne **18,4 ms** (`0,21 %` du temps total) ; plus de `99,7 %` du temps est consacré à la génération géométrique et à la preuve d'optimalité/faisabilité sous contraintes CP-SAT.
- **Taux d'échec** : **0,00 % (`0 / 25`)** sur le corpus de plans réalisables. L'option `--inclure-cas-echec` permet d'inclure en complément le cas témoin `Tanger_Mghogha_02_monte_voitures_estimation.dxf` (monte-voitures sans spécification de plateforme), comptabilisé comme `sans_solution` afin de vérifier la détection automatique des cas bloquants en campagne.
