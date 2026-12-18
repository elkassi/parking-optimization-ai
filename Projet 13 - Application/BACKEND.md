# Historique des études et jeux de plans

## Démonstration en deux minutes

1. Dans **Projet 13 - Application**, lancez **Demarrer.bat**. Le garage annoté s’ouvre automatiquement.
2. Dans **Comparaison**, relevez les résultats de A à D. Cliquez sur **Enregistrer l’étude** dans la barre latérale.
3. Changez l’angle ou le minimum PMR. Cliquez sur **Générer les variantes**, puis sur **Enregistrer l’étude**.
4. Fermez et relancez l’application. Dans **Historique local**, sélectionnez la première étude. Vérifiez les nombres de places et ouvrez **Références et paramètres**.
5. Téléchargez le JSON complet. Deux essais du même fichier ont la même empreinte SHA-256 et des identifiants d’analyse distincts. La consultation ne relance pas le calcul enregistré.

Les deux interfaces utilisent le même fichier local, `.runtime/parking.sqlite3`. L’historique est propre à chaque poste. La variable `PARKING_DB_PATH` permet de choisir un autre fichier, par exemple une base de test. Les fichiers SQLite sont exclus de Git.

## API FastAPI · tâche #1

Les commandes PowerShell de ce guide partent du dossier **Projet 13 - Application** après un premier lancement de **Demarrer.bat**.

```powershell
.\.venv\Scripts\python.exe -m uvicorn parking_api:app --host 127.0.0.1 --port 8514
```

Ouvrez [la documentation interactive](http://127.0.0.1:8514/docs). Dans **POST /analyser**, choisissez **Try it out**, sélectionnez `exemples/01_plan_test_m.dxf` dans `fichier`, laissez `parametres` à `{}`, puis cliquez sur **Execute**.

| Route | Résultat |
| --- | --- |
| `POST /analyser` | Enregistre automatiquement un calcul valide et renvoie tous les champs V2 ainsi que `analyse_id`, `cree_le` en UTC, `plan_sha256` et `version_dvc`. |
| `GET /analyses?limite=20&decalage=0` | Liste les études récentes avec leur nombre de variantes et leur meilleure capacité. La limite va de 1 à 100. |
| `GET /analyses/{analyse_id}` | Renvoie le résultat d’origine, géométries comprises. Copiez l’identifiant obtenu à l’étape précédente. |

Un identifiant inconnu renvoie HTTP 404. Un plan illisible ou des paramètres invalides renvoient HTTP 422 sans créer d’étude. Une base inaccessible renvoie HTTP 503. Un plan valide sans solution conserve le diagnostic et zéro variante. La démo et les exports seuls ne créent aucune étude.

L’API locale ne demande pas d’authentification. Gardez-la sur `127.0.0.1`. Les résultats contiennent le nom du dessin et des géométries dérivées. Le fichier DXF ou DWG brut reste à part.

## Organisation de SQLite

Le [schéma SQL](parking/schema.sql) est créé automatiquement. Une sauvegarde écrit l’étude et toutes ses variantes dans une seule transaction.

| Table | Contenu |
| --- | --- |
| `plans` | Un enregistrement par empreinte SHA-256 des octets d’origine, avec le premier nom du fichier et la date. |
| `analyses` | Un identifiant par exécution, le plan, la date, les paramètres, le résultat commun et la version DVC associée. |
| `variantes` | Le profil, la position dans le résultat, le total, les places PMR, les indicateurs et la géométrie. |
| `jeux` | Les versions DVC indexées et la date du dernier import de chacune. |
| `jeu_plans` | Le lien entre une version et ses plans, avec le fichier, l’unité source et les dimensions en mètres. |

Pour montrer les résultats dans un lecteur SQLite, ouvrez la base et exécutez cette requête.

```sql
SELECT a.cree_le, a.fichier, v.profil, v.total, v.pmr, a.version_dvc
FROM analyses AS a
LEFT JOIN variantes AS v ON a.analyse_id = v.analyse_id
ORDER BY a.cree_le DESC, v.position;
```

## Reproduire le jeu de test · tâche #2

Le garage synthétique existe en mètres, centimètres et millimètres. Le générateur lit les trois DXF, vérifie une emprise de 34 × 22 m à 1 mm près et écrit les géométries en mètres. Les dessins de l’enseignant sont exclus du jeu. Le DWG déclare des pouces et son échelle reste à confirmer.

### Première installation ou nouveau clone

```powershell
.\.venv\Scripts\python.exe -m ensurepip --upgrade
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe gerer_donnees.py
.\.venv\Scripts\python.exe -m pytest -q
```

Le script régénère `donnees/garage.json` s’il manque, vérifie la taille et l’empreinte MD5 du [pointeur DVC](donnees/garage.json.dvc), compare les sources puis référence la version dans SQLite. Aucune connexion à un stockage distant n’est nécessaire pour cette étape.

Les nouvelles études retrouvent la dernière version indexée contenant l’empreinte du dessin. La valeur reste `null` pour un fichier inconnu ou avant le premier import. Un changement de version laisse les études précédentes intactes.

### Vérifier un transfert DVC entre deux copies

Le dépôt DVC de démonstration est un dossier local distinct du cache. Son chemin reste dans `.dvc/config.local`. Les autres membres peuvent régénérer le jeu sur leur poste avec la section précédente. Pour partager un stockage réseau, l’équipe devra disposer d’un emplacement accessible à tous.

Pour cet essai, ouvrez PowerShell dans **Projet 13 - Application**. Installez DVC dans un environnement séparé avec Python 3.13. Si `.tools\dvc` existe déjà, passez les deux premières commandes.

```powershell
py -3.13 -m venv .tools\dvc
.\.tools\dvc\Scripts\python.exe -m pip install dvc==3.67.1
$dvc = (Resolve-Path .\.tools\dvc\Scripts\dvc.exe).Path
$stockage = Join-Path $PWD '.runtime\dvc-depot'
& $dvc remote add --local -d local $stockage
& $dvc commit donnees/garage.json.dvc
& $dvc push donnees/garage.json.dvc
```

Si la commande `dvc remote list` indique déjà le dépôt `local`, conservez le chemin existant et sautez `remote add`. Dans la même fenêtre, faites une nouvelle copie avec son propre cache.

```powershell
$copie = Join-Path $env:TEMP ("parking-" + [guid]::NewGuid())
git clone --branch backend https://github.com/elkassi/parking-optimization-ai.git $copie
Push-Location (Join-Path $copie 'Projet 13 - Application')
& $dvc remote add --local -d local $stockage
& $dvc pull donnees/garage.json.dvc
Get-FileHash donnees/garage.json -Algorithm SHA256
Pop-Location
Get-FileHash donnees/garage.json -Algorithm SHA256
```

Les deux empreintes doivent être identiques. Pour publier une nouvelle version après une modification volontaire des sources, exécutez successivement `gerer_donnees.py generer` avec le Python de l’application, `dvc add donnees/garage.json`, `gerer_donnees.py indexer` puis `dvc push`. Vérifiez le pointeur avant de l’ajouter au commit. Gardez les données générées, le stockage, le cache et les bases locales hors de Git.
