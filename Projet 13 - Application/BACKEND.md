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
| MLflow | Suivi des paramètres et des mesures d’expériences prévu dans la tâche #6. |

Le stockage HTTP `equipe` est public et en lecture seule. Pour ce petit exemple de 51 456 octets, [une copie du fichier de démonstration](../dvc-public/README.md) est conservée dans Git et servie par GitHub à partir d’un commit précis. Le fichier de travail, le cache DVC et les bases SQLite restent locaux. Les téléchargements se font par [`dvc pull`](https://doc.dvc.org/command-reference/pull). L’envoi direct par `dvc push` vers cette adresse HTTP est indisponible.

### Vérification manuelle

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
