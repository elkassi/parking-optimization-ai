# Historique des études et jeux de plans

## Démonstration pour la soutenance

Dans le dossier **Projet 13 - Application**, ouvrez **Ouvrir Parkform.bat** une première fois. Puis lancez **Synchroniser DVC.bat**. Pour montrer aussi la première interface, utilisez **Ouvrir les deux interfaces.bat**. Parkform s’ouvre sur le port 8517 et Streamlit sur le port 8515. Les deux lisent le même fichier SQLite local. Les calculs en cours restent propres à chaque interface.

1. Dans Parkform, ouvrez **Historique, données et versions** (icône d’horloge en haut à droite), puis **Données et versions**. Montrez le pointeur DVC, le fichier, le cache et l’index SQLite. Dépliez la version pour voir les trois DXF. Les unités d’origine sont le mètre, le centimètre et le millimètre. Les trois plans mesurent 34 × 22 m après conversion.
2. Choisissez **Garage annoté**, cliquez sur **Enregistrer** et ouvrez **Historique local**. Dépliez **Références de l’étude**. L’empreinte SHA-256 identifie le dessin, la version DVC identifie le jeu de plans et l’identifiant de génération distingue les calculs. Le lien MLflow apparaît si le suivi a réussi.
3. Passez le minimum de places PMR à trois, générez les variantes et enregistrez à nouveau. **Plans** compte les études par fichier. Dans **Historique local**, les deux études partagent la même empreinte et ont des identifiants distincts. Rouvrez la première, puis téléchargez son JSON. Aucun recalcul n’est nécessaire.
4. Lancez **Verifier API.bat**. Le script démarre un serveur isolé sur un port libre, génère une clé temporaire et utilise une base jetable. Il affiche les codes reçus sans révéler la clé. La vérification peut tourner pendant la démonstration de Parkform.

| Réponse observée | Explication à donner |
| --- | --- |
| 200 sur la santé du serveur | Le serveur répond sans exposer les études. |
| 401 sur deux demandes | Le premier appel omet la clé et le second fournit une clé erronée. Le serveur rejette les deux avant de lire un dessin. |
| 200 sur les deux adresses de l’historique | Avec la bonne clé, un client récent et un ancien client peuvent consulter les mêmes données. |
| 429 et délai de reprise | Le test limite volontairement le serveur à quatre appels en une minute, échecs compris. Changer d’adresse ne réinitialise pas le compteur. |

Les fichiers SQLite restent sur le poste. La base par défaut est `.runtime/parking.sqlite3`. Définissez `PARKING_DB_PATH` avant le lancement pour en sélectionner une autre. La synchronisation DVC partage le jeu de plans de référence. Elle ne partage pas les études privées.

## API FastAPI

Les exemples PowerShell partent du dossier de l’application. Pour activer la clé sur Parkform et son API, fermez un éventuel serveur déjà ouvert sur le port 8517, puis exécutez les commandes suivantes. La saisie est masquée. Utilisez une clé non vide en caractères ASCII, sans espaces.

```powershell
$env:P13_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Clé API' -AsSecureString)).Password
if (-not $env:P13_API_KEY.Trim()) { throw "Clé obligatoire" }
& ".\Ouvrir Parkform.bat"
```

Ne transmettez jamais la clé dans une URL, une capture ou un commit. Une fois le serveur arrêté, effacez la variable de session avec `Remove-Item Env:P13_API_KEY`.

Dans [Parkform](http://127.0.0.1:8517/), saisissez la clé dans le champ masqué. La page la garde en mémoire jusqu’au rechargement. Dans [Swagger](http://127.0.0.1:8517/docs), sélectionnez **Authorize** et saisissez la même clé. Essayez **POST /api/v1/analyser** avec `exemples/01_plan_test_m.dxf` dans `fichier` et `{}` dans `parametres`. Copiez l’identifiant reçu pour relire l’étude.

| Opération | Résultat |
| --- | --- |
| `GET /api/v1/sante` | Vérifie que le serveur répond. |
| `GET /api/v1/demo` | Calcule une démonstration sans créer d’étude. |
| `POST /api/v1/analyser` | Calcule et enregistre le résultat avec ses références SQLite, DVC et MLflow si disponibles. |
| `GET /api/v1/analyses?limite=20&decalage=0` | Liste les études récentes, avec une limite de 1 à 100. |
| `GET /api/v1/analyses/{analyse_id}` | Relit le résultat d’origine avec ses géométries. |
| `POST /api/v1/exporter/{format}` | Produit un DXF, un PDF ou un ZIP sans enregistrer d’étude. |
| `GET /api/v1/studio/catalog?section=versions&limit=10&offset=0` | Consulte le catalogue en lecture seule. Les sections disponibles sont `studies`, `plans` et `versions`. |

Le serveur autonome du port 8514 fournit les six premières routes. Le serveur Parkform fournit aussi les opérations de l’interface sous `/api/v1/studio/`. Les anciennes adresses telles que `/analyses` et `/studio-api/plans` restent actives. Swagger présente les adresses versionnées. Les deux serveurs partagent le contrôle d’accès et le code métier.

- Les appels métier exigent l’en-tête `X-API-Key` dès qu’une clé est configurée. Les deux lanceurs Windows autorisent la démonstration sans clé uniquement sur la boucle locale avec `P13_LOCAL_DEMO=1`. Un démarrage direct sans clé ni mode de démonstration refuse ces appels. La page de connexion, les ressources graphiques, la documentation et la santé restent publiques.
- Le quota par défaut est de 120 demandes par adresse cliente sur une fenêtre glissante de 60 secondes. `P13_RATE_LIMIT` et `P13_RATE_WINDOW_SECONDS` acceptent des entiers positifs au démarrage. Le quota appartient au processus, y compris pour les anciennes routes. Le serveur renvoie `Retry-After` en secondes en cas de dépassement. Utilisez un seul processus pour cette démonstration locale.
- Une étude inconnue donne 404, un plan illisible ou des réglages invalides donnent 422 et une base indisponible donne 503. Un plan valide sans solution conserve le diagnostic et zéro variante.

## Exécuter Parkform avec Docker

Dans PowerShell, depuis le dossier de l’application, lancez Docker Desktop en mode Linux puis exécutez les commandes suivantes.

```powershell
docker build -t parkform:backend .
$env:P13_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Clé API' -AsSecureString)).Password
docker run --rm --name parkform-demo -p 127.0.0.1:8527:8517 -e P13_API_KEY -v parkform-etudes:/data parkform:backend
```

Ouvrez [Parkform dans Docker](http://127.0.0.1:8527/) ou [Swagger](http://127.0.0.1:8527/docs). Le port 8527 évite un conflit avec Parkform installé sous Windows. Arrêtez avec **Ctrl+C** puis exécutez `Remove-Item Env:P13_API_KEY` dans cette console. Le volume `parkform-etudes` conserve la base du conteneur indépendamment de la base Windows.

L’image démarre sous un utilisateur sans privilèges et exige une clé. Elle contient Parkform, FastAPI, les plans de démonstration et le pointeur DVC. Les données privées et les bases locales sont exclues. Le conteneur ne fournit ni Streamlit, ni la synchronisation DVC, ni le serveur MLflow, ni le convertisseur LibreDWG. Pour montrer le cache DVC vérifié et les trois plans indexés, utilisez la copie Windows synchronisée. Pour Docker, choisissez un DXF.

Les fichiers `requirements*.txt` fixent les versions des dépendances directes. Python 3.12 est le minimum requis (Python 3.13 recommandé). NumPy 2.5.5 et scikit-learn 1.10.0 sont fixés pour l’ensemble de l’application. Pour contrôler les tests du backend depuis l’environnement de développement, lancez les commandes suivantes.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q tests/test_api_access.py tests/test_studio_catalog.py
.\.venv\Scripts\python.exe -m pytest -q
```

## Organisation de SQLite

Le [schéma SQL](parking/schema.sql) est créé automatiquement. Une sauvegarde écrit l’étude et toutes ses variantes dans une seule transaction.

| Table | Contenu |
| --- | --- |
| `plans` | Un enregistrement par empreinte SHA-256 des octets d’origine, avec le premier nom du fichier et la date. |
| `analyses` | Un identifiant par exécution, le plan, la date, les paramètres, le résultat commun et la version DVC associée. |
| `variantes` | Le profil, la position dans le résultat, le total, les places PMR, les indicateurs et la géométrie. |
| `jeux` | Les versions DVC indexées et la date du dernier import de chacune. |
| `jeu_plans` | Le lien entre une version et ses plans, avec le fichier, l’unité source et les dimensions en mètres. |
| `suivi_analyses` | Une ligne par nouvelle étude. La contrainte unique sur `generation_id` empêche d’enregistrer deux fois le même calcul Streamlit. |

La première écriture ajoute la table de suivi aux bases de version 1. Les cinq tables initiales restent compatibles. Consulter une base antérieure ne la transforme pas. Ses anciennes études gardent leurs valeurs et apparaissent avec l’état `historique`, sans identifiants de génération ou de run inventés.

Pour montrer les résultats dans un lecteur SQLite, ouvrez la base et exécutez cette requête.

```sql
SELECT a.cree_le, a.fichier, v.profil, v.total, v.pmr, a.version_dvc
FROM analyses AS a
LEFT JOIN variantes AS v ON a.analyse_id = v.analyse_id
ORDER BY a.cree_le DESC, v.position;
```

## Suivi facultatif d’une étude

Le backend appelle `parking.suivi_application.suivre_etude(etude)` si ce module est disponible. Le script `suivi_mlflow.py` de comparaison des benchmarks reste indépendant. Sur la branche backend seule, l’absence de l’adaptateur donne l’état `indisponible`. L’enregistrement local continue de fonctionner.

- **Streamlit** attribue un `generation_id` au résultat accepté, y compris après une demande PMR. La version du jeu est celle connue pour l’empreinte à cet instant. Les changements d’affichage conservent ce calcul. Le premier appel au fournisseur transmet `analyse_id=None` et `run_id=None`. À la sauvegarde, un second appel complète le même run avec l’identifiant SQLite. Si la création a échoué, le backend conserve cet état sans créer un second run.
- **FastAPI** effectue un seul appel après la sauvegarde. Chaque nouveau POST représente une étude distincte.
- **Contrat partagé** — [tracking.py](parking/tracking.py) fournit aussi `plan_sha256`, `version_dvc`, `parametres`, `temps_secondes` et `variantes` (profil, id, indicateurs). Le fournisseur déduplique par `generation_id` et renvoie le même identifiant de run ou `None`. Le dessin, le chemin, les géométries et les noms des calques privés ne sont pas transmis. Les paramètres omettent donc `layer_overrides`.
- **Persistance** — SQLite valide d’abord l’étude et les variantes, hors de tout appel au fournisseur. Une transaction courte confirme ensuite le lien. Aucun accès MLflow pendant la consultation.

| État de suivi | Interprétation |
| --- | --- |
| `lie` | L’identifiant du run est confirmé et enregistré. |
| `indisponible` / `desactive` | Le module manque ou le fournisseur n’a renvoyé aucun identifiant. |
| `erreur` | La création du run a échoué. |
| `liaison_incomplete` | Un run de génération existe, mais son rattachement à l’étude n’a pas été confirmé. |
| `en_attente` | SQLite conserve l’étude. La mise à jour du lien est en cours ou n’a pas abouti. Vérifier la génération avant toute intervention. |
| `historique` | Étude enregistrée avant la mise en place du suivi. |

Le test [test_tracking.py](tests/test_tracking.py) fournit un substitut temporaire. Pour la recette avec le module de la branche MLflow, vérifier dans l’interface MLflow qu’un seul run correspond au calcul, puis comparer son identifiant, son empreinte, sa version DVC et ses indicateurs avec le JSON de l’étude.

## Récupérer les données avec DVC · tâche #2

**DVC signifie Data Version Control.** L’équipe peut récupérer la même version du garage de démonstration. Les trois DXF décrivent le même garage en mètres, centimètres et millimètres. Une fois toutes les coordonnées converties en mètres, chaque plan mesure 34 × 22 m à 1 mm près. Les dessins de l’enseignant sont exclus du jeu. Le DWG déclare des pouces et son échelle reste à confirmer.

### Pour chaque membre de l’équipe

Si vous travaillez sur une autre branche, gardez votre dossier de travail intact. Ouvrez PowerShell dans un dossier parent, puis récupérez une copie séparée de `backend` pour la démonstration. Git et Python 3.13 sont recommandés sous Windows.

```powershell
git clone --single-branch --branch backend https://github.com/elkassi/parking-optimization-ai.git parking-demo
cd "parking-demo\Projet 13 - Application"
& '.\Synchroniser DVC.bat'
```

Dans l’Explorateur Windows, un double-clic sur **Synchroniser DVC.bat** fait la même synchronisation. Le premier lancement installe DVC dans `.tools\dvc`. Le script télécharge le fichier de test avec `dvc pull`, contrôle sa version et inscrit les trois fichiers dans votre base SQLite locale. La première installation demande Internet. Aucun compte DVC n’est nécessaire.

Lancez ensuite **Demarrer.bat**, enregistrez une étude du garage annoté et ouvrez **Historique local → Références et paramètres**. La première version publiée commence par `md5:02df6130`. L’identifiant d’analyse est propre à chaque enregistrement.

Pour actualiser cette copie plus tard, utilisez `git pull --ff-only` dans la copie de démonstration puis relancez **Synchroniser DVC.bat**. Gardez votre branche habituelle pour développer et publier vos changements.

### Ce qui est partagé

| Outil | Fonction dans le projet |
| --- | --- |
| Git et GitHub | Distribuent le code, les exemples, le [pointeur DVC](donnees/garage.json.dvc) et la [configuration de téléchargement](../.dvc/config). |
| DVC | Retrouve la version demandée du jeu de test et place le fichier vérifié dans `donnees/garage.json`. |
| SQLite | Garde l’historique de chaque poste. La sauvegarde relie l’empreinte du dessin à sa version DVC si elle a été indexée. |
| MLflow | Compare les benchmarks. Le suivi des études utilise l’adaptateur facultatif de la tâche #6. |

Le stockage HTTP `equipe` est public et en lecture seule. Pour ce petit exemple de 51 456 octets, [une copie du fichier de démonstration](../dvc-public/README.md) est conservée dans Git et servie par GitHub à partir d’un commit précis. Le fichier de travail, le cache DVC et les bases SQLite restent locaux. Les téléchargements se font par [`dvc pull`](https://doc.dvc.org/command-reference/pull). L’envoi direct par `dvc push` vers cette adresse HTTP est indisponible.

### Vérification manuelle

Pour consulter le diagnostic sans écrire dans SQLite, exécutez `.\.venv\Scripts\python.exe gerer_donnees.py etat` ou ouvrez **Données et versions**. Le diagnostic vérifie le pointeur, le fichier du garage, le cache DVC 3 configuré dans le dépôt et l’index SQLite de cette copie. Pour un cache global personnalisé, confirmez avec `dvc status donnees/garage.json.dvc`.

Si le fichier ou le cache est modifié, conservez d’abord une copie de vos changements. Pour récupérer un fichier absent ou réparer un index incomplet, relancez **Synchroniser DVC.bat** dans la copie concernée. L’indexation vérifie les trois DXF puis rétablit les entrées manquantes sans dupliquer la version. Régénérez une étude après la synchronisation pour qu’elle puisse porter la nouvelle référence.

Avec DVC installé, lancez ces commandes dans **Projet 13 - Application**. Elles ne nécessitent aucun accès aux dossiers d’un autre membre.

```powershell
dvc remote list
dvc pull -r equipe donnees/garage.json.dvc
dvc status -c -r equipe
```

Si vous utilisez le lanceur Windows, remplacez `dvc` par `.\.tools\dvc\Scripts\dvc.exe`. La commande `.\.tools\dvc\Scripts\python.exe gerer_donnees.py indexer` vérifie et indexe uniquement un fichier déjà présent. Une étude enregistrée avant cette indexation garde sa version initiale, éventuellement vide.

### Mettre à jour le jeu synthétique

Pour une nouvelle version, le responsable du backend régénère le JSON avec `gerer_donnees.py generer`, vérifie son contenu et exécute `dvc add donnees/garage.json`. Après contrôle, il ajoute uniquement l’objet synthétique correspondant à la nouvelle empreinte sous `dvc-public/files/md5` et autorise ce chemin exact dans le fichier d’exclusion. Les anciennes versions doivent rester disponibles. Il publie la copie vérifiée, puis référence ce commit dans la configuration DVC avec le nouveau pointeur. Il vérifie le téléchargement depuis un clone vierge avant de proposer une fusion.

Le dépôt public de démonstration ne convient pas aux données confidentielles. Si le volume ou le nombre de contributeurs augmente, privilégiez un [stockage DVC partagé avec droits d’écriture](https://doc.dvc.org/user-guide/data-management/remote-storage) et conservez les identifiants hors de Git.

### Régénérer le jeu sans accès au stockage HTTP

Si les dépendances de développement sont installées, la commande `.\.venv\Scripts\python.exe gerer_donnees.py` peut reconstruire le fichier manquant à partir des DXF synthétiques. Elle en vérifie la taille, l’empreinte du pointeur DVC et la concordance avec les sources avant l’indexation.
