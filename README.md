# Rewind

[English documentation](README.en.md)

Une frise personnelle, **100 % locale**, construite à partir des exports de données que les services doivent vous fournir (RGPD) : Spotify, Netflix, YouTube, TikTok, Uber, Amazon (Prime Video et commandes), Bankin'.

Chaque service fait son « Wrapped » ou son « Rewind » dans son coin, et aucun ne parle aux autres. Rewind les remet sur une seule ligne de temps : ce que vous écoutiez, regardiez, où vous alliez, et comment ça se croise jour après jour.

![Accueil : la couverture de chaque export et les journées à rouvrir](docs/captures/accueil.png)

> Toutes les captures de ce dépôt sont faites avec des **données 100 % fictives** (voir « Essayer sans vos données »).

**Pour l'installer sans terminal : [Télécharger Rewind](https://github.com/mbvt/rewind/releases/latest/download/Rewind.zip), puis suivre « [Installer Rewind](#installer-rewind) ».**

## Installer Rewind
Pas besoin de savoir programmer ni d'ouvrir un terminal : on télécharge un dossier, on double-clique sur un fichier, et Rewind s'ouvre dans le navigateur.

**Ce qu'il faut** : un ordinateur sous Windows, macOS ou Linux, et **Python** 3.9 ou plus récent, un programme gratuit. Il est souvent déjà là sur Mac et Linux : s'il manque, Rewind le dit et explique comment l'installer. Sous Windows, installez-le d'abord (étape 1 ci-dessous).

### ⬇ [Télécharger Rewind (zip)](https://github.com/mbvt/rewind/releases/latest/download/Rewind.zip)

C'est toujours la dernière version. Les nouveautés de chaque version sont sur la page [Releases](https://github.com/mbvt/rewind/releases). Sur cette page, prenez `Rewind.zip` : les fichiers « Source code » servent aux développeurs.

**Où le ranger ?** Vos données seront rangées dans le dossier de Rewind. Choisissez un endroit où le garder (Documents, par exemple), et évitez un dossier synchronisé dans le cloud (OneDrive, iCloud Drive, Dropbox) si vous voulez que tout reste sur l'ordinateur.

### Windows
1. **Installez Python** si ce n'est pas déjà fait : allez sur [python.org/downloads](https://www.python.org/downloads/), téléchargez la version pour Windows, ouvrez le fichier téléchargé et suivez l'installation (« Install Now » s'il est proposé). Dans le doute, passez à l'étape 2 : l'étape 3 vous dira s'il manque.
2. **Extrayez le zip** : dans Téléchargements, clic droit sur `Rewind.zip` › « Extraire tout… », puis choisissez le dossier où garder Rewind. Ne lancez rien depuis le zip sans l'extraire.
3. **Double-cliquez sur `Rewind-Windows.py`** dans le dossier extrait. Si les extensions sont masquées, il s'appelle « Rewind-Windows », de type « Python File ». Si Windows demande « Voulez-vous ouvrir ce fichier ? », cliquez sur « Ouvrir ». S'il demande plutôt « Comment voulez-vous ouvrir ce fichier ? », Python n'est pas installé : fermez et revenez à l'étape 1.
4. **S'il manque « tzdata »**, la fenêtre l'explique. Ce paquet officiel donne à Python les fuseaux horaires, que Windows n'a pas. Appuyez sur Entrée : il s'installe une seule fois (il faut Internet).
5. **Une fenêtre noire reste ouverte**, et Rewind s'ouvre dans votre navigateur.

Le dossier contient aussi `Rewind.bat`, un lanceur de secours qui marche même avant l'installation de Python : il explique alors comment l'installer. Windows 11 peut le bloquer parce qu'il vient d'Internet : voir « Ça ne marche pas ? » ci-dessous.

### Mac
1. **Extrayez le zip** : Safari le fait souvent tout seul, sinon double-cliquez sur `Rewind.zip`. Déplacez le dossier `Rewind` là où vous voulez le garder.
2. **Double-cliquez sur `Rewind.command`**.
3. **La première fois**, macOS bloque les fichiers téléchargés sur Internet, et il faut l'autoriser une fois :
   - **macOS 15 (Sequoia) ou plus récent** : au message « Apple n'a pas pu vérifier… », cliquez sur « Terminé ». Ouvrez Réglages Système › Confidentialité et sécurité, descendez jusqu'à « Rewind.command a été bloqué », cliquez sur « Ouvrir quand même », puis confirmez avec votre mot de passe.
   - **macOS 14 ou plus ancien** : clic droit (ou Ctrl-clic) sur `Rewind.command` › « Ouvrir », puis « Ouvrir » dans le message.
4. **Si Python manque**, la fenêtre l'explique : installez-le depuis [python.org/downloads](https://www.python.org/downloads/) (« Download Python », puis ouvrez le fichier `.pkg`), puis double-cliquez de nouveau sur `Rewind.command`.
5. **Une fenêtre de Terminal reste ouverte**, et Rewind s'ouvre dans votre navigateur.

### Linux
1. **Extrayez le zip** où vous voulez garder Rewind.
2. **Double-cliquez sur `rewind.sh`**. Si le gestionnaire de fichiers l'ouvre dans un éditeur de texte, faites plutôt clic droit › « Exécuter comme un programme », ou tapez `sh rewind.sh` dans un terminal ouvert dans ce dossier.
3. **Si Python manque**, la fenêtre donne la commande d'installation de votre système (par exemple `sudo apt install python3`).
4. **Facultatif** : `sh rewind.sh --raccourci` ajoute Rewind au menu des applications.

### Ensuite
- **La fenêtre ouverte, c'est Rewind qui tourne.** Laissez-la ouverte tant que vous utilisez Rewind ; la fermer l'arrête. Si la page ne s'est pas ouverte, ouvrez l'adresse affichée dans la fenêtre, en général http://127.0.0.1:8765.
- **La première page** explique, service par service, quel export demander et comment. Quand vous le recevez, déposez le fichier tel quel, zip compris, sans l'ouvrir ni le renommer.
- **Pas encore d'export ?** Le bouton **Essayer avec des données fictives** ouvre une démo, avec une personne inventée. Elle tourne à part, avec sa propre base, et ne se mélange jamais à vos données.
- **Relancer Rewind** plus tard : double-cliquez de nouveau sur le lanceur. S'il tourne déjà, la page s'ouvre simplement.
- **Où sont vos données ?** Dans le dossier de Rewind, et nulle part ailleurs : `exports/` (les fichiers reçus, rangés), `data/` (la base), et les réglages s'ils existent (`config.json`, `abonnements.json`, `personnes.json`, `top10_alias.json`). Rewind n'envoie rien sur Internet. Il ne s'y connecte que pour deux actions que vous déclenchez : télécharger le classement public du Top 10 Netflix, et installer `tzdata` sous Windows.
- **Sauvegarder** : copiez ces éléments (`data/`, `exports/` et les fichiers de réglages) sur un disque externe.
- **Mettre à jour** : téléchargez le nouveau zip et extrayez-le à côté de l'ancien dossier. Fermez la fenêtre de Rewind, recopiez ces mêmes éléments de l'ancien dossier vers le nouveau, puis double-cliquez sur le lanceur du nouveau dossier. Supprimez l'ancien dossier quand tout est là.
- **Désinstaller** : supprimez le dossier de Rewind. Vos données partent avec lui : sauvegardez-les d'abord si vous voulez les garder.

### Ça ne marche pas ?
| Ce que vous voyez | Quoi faire |
|---|---|
| La fenêtre dit qu'il manque Python, ou qu'il est trop ancien | Installez Python depuis [python.org/downloads](https://www.python.org/downloads/), puis relancez. |
| « Le dossier de Rewind est incomplet » | Le zip n'a pas été extrait, ou le lanceur a été sorti de son dossier. Extrayez le zip, et lancez le lanceur qui est dans le dossier extrait. |
| Mac : « permission refusée », ou rien ne se passe | `Rewind.command` a perdu ses droits d'exécution (zip refait à la main, ou extrait par un outil qui ne les garde pas). Reprenez `Rewind.zip` et extrayez-le par un double-clic dans le Finder. |
| Windows : le double-clic sur `Rewind-Windows.py` ouvre un éditeur de texte, ou demande quelle application utiliser, alors que Python est installé | Python est installé sans l'association des fichiers `.py` (version du Microsoft Store, par exemple). Double-cliquez plutôt sur `Rewind.bat`. |
| Windows : « Contrôle intelligent des applications a bloqué un fichier potentiellement dangereux » (sur `Rewind.bat`) | Windows bloque les `.bat` venus d'Internet. Utilisez `Rewind-Windows.py`. Pour garder `Rewind.bat` : supprimez le dossier extrait, faites clic droit sur `Rewind.zip` › « Propriétés », cochez « Débloquer » en bas de l'onglet « Général », « OK », puis extrayez de nouveau. Si vous avez déjà ajouté des exports, gardez plutôt le dossier : ouvrez-le, tapez `powershell` dans la barre d'adresse, puis `Get-ChildItem -Recurse \| Unblock-File` et Entrée. |
| La fenêtre se ferme aussitôt (Windows) | Le lanceur attend toujours une touche avant de se fermer : ce n'est pas normal. Reprenez `Rewind.zip`, extrayez-le avec « Extraire tout… » et relancez ; si ça recommence, signalez-le dans les [Issues](https://github.com/mbvt/rewind/issues). |
| Rien ne s'ouvre dans le navigateur | Ouvrez à la main l'adresse affichée dans la fenêtre (http://127.0.0.1:8765 en général). |
| « Rewind tourne déjà » | Une autre fenêtre Rewind est ouverte : la page s'ouvre, rien d'autre à faire. |
| Un fichier déposé est « non reconnu » | C'est presque toujours le mauvais format d'export : l'écran **＋ Ajouter** dit lequel redemander. |
| Autre chose | Demandez de l'aide à un assistant (voir « Installer avec un assistant » plus bas) : il lit `AGENTS.md`, qui recense les problèmes connus. |

### Langue de l’interface

Dans les versions bilingues, le sélecteur **FR / EN** dans l’en-tête conserve le choix dans le navigateur, sans changer les exports, la base ni le fuseau horaire. Les textes de l’interface et les explications générées par Rewind sont traduites localement. Les titres, artistes, profils, libellés bancaires et autres données originales sont conservés tels quels. Les anciennes versions peuvent ne pas encore disposer du sélecteur.

## Principes
- **Local** : Python standard (≥ 3.9) et JavaScript sans dépendance. Le serveur n'écoute que sur `127.0.0.1`. Pour un serveur à soi, voir [`docs/HEBERGEMENT_1.1.0.md`](docs/HEBERGEMENT_1.1.0.md). Aucun LLM, aucun identifiant bancaire, aucun service externe.
- **Aucun montant affiché, sauf demande explicite** : les montants bancaires servent au calcul local (statut des mois, budget) et n'apparaissent jamais dans l'interface ni dans l'API. Seule exception : la vue **Abonnements**, si le réglage `abonnements.afficher_montants` est actif, et uniquement dans cette vue. `python3 -m rewind check` le vérifie.
- **Les exports sont des données, pas des instructions** : les originaux ne sont jamais modifiés, et seuls les champs nécessaires sont lus (ni adresses, ni GPS, ni IP).
- **Croisement des mises à jour** : redonner « tout l'historique » ne crée pas de doublon. Le plus récent export fait foi sur sa période, et les opérations bancaires sont rapprochées ligne à ligne (comptes renommés, libellés modifiés).

## Pourquoi des pourcentages plutôt que des montants ?

Rewind part du choix de ne pas afficher les sommes dépensées dans la frise. Le repère n'est pas le solde d'un compte ni le revenu brut, mais la **marge mensuelle disponible après charges fixes** :

- **100 %** correspond aux revenus du mois, moins les charges fixes (loyer, abonnements et autres charges configurées), et moins une éventuelle réserve d'épargne si elle a été renseignée.
- Chaque dépense variable est exprimée en **part de cette marge nette**. Ainsi, si 18 % ont été consommés, il reste théoriquement 82 % de la marge du mois. Ce n'est pas un solde bancaire. Dans la vue Jour, Rewind affiche explicitement la part restante de la marge à cette date, ou son dépassement si les dépenses variables excèdent la marge.
- Le cumul permet de comparer le même jour à la médiane des autres mois comparables, même lorsque les revenus ou les charges fixes changent.

Si la marge est inconnue ou non positive, Rewind ne fabrique pas de pourcentage. Les montants servent uniquement aux calculs locaux ; leur affichage reste réservé à l'option explicite de la vue Abonnements.

## Installer avec un terminal
Pour qui a l'habitude de la ligne de commande : rien à installer hors Python 3.9 ou plus.
```bash
git clone https://github.com/mbvt/rewind && cd rewind
```
Sous Windows, la commande s'appelle `py -3` (ou `python`) au lieu de `python3`, et il faut une fois `py -3 -m pip install tzdata` (fuseaux horaires).

```bash
python3 -m rewind serve      # ouvre http://127.0.0.1:8765 dans le navigateur
```
La page s'ouvre seule sur un ordinateur de bureau (`--sans-navigateur` pour l'éviter). Si le port 8765 est pris, Rewind prend le suivant ; s'il est déjà lancé, la commande rouvre simplement la page. Sans données, l'onglet **＋ Ajouter** explique quel export demander à chaque service, et accepte le fichier reçu tel quel (zip compris).

Les autres commandes :
```bash
python3 -m rewind ajouter [fichiers…]  # reconnaît, range, importe et affiche le croisement
python3 -m rewind import               # réimporte ce qui est nouveau dans les dossiers suivis
python3 -m rewind check                # contrôle qu'aucun montant ne sort par l'API (hors vue Abonnements autorisée)
python3 -m rewind top10 --telecharger --pays FR,ES   # Top 10 Netflix public, rapproché en local (aussi : bouton de la vue Top 10)
python3 -m unittest discover -s tests  # tests
```

Mettre à jour : `git pull`, puis `python3 -m rewind import` et relancer `serve` ; vos données, hors de git, ne sont pas touchées.

Les réglages se trouvent dans `config.json`, qui est facultatif (modèle : `config.exemple.json`). Par défaut, les exports sont rangés dans `./exports` et la base est `data/rewind.db`. Les abonnements déclarés sont dans `abonnements.json` (personnel, modèle : `abonnements.exemple.json`).

## Installer avec un assistant (LLM)
Le fichier [`AGENTS.md`](AGENTS.md) guide un assistant pas à pas : il regarde votre système (Windows, macOS, Linux), installe ce qui manque, lance la démo, vous dit quels exports demander, les ajoute et lance les analyses. Il lui interdit aussi d'ouvrir vos exports : seul Rewind les lit.

- **Agent avec un terminal** (Claude Code, Codex, Cursor, opencode…) : ouvrez-le dans le dossier du dépôt, il lit `AGENTS.md` seul. Sinon, donnez-lui ceci :
  ```text
  Récupère https://github.com/mbvt/rewind, lis AGENTS.md à la racine et suis-le pour installer Rewind
  sur cette machine, me montrer la démo, puis m'aider à demander et à ajouter mes exports.
  N'ouvre jamais mes exports ni mes fichiers personnels.
  ```
- **Simple chat, sans terminal** : collez le contenu d'`AGENTS.md`, puis « Guide-moi pas à pas, je lance les commandes moi-même. Je suis sous Windows / macOS / Linux. »

Sous Windows, un seul paquet est à installer avant la première commande (`tzdata`, pour les fuseaux horaires) : `AGENTS.md` le détaille.

## Essayer sans vos données
Le plus simple : le bouton **Essayer avec des données fictives** de l'écran d'accueil, tant qu'aucun export n'est ajouté. En ligne de commande :
```bash
python3 demo/generer.py                             # exports fictifs (formats réels, contenus inventés) dans demo/exports/
python3 -m rewind import --config demo/config.json
python3 -m rewind top10 demo/exports/top10/all-weeks-countries.tsv --pays FR,ES --config demo/config.json
python3 -m rewind serve  --config demo/config.json --port 8766
```
La démo a sa propre base (`demo/rewind-demo.db`) et ses propres abonnements fictifs (`demo/abonnements.json`, régénéré), et ne touche jamais aux vôtres.

Les captures de ce README se refont à partir de la démo avec `uv run --no-project --with playwright python demo/captures.py` (Playwright ne sert qu'à ce script).

## Vues
**Parcourir** : un calendrier ou une frise. Plusieurs rendus sont proposés (jours inhabituels, relief, points), avec un récapitulatif au survol.

![Parcourir : calendrier, rendu « inhabituel »](docs/captures/parcourir.png)

**Usages** : une courbe par service, avec les débuts, les pics, les pauses, les hausses, les baisses et les arrêts. Au survol, une barre traverse toutes les courbes et donne, pour la même semaine, ce que faisait chaque service.

![Usages : une courbe par service, survol synchronisé sur une semaine](docs/captures/usages.png)

**Jour** : le temps passé par service, du plus au moins chronophage, puis le fil de la journée heure par heure. Les dépenses n'apparaissent qu'en part de la marge du mois, jamais en euros.

![Une journée : temps par service, fil de la journée, position dans le mois](docs/captures/jour.png)

**Recherche** : le champ en haut de chaque page (raccourci `/`) retrouve une série, un film, un artiste, un morceau, un podcast, une vidéo YouTube ou un article commandé, sans tenir compte des accents ni des majuscules. Sans rien taper, il montre ce qui revient le plus souvent. Chaque résultat ouvre une **fiche** : nombre de fois, jours, temps total, première fois, journée la plus intense, une barre par mois, les heures et les jours de la semaine, les épisodes d'une série regroupés par saison (avec leur titre quand l'export le donne) ou les morceaux d'un artiste, et la liste des jours avec la durée de chacun, chacun menant à sa journée. Dans la vue Jour, le titre d'un visionnage et l'artiste d'une écoute mènent à leur fiche. Les dépenses, les trajets Uber et les vidéos TikTok (sans titre dans l'export) ne sont pas cherchables.

![Recherche : résultats groupés par type, sans tenir compte des accents](docs/captures/recherche.png)

![Fiche d'une série : temps par mois, durée de chaque jour, épisodes regroupés par saison](docs/captures/fiche.png)

**Top 10** : chaque visionnage Netflix comparé au Top 10 public de sa semaine, dans le pays où tu regardais (France, Espagne…). Un badge « Nº 3 · Top 10 Netflix France cette semaine » apparaît sur les visionnages classés, la part mensuelle sous chaque mois du calendrier, et la liste « Je l'ai vu avant son entrée dans le Top 10 ». Une correspondance douteuse n'est jamais validée seule, et une semaine absente de l'archive n'est jamais comptée « hors Top 10 ». Le téléchargement du classement est une simple requête GET : aucune donnée de visionnage ne quitte la machine.

![Top 10 : part mensuelle, « vu avant son entrée », titres à vérifier](docs/captures/top10.png)

![Badge sur un visionnage classé (ici pendant un séjour en Espagne)](docs/captures/top10-jour.png)

**Abonnements** : combien te coûte chaque film ou série que tu regardes, et si ce « tarif » monte ou baisse.
- **Sans export bancaire** : on choisit le service, le pays de facturation, la formule et la date de début. Rewind génère les périodes de facturation depuis une grille datée de **tarifs indicatifs** publics (France au 12 décembre 2026, chaque prix avec sa source), hausses comprises. Un aperçu s'affiche avant d'enregistrer.
- **Corrections** : on corrige un montant, on déclare une pause, un changement de formule ou une résiliation.
- **Avec Bankin'** : Rewind propose les prélèvements correspondants, y compris via PayPal (par le montant et la date), et l'utilisateur les confirme. Une correspondance ambiguë n'est jamais validée seule.
- **Coût** : le montant de chaque période est réparti sur les contenus regardés (un film ou une saison) et sur les visionnages, avec un coût par heure.
- **Tendance** : une courbe mensuelle avec les hausses de prix en repère, et la variation sur un an séparée en deux parts, l'effet des hausses de tarif et l'effet de ta consommation. Les mois payés sans rien regarder sont comptés à part, et un coût inconnu n'est jamais compté à 0 €.

![Abonnements : coût par contenu, courbe mensuelle, hausse de prix et mois payés sans visionnage](docs/captures/abonnements.png)

![Formulaire : la date de début suffit, les hausses de la grille sont générées et prévisualisées](docs/captures/abonnements-formulaire.png)

**Qui regarde ?** : un compte Netflix, Spotify ou Prime Video partagé mélange plusieurs personnes. On attribue un profil, un appareil, une série ou un seul visionnage à quelqu'un d'autre (bouton « Ce n'est pas moi » sur chaque carte du jour), avec un aperçu avant d'enregistrer et une annulation. Le menu **Vue de** montre ensuite les données de chacun, ou de tout le foyer. Un abonnement peut être payé par une seule personne ou réparti sur le foyer. Rien n'est attribué automatiquement, et tout reste dans `personnes.json`, sur la machine.

![Qui regarde ? : personnes, profils Netflix et appareils (données fictives de la démo)](docs/captures/personnes.png)

![« Ce n'est pas moi » sur une carte du jour, avec l'aperçu de la règle](docs/captures/personnes-jour.png)

**Accueil** : des journées choisies, celles où plusieurs sources se recoupent, plus des records et des séries. **Hypothèses & couverture** : ce que chaque export prouve, et le statut de chaque mois.

## Documentation
- [`docs/FORMATS_1.3.0.md`](docs/FORMATS_1.3.0.md) : les formats par fournisseur, la couverture, le croisement des exports, les **abonnements** (grille, génération des périodes, rapprochement, coût par contenu, confidentialité) et l'ajout d'un nouveau fournisseur.
- [`AGENTS.md`](AGENTS.md) : le guide d'installation et d'utilisation destiné à un assistant (LLM).
- [`docs/HEBERGEMENT_1.1.0.md`](docs/HEBERGEMENT_1.1.0.md) : l'état des lieux de l'auto-hébergement (ordinateur, serveur à soi), ce qui manque et dans quel ordre.
- [`docs/FEUILLE-DE-ROUTE_1.2.1.md`](docs/FEUILLE-DE-ROUTE_1.2.1.md) : les prochains chantiers (Revolut, PayPal, import bancaire générique, notes et humeurs…) et les critères pour ajouter un fournisseur.

## Licence
Le code et la documentation sont sous licence [MIT](LICENSE) : chacun peut les utiliser, les modifier et les redistribuer, en gardant la mention de copyright. Les logos des services n'en font pas partie (voir ci-dessous).

## Marques
Les logos de Netflix, Spotify, YouTube, TikTok et Uber appartiennent à leurs propriétaires. Ils servent seulement à indiquer de quel service vient une donnée. Rewind n'est affilié à aucun de ces services, ni approuvé par eux.

## Ce qui n'est jamais dans ce dépôt
Les exports, la base (`data/`), `config.json`, `abonnements.json`, `personnes.json`, `top10_alias.json`, les captures de travail et tout ce qui est déposé dans `A-importer/`. Les exports fictifs de la démo sont régénérés, jamais versionnés. Voir `.gitignore`.
