# Archibald : guide d'utilisation

![Archibald](archi.png)

Archibald est un outil Windows qui produit la documentation des interfaces Salesforce (pages HTML, classeurs Excel) et les rapports de pull requests GitHub. Il s'utilise avec une fenêtre à deux onglets : **Diagrammes** et **Pull requests**.

Ce document existe en deux versions : [Français](#français) et [English](#english).

---

## Français

### 1. Installation

- Python 3 avec Tkinter (fourni par défaut par l'installeur Python de Windows).
- Les dépendances du dossier : `pip install -r requirements.txt` (openpyxl 3.1.5).
- Pour l'onglet **Pull requests** uniquement : la CLI GitHub `gh`, installée depuis https://cli.github.com, puis connectée avec `gh auth login`. L'outil n'utilise pas de jeton : c'est la session `gh` qui sert d'accès.

### 2. Lancement

```
python archi.py
```

La fenêtre s'ouvre sur un premier écran qui demande la langue (Français ou English). Le choix est mémorisé dans `langue.json`.

### 3. Onglet Diagrammes

Cet onglet crée, à partir des métadonnées Salesforce, les briefs, les classeurs de structure, le classeur de la synthèse et les pages HTML.

Champs de l'écran :

| Champ | Rôle |
|---|---|
| Réglages | Fichier JSON qui contient `dd_object_squad` (objet Salesforce → squad). |
| Métadonnées | Dossier `force-app/main/default` de l'org extraite (retrieve). |
| Texte | Dossier des briefs `brief_{squad}.md`. |
| Tableaux | Dossier des classeurs de mapping et de structure `structure_{squad}.xlsx`. |
| Classeur de la synthèse | `Interface_synthese.xlsx`, lu lors de la création de la page. |
| Répertoire de sortie | Dossier où sont écrites les pages HTML. |
| Nom de la page / Nom du diagramme | Noms des fichiers HTML générés. |
| Création de la synthèse d'interface | Génère la page de synthèse. |
| Création du modèle de données | Génère le diagramme des objets. |
| Tous les objets / Fichier des objets | Filtre les objets du diagramme (le fichier est obligatoire si la case « Tous les objets » est cochée). |

Boutons :

- **Créer les briefs et les structures** : pour chaque squad, écrit un brief Markdown et un classeur Excel. Le contenu vient d'un script qui lit les métadonnées ; aucun texte n'est produit par une IA. Les interfaces sont marquées « à confirmer ».
- **Créer le classeur de la synthèse** : écrit `Interface_synthese.xlsx`, pré-rempli à partir des modèles du dossier `modeles_synthese`. Ce classeur se modifie dans Excel ou avec le bouton **Gérer le fichier**. Fermez-le dans Excel avant de le régénérer.
- **Créer** : crée la page de synthèse et le diagramme selon les cases cochées. La page lit le classeur de la synthèse quand son chemin est renseigné.

Ordre habituel de travail :

1. Mettre à jour les métadonnées (nouveau retrieve de l'org).
2. Créer les briefs et les structures.
3. Créer le classeur de la synthèse, puis le compléter dans Excel.
4. Créer les pages.

### 4. Onglet Pull requests

1. Renseigner le **serveur** (par défaut `github.com`) et le **dépôt** (`propriétaire/dépôt`).
2. Choisir l'**état** : Ouvertes, Fermées ou Toutes.
3. Optionnel : des dates « Créées après le » et « et avant le » (formats `AAAA-MM-JJ` ou `JJ/MM/AAAA`, bornes incluses).
4. Coller les adresses des pull requests dans la zone prévue, ou utiliser la lecture du dépôt (**Lire les PR**, limitée au **Maximum**, 30 par défaut).
5. Choisir le répertoire de sortie, puis cliquer sur **Créer les fichiers HTML**. Chaque PR donne un fichier `PR_<numéro>_<titre>.html` avec ses graphiques.

Les réglages sont enregistrés à chaque création dans `configuration_pr.json`.

### 5. Fichiers de configuration

| Fichier | Lu par | Contenu | Quand il est écrit |
|---|---|---|---|
| `langue.json` | Premier écran | `{"langue": "fr"}` ou `"en"`. | Au choix de la langue. |
| `configuration.json` | Onglet Diagrammes | Chemins et options de l'écran : `texte`, `tableaux`, `metadonnees`, `reglages`, `classeur_synthese`, `repertoire_sortie`, `page`, `diagramme`, `synthese`, `modele`, `tous_objets`, `fichier_objets`. | Rechargé à l'ouverture, réécrit à chaque création. |
| `configuration_pr.json` | Onglet Pull requests | `depot`, `etat` (open, closed, all), `maximum`, `apres`, `avant`, `serveur`, `urls`, `sortie`, `ouvrir`. | À chaque création de fichiers HTML. |
| `bdd.json` | Réglages (Diagrammes) | Section `dd_object_squad` : objet → squad. Une valeur `Vision Client \| Parcours de vente` place l'objet dans les deux squads. | Modifié à la main. |
| `modeles_synthese/*.json` | Création du classeur de la synthèse | Modèles qui pré-remplissent documentation, APIHub, tickets, référents, environnements, dossiers et accès. | Modifié à la main. |
| `sources/all/Interface_synthese.xlsx` | Création de la page | Le classeur de la synthèse, avec quatre onglets : **Classeur** (titres, introductions, dossiers, fichiers, guide, accès, points ouverts), **Légendes**, **Graphique** (zones et liens du schéma), **Registre** (une ligne par interface). | Créé par l'outil, complété à la main. |

Remarques :

- `app_settings.json` n'est lu par aucun script de ce dossier. Le fichier `readme.txt` indique qu'il est proposé par défaut pour les réglages, mais le code utilise `bdd.json`. Le code fait foi.
- `app_settings.json` cite `exclusion.json` et `technical_debt.json`, absents du dossier.
- Un fichier `configuration.json` mal formé est ignoré : l'écran démarre avec les valeurs par défaut.

### 6. Dossiers

| Dossier | Contenu |
|---|---|
| `sources/all` | Jeu de données consolidé : briefs, mappings, classeur de la synthèse, pages générées. |
| `sources/<squad>` | Données par squad (anciennes versions). |
| `modeles_synthese` | Modèles de pré-remplissage du classeur. |
| `PR` | Rapports de pull requests (`ferme`, `ouverte`). |
| `_sauvegarde_avant_modif` | Sauvegardes des fichiers avant modification. |
| `_outils_tmp` | Scripts et fichiers temporaires : non utilisés par l'outil. |

### 7. Dépannage

| Message | Cause probable | Action |
|---|---|---|
| « La CLI GitHub (gh) est introuvable » | `gh` n'est pas installé. | Installer `gh`, puis relancer l'outil. |
| « Vous n'êtes pas connecté à GitHub » | Pas de session `gh`. | Cliquer sur **Se connecter** ou lancer `gh auth login`. |
| « Classeur de la synthèse … l'onglet est absent » | Le classeur ne contient pas les quatre onglets. | Restaurer une sauvegarde ou recréer le classeur. |
| « Codes absents du HTML généré » | Une interface du classeur n'apparaît pas dans la page. | Vérifier le registre et les codes dans l'onglet Registre. |
| Le classeur ne se régénère pas | Il est ouvert dans Excel. | Le fermer, puis recommencer. |

---

## English

### 1. Installation

- Python 3 with Tkinter (included in the standard Windows Python installer).
- Dependencies: `pip install -r requirements.txt` (openpyxl 3.1.5).
- For the **Pull requests** tab only: the GitHub CLI `gh`, installed from https://cli.github.com, then signed in with `gh auth login`. The tool stores no token: it relies on the `gh` session.

### 2. Launch

```
python archi.py
```

The window opens on a first screen that asks for the language (Français or English). The choice is saved in `langue.json`.

### 3. Diagrams tab

This tab creates, from Salesforce metadata, the briefs, the structure workbooks, the synthesis workbook and the HTML pages.

Fields:

| Field | Role |
|---|---|
| Settings | JSON file holding `dd_object_squad` (Salesforce object → squad). |
| Metadata | `force-app/main/default` folder of the retrieved org. |
| Text | Folder of the briefs `brief_{squad}.md`. |
| Tables | Folder of the mapping and structure workbooks `structure_{squad}.xlsx`. |
| Synthesis workbook | `Interface_synthese.xlsx`, read when the page is created. |
| Output folder | Folder where the HTML pages are written. |
| Page name / Diagram name | File names of the generated HTML. |
| Create the interface synthesis | Generates the synthesis page. |
| Create the data model | Generates the object diagram. |
| All objects / Objects file | Filters the objects in the diagram (the file is required when "All objects" is checked). |

Buttons:

- **Create the briefs and structures**: for each squad, writes a Markdown brief and an Excel structure workbook. The content comes from a script that reads the metadata; no AI text is produced. Interfaces are marked "to be confirmed".
- **Create the synthesis workbook**: writes `Interface_synthese.xlsx`, pre-filled from the models in `modeles_synthese`. Edit it in Excel or with the **Manage file** button. Close it in Excel before regenerating.
- **Create**: creates the synthesis page and the diagram according to the checked options. The page reads the synthesis workbook when its path is set.

Usual workflow:

1. Refresh the metadata (new retrieve of the org).
2. Create the briefs and structures.
3. Create the synthesis workbook, then complete it in Excel.
4. Create the pages.

### 4. Pull requests tab

1. Enter the **server** (default `github.com`) and the **repository** (`owner/repo`).
2. Choose the **state**: Open, Closed or All.
3. Optional: "Created after" and "and before" dates (`YYYY-MM-DD` or `DD/MM/YYYY`, both bounds included).
4. Paste the pull request URLs into the box, or read the repository (**Read PRs**, limited by **Maximum**, 30 by default).
5. Choose the output folder, then click **Create HTML files**. Each PR gives a `PR_<number>_<title>.html` file with its diagrams.

Settings are saved on every creation to `configuration_pr.json`.

### 5. Configuration files

| File | Read by | Content | When it is written |
|---|---|---|---|
| `langue.json` | First screen | `{"langue": "fr"}` or `"en"`. | When the language is chosen. |
| `configuration.json` | Diagrams tab | Paths and options: `texte`, `tableaux`, `metadonnees`, `reglages`, `classeur_synthese`, `repertoire_sortie`, `page`, `diagramme`, `synthese`, `modele`, `tous_objets`, `fichier_objets`. | Loaded at startup, rewritten on each creation. |
| `configuration_pr.json` | Pull requests tab | `depot`, `etat` (open, closed, all), `maximum`, `apres`, `avant`, `serveur`, `urls`, `sortie`, `ouvrir`. | On each HTML creation. |
| `bdd.json` | Settings (Diagrams) | `dd_object_squad` section: object → squad. A value `Vision Client \| Parcours de vente` places the object in both squads. | Edited by hand. |
| `modeles_synthese/*.json` | Synthesis workbook creation | Models that pre-fill documentation, APIHub, tickets, owners, environments, folders and access. | Edited by hand. |
| `sources/all/Interface_synthese.xlsx` | Page creation | The synthesis workbook, with four sheets: **Classeur** (titles, introductions, folders, files, guide, access, open points), **Légendes** (legends), **Graphique** (diagram zones and links), **Registre** (one row per interface). | Created by the tool, completed by hand. |

Notes:

- `app_settings.json` is not read by any script in this folder. `readme.txt` says it is the default for settings, but the code uses `bdd.json`. The code is authoritative.
- `app_settings.json` refers to `exclusion.json` and `technical_debt.json`, which are not in the folder.
- A malformed `configuration.json` is ignored: the screen starts with the default values.

### 6. Folders

| Folder | Content |
|---|---|
| `sources/all` | Consolidated dataset: briefs, mappings, synthesis workbook, generated pages. |
| `sources/<squad>` | Per-squad data (older versions). |
| `modeles_synthese` | Workbook pre-fill models. |
| `PR` | Pull request reports (`ferme`, `ouverte`). |
| `_sauvegarde_avant_modif` | Backups made before changes. |
| `_outils_tmp` | Scripts and temporary files: not used by the tool. |

### 7. Troubleshooting

| Message | Likely cause | Action |
|---|---|---|
| "The GitHub CLI (gh) was not found" | `gh` is not installed. | Install `gh`, then restart the tool. |
| "You are not signed in to GitHub" | No `gh` session. | Click **Sign in** or run `gh auth login`. |
| "Synthesis workbook … the sheet is missing" | The workbook does not contain the four sheets. | Restore a backup or recreate the workbook. |
| "Codes missing from the generated HTML" | An interface in the workbook does not appear in the page. | Check the registry and codes in the Registry sheet. |
| The workbook does not regenerate | It is open in Excel. | Close it, then retry. |
