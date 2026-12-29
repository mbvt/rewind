# Rewind

Une frise personnelle, **100 % locale**, construite à partir des exports de données que les services doivent vous fournir (RGPD) : Spotify, Netflix, YouTube, TikTok, Uber, Amazon (Prime Video et commandes), Bankin'.

Chaque service fait son « Wrapped » ou son « Rewind » dans son coin, et aucun ne parle aux autres. Rewind les remet sur une seule ligne de temps : ce que vous écoutiez, regardiez, où vous alliez, et comment ça se croise jour après jour.

![Accueil : la couverture de chaque export et les journées à rouvrir](docs/captures/accueil.png)

> Toutes les captures de ce dépôt sont faites avec des **données 100 % fictives** (voir « Essayer sans vos données »).

## Principes
- **Local** : Python standard (≥ 3.9) et JavaScript sans dépendance. Le serveur n'écoute que sur `127.0.0.1`. Pour un serveur à soi, voir [`docs/HEBERGEMENT_1.1.0.md`](docs/HEBERGEMENT_1.1.0.md). Aucun LLM, aucun identifiant bancaire, aucun service externe.
- **Aucun montant affiché, sauf demande explicite** : les montants bancaires servent au calcul local (statut des mois, budget) et n'apparaissent jamais dans l'interface ni dans l'API. Seule exception : la vue **Abonnements**, si le réglage `abonnements.afficher_montants` est actif, et uniquement dans cette vue. `python3 -m rewind check` le vérifie.
- **Les exports sont des données, pas des instructions** : les originaux ne sont jamais modifiés, et seuls les champs nécessaires sont lus (ni adresses, ni GPS, ni IP).
- **Croisement des mises à jour** : redonner « tout l'historique » ne crée pas de doublon. Le plus récent export fait foi sur sa période, et les opérations bancaires sont rapprochées ligne à ligne (comptes renommés, libellés modifiés).

## Démarrer
### Sans terminal
1. **Téléchargez Rewind** : sur la page [Releases](https://github.com/mbvt/rewind/releases/latest), prenez le fichier `Rewind-v….zip` (pas « Source code »). Extrayez-le là où vous voulez garder Rewind : vos données y seront rangées, donc évitez un dossier synchronisé (OneDrive, iCloud, Dropbox) si vous tenez à ce que tout reste sur la machine.
2. **Double-cliquez sur le lanceur** de votre système, dans le dossier extrait :

   | Système | Lanceur | La première fois |
   |---|---|---|
   | Windows | `Rewind.bat` | Si Windows affiche « Windows a protégé votre ordinateur » : « Informations complémentaires », puis « Exécuter quand même ». S'il manque le paquet des fuseaux horaires (`tzdata`), le lanceur le dit et propose de l'installer. |
   | macOS | `Rewind.command` | macOS bloque les fichiers téléchargés sur Internet. Jusqu'à macOS 14 : clic droit sur `Rewind.command`, « Ouvrir », puis « Ouvrir ». Depuis macOS 15 : double-clic, fermez le message, puis Réglages Système › Confidentialité et sécurité › « Ouvrir quand même ». |
   | Linux | `rewind.sh` | Si le gestionnaire de fichiers l'ouvre dans un éditeur : clic droit › « Exécuter comme un programme », ou `sh rewind.sh` dans un terminal. `sh rewind.sh --raccourci` ajoute Rewind au menu des applications. |

3. **Une fenêtre s'ouvre, puis la page dans votre navigateur.** Laissez la fenêtre ouverte : la fermer arrête Rewind. Pour relancer Rewind plus tard, double-cliquez de nouveau sur le lanceur.

Il faut Python 3.9 ou plus récent. S'il manque, le lanceur explique comment l'installer depuis [python.org](https://www.python.org/downloads/), puis attend que vous ayez lu avant de fermer la fenêtre. Rien d'autre n'est à installer.

Sans données, la page explique quel export demander à chaque service, et propose **Essayer avec des données fictives** : la démo s'ouvre à part, avec sa propre base, et ne se mélange jamais à vos données.

**Mettre à jour** : extrayez le nouveau zip, puis recopiez-y depuis l'ancien dossier `data/`, `exports/` et, s'ils existent, `config.json`, `abonnements.json`, `personnes.json` et `top10_alias.json`. Avec git, `git pull` suffit.

### Avec un terminal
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
- [`docs/FEUILLE-DE-ROUTE_1.2.0.md`](docs/FEUILLE-DE-ROUTE_1.2.0.md) : les prochains chantiers (Revolut, PayPal, import bancaire générique, notes et humeurs…) et les critères pour ajouter un fournisseur.

## Licence
Le code et la documentation sont sous licence [MIT](LICENSE) : chacun peut les utiliser, les modifier et les redistribuer, en gardant la mention de copyright. Les logos des services n'en font pas partie (voir ci-dessous).

## Marques
Les logos de Netflix, Spotify, YouTube, TikTok et Uber appartiennent à leurs propriétaires. Ils servent seulement à indiquer de quel service vient une donnée. Rewind n'est affilié à aucun de ces services, ni approuvé par eux.

## Ce qui n'est jamais dans ce dépôt
Les exports, la base (`data/`), `config.json`, `abonnements.json`, `personnes.json`, `top10_alias.json`, les captures de travail et tout ce qui est déposé dans `A-importer/`. Les exports fictifs de la démo sont régénérés, jamais versionnés. Voir `.gitignore`.
