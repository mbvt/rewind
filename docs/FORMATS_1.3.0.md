# Rewind — formats d'export par fournisseur, mises à jour et abonnements (1.3.0)

Ce document décrit, pour chaque fournisseur, ce qu'on reçoit, ce que Rewind en lit, comment il décide de la couverture et comment il croise un nouvel export avec les anciens. Aucun montant personnel ni aucune donnée personnelle n'y figure (version publiable). Les seuls prix cités sont des tarifs publics. La section 4 décrit la couche « Abonnements ».

---

## 1. Ajouter un export (procédure courte)

1. Demander l'export au fournisseur (liens au § 3) et télécharger le fichier, zip compris.
2. Le déposer **tel quel** dans `Rewind/A-importer/`, ou à la racine du dossier des exports (`data_root` dans `config.json`).
3. Lancer, depuis `Rewind/` : `python3 -m rewind ajouter`

La commande fait trois choses :
- **Ranger** : elle reconnaît le fournisseur d'après le contenu (et non le nom du fichier), puis range l'export dans le bon dossier avec un nom daté. Un zip est extrait en conservant les dates de ses fichiers, et le zip d'origine part dans `99_A-supprimer-doublons/`. Rien n'est supprimé, et chaque déplacement est noté dans `_journal/ajouts.tsv`.
- **Importer** : elle importe tout ce qui est nouveau. Un fichier déjà importé (même empreinte SHA-256) est ignoré.
- **Rapporter** : elle affiche le croisement avec les exports existants (voir § 2).

Un fichier non reconnu reste à sa place, avec un message. Le serveur (`python3 -m rewind serve`) recharge les données tout seul après un import.

**Redonner « tout l'historique »** ne pose aucun problème : c'est même le cas le plus favorable (voir § 2).

---

## 2. Croiser l'ancien et la mise à jour

### Principe commun
- **Le plus récent fait foi sur sa période.** Pour chaque jour, Rewind utilise l'export le plus récent qui couvre ce jour. Les exports plus anciens ne servent que pour les jours que le plus récent ne couvre pas.
- **Rien n'est écrasé.** La base garde toutes les lignes de tous les exports. Le choix est refait à chaque chargement : retirer un export (ou en ajouter un) remet tout d'aplomb.
- **Date d'un export.** C'est la date `AAAA-MM-JJ` en tête du nom du fichier ou de son dossier (convention de rangement), sinon la date du fichier. Elle n'est jamais antérieure à la dernière donnée contenue : certains zips (TikTok) ont des dates de 1979.
- **Lot d'export.** Les fichiers d'un même export (Spotify livre plusieurs JSON) forment un seul lot : ils se complètent au lieu de se remplacer. Un lot = même fournisseur, même dossier (ou même zip) et même date d'export.

### Bankin' : rapprochement ligne à ligne
Les comptes peuvent être renommés et les libellés retouchés d'un export à l'autre. La clé exacte ne suffit donc pas : un compte renommé ferait compter deux fois toutes ses opérations communes. Chaque opération d'un export ancien est rapprochée de la mise à jour, du plus strict au plus souple :

| Niveau | Critère | Résultat |
|---|---|---|
| 1 | même date, libellé, compte, montant | identique |
| 2 | même date, libellé, montant ; autre compte | compte renommé |
| 3 | même date, compte, montant ; autre libellé | libellé modifié |
| 4 | même date et montant, une seule candidate | rapprochement probable |
| — | aucune correspondance | **écartée** (la mise à jour fait foi) ; **conservée** si son compte n'existe plus du tout dans la mise à jour (compte déconnecté de Bankin') |

Deux achats identiques le même jour restent deux achats : les occurrences sont comptées, pas fusionnées. Le résultat s'affiche après chaque import, et dans « Hypothèses & couverture ».

### Autres sources : par identifiant stable, puis par lot
- Chaque événement reçoit un identifiant stable : fournisseur, type, horodatage d'origine, titre. Un historique redonné à l'identique ne crée donc aucun doublon.
- Si le fournisseur change de format entre deux exports, l'identifiant change aussi. Sur la période du nouvel export, seuls ses événements sont gardés ; l'ancien export reste utilisé avant et après.
- Netflix fait exception : « Netflix complet » et « Netflix simple » sont deux familles différentes (voir § 3).

### Couverture : ce qu'un export prouve
- Un jour couvert sans activité s'affiche « pas d'activité ». Un jour hors couverture s'affiche « non couvert ».
- **Bankin'** : les bornes viennent du nom du fichier, ramenées aux opérations réelles. La fin est la dernière opération + 7 jours ; le début est la première opération si elle arrive plus de 7 jours après la date annoncée.
- **Autres sources** : de la première à la dernière donnée de l'export (Uber : jusqu'à la date de l'export).

---

## 3. Fournisseur par fournisseur

### Bankin' (banque, seule source des dépenses)
- **Obtenir** : application Bankin' › Profil › Exporter mes données. On choisit une période, puis on reçoit un zip par e-mail.
- **Contenu** : `export_banks_DEBUT_FIN/` avec un `.csv` et un `.xls` identiques. Rewind lit le CSV et ignore le XLS.
- **Format CSV** : séparateur `;`, en-tête `Date;Description;Compte;Montant;Catégorie;Sous-Catégorie;Note;Pointée` (sans guillemets), valeurs entre guillemets, date `JJ/MM/AAAA`, montant avec un point décimal (négatif = sortie), UTF-8 avec BOM.
- **Champs lus** : date, libellé, compte, montant, catégorie, sous-catégorie. Note et Pointée sont ignorés.
- **Rangement** : `05_Banque/<date d'export>_export_<début>_a_<fin>/`
- **À savoir** :
  - Les montants des opérations ne servent qu'au calcul local et n'apparaissent jamais dans l'interface, sauf ceux des opérations proposées comme prélèvement d'abonnement, dans la vue Abonnements et seulement si `abonnements.afficher_montants` est actif (§ 4). Un montant présent dans un libellé ou un titre est masqué (`··€`).
  - Les catégories Bankin' déterminent revenus, charges fixes, virements et dépenses variables (règles dans `config.json` et « Hypothèses »).
  - Les premiers mois d'un compte peuvent être partiels : les comptes sont souvent connectés progressivement.

### Netflix
Deux exports différents, qui se complètent :

| | Export complet (RGPD) | Historique simple |
|---|---|---|
| Obtenir | netflix.com › Compte › Télécharger vos informations personnelles (zip, quelques jours) | netflix.com › Compte › Profil › Activité de visionnage › Télécharger tout |
| Fichier lu | `CONTENT_INTERACTION/ViewingActivity.csv` | un CSV `Title,Date` |
| Précision | heure de début, durée, profil, appareil | date seule, un seul profil, pas de durée |
| Filtrage | bandes-annonces et lectures de moins d'une minute exclues ; **tous les profils sont gardés**, le choix se fait à l'affichage (voir « Profils et appareils ») | — |
| Rangement | `01_Video-et-musique/Netflix/<date>_export-complet/` | `01_Video-et-musique/Netflix/<date>_historique-simple.csv` |

- **Pays du visionnage** : la colonne `Country` de l'export complet (« FR (France) ») est lue pour le Top 10 du bon pays.
- **Profil et appareil** : `Profile Name` et `Device Type` sont gardés avec chaque visionnage. L'IP n'est pas lue.
- **Combinaison des deux** : l'export complet fait foi sur sa période. Le simple ne sert qu'après la fin du complet.
- **Format de date du simple** : `M/J/AA` ou `J/M/AA` selon la langue du compte. Rewind tranche avec les valeurs supérieures à 12 et refuse le fichier si c'est ambigu.
- **Limite** : l'historique simple n'a pas de durée, donc la vue Usages compte des lectures et non des heures.

### Spotify (historique étendu)
- **Obtenir** : spotify.com › Compte › Confidentialité › cocher « Historique de streaming étendu ». Il faut jusqu'à 30 jours, et on reçoit un zip.
- **Fichiers lus** : `Streaming_History_Audio_*.json` (plusieurs fichiers = un seul lot). `Streaming_History_Video_*` est ignoré.
- **Champs lus** : `ts` (fin de lecture, UTC), `ms_played`, titre, artiste, épisode et émission (podcasts), `skipped`, `incognito_mode`, URI (pour l'identifiant), et `platform` réduit à l'appareil sans numéro de version (« Android · samsung SM-G960F », « Mac », « Lecteur web », « Partenaire · sonos »). Les champs IP, user agent, nom d'utilisateur et pays de connexion ne sont pas lus.
- **Heure** : début = `ts − ms_played`, converti en Europe/Paris.
- **Rangement** : `01_Video-et-musique/Spotify/<date>_historique-etendu/`
- **À savoir** : l'export « compte » standard (1 an, sans horodatage précis) n'est pas reconnu. Il faut demander l'historique **étendu**.

### TikTok
- **Obtenir** : application › Profil › Paramètres › Compte › Télécharger vos données, format **JSON**. Fichier prêt en quelques jours.
- **Fichier lu** : `user_data_tiktok.json`, section `Activity › Video Browsing History › VideoList`.
- **Champ lu** : `Date` uniquement. Les liens et identifiants de vidéo ne sont pas conservés.
- **Heure** : supposée en UTC, convertie en Europe/Paris.
- **Durée** : TikTok ne la donne pas. Rewind l'estime en additionnant les sessions (une pause de plus de 30 minutes ouvre une nouvelle session), d'où le « ~ » devant ses durées.
- **Rangement** : `01_Video-et-musique/TikTok/<date>_export/`
- **À savoir** : l'export ne remonte que sur une période limitée. Redemander régulièrement permet d'accumuler l'historique, et les recouvrements sont gérés.

### YouTube (Google Takeout)
- **Obtenir** : takeout.google.com › ne cocher que « YouTube et YouTube Music » › Historique, format **JSON**.
- **Fichier lu** : `YouTube and YouTube Music/history/watch-history.json`
- **Champs lus** : `time` (UTC) et `title`. Les URL et les chaînes ne sont pas conservées.
- **Rangement** : `02_Google/<date>_takeout-youtube/`. Tous les dossiers `*_takeout-youtube` sont lus.
- **À savoir** :
  - L'historique est clairsemé (pause d'historique, suppressions). La couverture est donc marquée « incertaine », et la vue Usages n'en tire ni tendance ni phases.
  - Les CSV produits par des extensions de navigateur ( colonnes `Index,Date,Heure,Action,Titre Vidéo…` et `Type,Titre,URL,Chaîne…`) ne sont **pas** importés pour l'instant.

### Uber (trajets et Uber Eats)
- **Obtenir** : myprivacy.uber.com › Télécharger vos données (zip).
- **Fichiers lus, sans extraire le zip** :
  - `Uber Data/Rider/rider_lifetime_trips-0.csv` : trajets terminés, heures locales de prise en charge et de dépose, distance (convertie de miles en km), type de course, ville.
  - `Uber Data/Eats/eats_order_details-0.csv` : commandes terminées, heure de commande, restaurant, ville. Une ligne par article, regroupées par commande.
- **Montants** : ils sont gardés à part (table privée), uniquement pour rapprocher un trajet de son paiement dans Bankin'. Ils ne sont jamais additionnés ni affichés : le paiement est déjà compté dans Bankin'.
- **Non lus** : adresses, coordonnées GPS, appareils et IP.
- **Rangement** : `04_Uber/<date>_uber-data.zip`, gardé en zip.

### Amazon (Prime Video et commandes)
- **Obtenir** : amazon.fr › Compte › « Demander mes données » (`/hz/privacy-central/data-requests/preview.html`). Choisir « Prime Video » et « Vos commandes », ou toutes les catégories. Amazon envoie un e-mail de confirmation, puis un second quand les zips sont prêts (quelques jours, 30 au plus). L'onglet « Ajouter des données » ouvre cette page et rappelle les étapes.
- **Déposer** : les zips tels quels. Un zip qui ne contient ni visionnages ni commandes (Kindle, Alexa…) est refusé avec une explication.
- **Prime Video** : l'en-tête décide, pas le nom du fichier. Trois générations sont lues :
  - `PrimeVideo.ViewingHistory.csv` et `Your Prime Video Viewing Activity/Viewing History.csv` : une ligne par lecture, colonnes `Playback Start Datetime (UTC)`, `Seconds Viewed`, `Title`. La fin de lecture est calculée (début + durée) : la colonne de fin de l'export n'est pas fiable.
  - `Digital.PrimeVideo.Viewinghistory.csv` (ancien) : une ligne par heure de lecture (`Playback Hour`), sans durée.
  - Les textes y sont entourés de guillemets en trop et les vides s'écrivent « Not available » : les deux sont nettoyés.
  - Écartés : bandes-annonces (`Trailer`, `Promo`), lignes sans titre, lectures de moins d'une minute.
  - **Titres** : l'export écrit « Épisode-Série - Saison 2 » dans une seule colonne. Rewind le réécrit « Série: Saison 2: Épisode », comme Netflix. Quand un tiret peut couper à plusieurs endroits, il garde la série qui revient le plus souvent dans le fichier ; un titre vu une seule fois peut donc être mal coupé.
  - L'abonnement « Amazon Prime (Prime Video) » de la vue Abonnements s'appuie sur ces visionnages pour le coût par film ou par saison.
- **Commandes** : `Retail.OrderHistory.N.csv` (colonne `Total Owed`) ou `Your Amazon Orders/Order History.csv` (colonne `Total Amount`). Une ligne par article : nom de l'article, date et heure de commande, quantité. Les commandes annulées sont écartées.
- **Montants** : le prix de chaque ligne est gardé à part (table privée), uniquement pour rapprocher une commande d'un débit « AMAZON » ou « AMZN » des 7 jours suivants dans Bankin'. Il n'est jamais additionné ni affiché : une commande n'est pas une dépense, son paiement est déjà dans Bankin'.
- **Appareil (Prime Video)** : fabricant et modèle, et le type de profil (`Profile Type`, adulte ou enfant) ; l'export ne donne aucun nom de profil.
- **Non lus** : adresses, moyens de paiement, numéros de suivi, recherches, achats numériques (`Digital Content Orders.csv`), retours et remboursements.
- **Couverture** : de la première à la dernière ligne de chaque fichier.
- **Rangement** : `06_Amazon/<date>_export/`. Ce dossier est toujours parcouru, même si la liste `scan` de `config.json` ne le cite pas.
- **Limite** : les formats ont été relevés dans des lecteurs libres et des fichiers publiés, pas sur un export amazon.fr réel. Si un fichier n'est pas reconnu, son en-tête (sans aucune ligne de données) suffit pour corriger.

### Profils et appareils
Un compte partagé mélange plusieurs personnes. Rewind garde de quoi les distinguer, et décide **à l'affichage**, jamais à l'import :

| Service | Ce qui est gardé avec chaque ligne |
|---|---|
| Netflix complet | profil (`Profile Name`), appareil (`Device Type`) |
| Netflix simple | rien : l'historique est téléchargé depuis un seul profil |
| Spotify | appareil (dérivé de `platform`), écoute en mode incognito |
| Prime Video | appareil, type de profil (adulte ou enfant) |

- `netflix_profiles` (`config.json`) dit quels profils sont les tiens. Les visionnages des autres restent dans la base locale, masqués partout ; « Hypothèses & couverture » en donne le nombre, jamais les noms. Liste vide : tous les profils sont affichés.
- **Mise à jour d'une base existante** : chaque lecteur a un numéro de version (`READER_VERSION`, `rewind/importers/__init__.py`). Quand il augmente, un fichier déjà importé est relu une fois au prochain import : mêmes identifiants, donc aucun doublon ; les métadonnées sont complétées et les lignes jusque-là écartées (autres profils) s'ajoutent.

### Personnes : qui regarde quoi (`personnes.json`)
Au-delà des profils, on peut dire qu'un visionnage, une série, un appareil ou un profil appartient à quelqu'un d'autre. Tout est gardé dans `personnes.json` (fichier personnel, jamais versionné ; modèle : `personnes.exemple.json`), écrit uniquement par l'écran « Qui regarde ? » ou le bouton « Ce n'est pas moi » d'une carte du jour, ou à la main.

- **Personnes** : `moi` existe toujours ; les autres ont un identifiant `p-…` et un nom. « Autres profils » est implicite : il reçoit les profils Netflix hors `netflix_profiles` qui ne sont attribués à personne.
- **Profils** : `profils.netflix` associe un nom de profil à une personne.
- **Règles** : une source (`netflix`, `spotify`, `prime`), une personne, et au moins un critère parmi `profil`, `appareil`, `serie` (série, film, artiste ou émission), `titre`, `du`, `au`, `heures` (`[début, fin]`, un créneau peut passer minuit : `[22, 2]`). Les prochains imports suivent les mêmes règles.
- **Exceptions** : `{ identifiant d'un visionnage : personne }`, une ligne à la fois.
- **Priorité** : exception, puis règle (la plus précise ; à égalité, la plus récente), puis profil, puis `netflix_profiles` (→ « Autres profils »), puis « Moi ».
- **Annulation** : le fichier est écrit de façon atomique ; « Annuler la dernière modification » revient à la version précédente (20 étapes au plus, tant que Rewind tourne).
- Rien n'est attribué automatiquement : un aperçu (nombre de lignes concernées, période) s'affiche avant chaque règle.

**Vue de** (menu en haut) : « Moi » par défaut, une autre personne, ou « Foyer » (tout le monde). Toutes les vues (jour, calendrier, usages, Top 10, abonnements) n'utilisent que les lignes de la personne choisie. L'API prend `?vue=<id>` ; les écritures passent par `POST /api/personnes/<action>` avec la même protection que les autres (page locale seulement).

**Abonnements partagés** : chaque abonnement peut avoir `qui_paie` (un identifiant de personne, ou `foyer`) et `partage` (liste de personnes, par défaut tout le foyer). Payé par une autre personne : rien n'est à la charge de la vue « Moi ». Réparti sur le foyer : chaque personne porte sa part (ex. 50 % à deux) et le coût par contenu est calculé sur ses propres visionnages. Sans `qui_paie`, c'est toi qui paies, comme avant.

**Confidentialité** : les noms de profils et de personnes n'apparaissent que dans « Qui regarde ? » et le menu « Vue de ». `python3 -m rewind check` contrôle la vue « Moi », puis la vue « Foyer » dès qu'il y a plusieurs personnes ou des lignes masquées.

### Exports non importés pour l'instant
| Source | Pourquoi |
|---|---|
| Google Takeout complet / Maps | lieux précis : à traiter à part, avec un floutage |
| Facebook, Quora | pas encore de besoin |
| Bankin' `.xls` | doublon du CSV (à côté de chaque CSV) |

### Top 10 Netflix par pays (classement public, pas un export personnel)
- **Source** : `https://www.netflix.com/tudum/top10/data/all-weeks-countries.tsv`, un seul fichier pour tous les pays (environ 33 Mo).
- **Format vérifié** : TSV en UTF-8, colonnes `country_name`, `country_iso2`, `week`, `category`, `weekly_rank`, `show_title`, `season_title`, `cumulative_weeks_in_top_10`.
  - `week` est le **dimanche** qui clôt la semaine Netflix, du lundi au dimanche. L'archive commence le 4 juillet 2021, sans trou.
  - `category` vaut `Films` ou `TV`. Ce sont deux classements séparés de 10 titres chacun.
  - `season_title` vaut `N/A` pour les films, sinon par exemple `Série: Season 2`, `Lupin: Part 3`, `Stranger Things 4`, `Série: Limited Series`, ou une saison nommée (anthologies).
  - Les titres sont surtout les titres originaux ou anglais. Certaines productions locales gardent leur titre français.
  - `cumulative_weeks_in_top_10` repart de 1 au début de l'archive. Un titre classé avant juillet 2021 n'y laisse donc aucune trace.
- **Importer** : `python3 -m rewind top10 --telecharger --pays FR,ES`, ou `python3 -m rewind top10 chemin/all-weeks-countries.tsv --pays FR,ES` avec un fichier déjà téléchargé.
  - Le téléchargement est une **simple requête GET** du fichier public, sans corps, sans cookie et sans paramètre. Aucune donnée de visionnage n'est envoyée. Le fichier est gardé dans `data/top10/`.
  - L'import peut être **rejoué** : chaque classement (pays, semaine, catégorie) du fichier remplace l'ancien s'il a changé, sans doublon. Les colonnes sont vérifiées et un fichier au mauvais format est refusé.
  - La commande n'affiche que des nombres, jamais un titre vu.
- **Pays d'un visionnage** : celui de la colonne `Country` de l'export Netflix complet. Sinon (historique simple), la période de `top10.periodes` dans `config.json` qui contient la date. Sinon `pays_par_defaut`.
  - Si le classement de ce pays n'a pas été importé, la semaine est « non couverte ».
- **Rapprochement**, pour chaque visionnage et la semaine qui le contient :
  - Pour un **film**, le titre doit correspondre (sans accents, ponctuation ni casse).
  - Pour un **épisode**, la série doit correspondre **et** la saison ou la partie (« Saison 2 », « Partie 3 », « Stranger Things 4 », « Série limitée »…).
  - **Alias** : `rewind/top10_alias_base.json` contient des titres français courants. `top10_alias.json`, à la racine et personnel, est prioritaire. La valeur est un titre, ou `{"titre": …, "saison": …}`, ou `null` pour « vérifié : jamais classé ».
  - Une correspondance ambiguë n'est **jamais validée** automatiquement : film et série du même nom, plusieurs titres possibles, saison inconnue alors que la série était classée.
- **Quatre états** :

| État | Quand |
|---|---|
| dans le Top 10 | le film, ou la série et la saison, sont classés cette semaine-là dans ce pays |
| hors Top 10 | le titre est identifié dans l'archive mais pas classé cette semaine-là (par exemple, une autre saison l'était), ou il est déclaré `null` dans les alias |
| titre ou saison à vérifier | titre introuvable (souvent traduit), ambigu, ou saison impossible à identifier |
| semaine non couverte | semaine absente de l'archive, pas encore publiée, antérieure à juillet 2021, ou pays non importé : **jamais** comptée « hors Top 10 » |

- **Affichage** :
  - Un badge « Nº 3 · Top 10 Netflix France cette semaine » sur un visionnage classé.
  - Sous chaque mois du calendrier, la part des visionnages vérifiables (dans ou hors du Top 10) qui étaient classés, avec le nombre inclus et le nombre écarté. Chaque visionnage compte, pas chaque titre.
  - L'onglet **Top 10** reprend le détail mois par mois, la liste « Je l'ai vu avant son entrée dans le Top 10 » et les titres à vérifier.
- **« Vu avant son entrée »** : compare la semaine du premier visionnage à la première semaine classée dans l'archive du pays, pour ce film ou cette saison.
  - « Impossible à trancher » quand le visionnage précède l'archive, quand la saison n'est pas identifiée, ou quand le visionnage est plus récent que la dernière semaine publiée.
  - Un titre classé dès la première semaine de l'archive était peut-être déjà entré avant.


---

## 4. Abonnements : périodes de facturation et coût par contenu

Cette couche répond à deux questions : « combien je paie mes abonnements, hausses comprises ? » et « combien me coûte chaque film ou série que je regarde, et ce coût monte-t-il ou baisse-t-il ? ». Elle fonctionne **sans aucun export bancaire** : Bankin' n'est qu'un bonus qui propose des rapprochements.

### Déclarer un abonnement
- **Dans l'interface** : onglet **Abonnements**, formulaire « Ajouter un abonnement ». On choisit le service, le **pays de facturation** (France par défaut), la formule et les options, puis on indique la date de début, la date de fin éventuelle (résiliation), le jour de prélèvement et le moyen de paiement (carte ou prélèvement, PayPal, autre). Un **aperçu** des périodes générées s'affiche avant d'enregistrer.
  - L'enregistrement passe par un POST local (`/api/abonnements/…`) : hôte 127.0.0.1, même origine, en-tête `X-Rewind`, comme le dépôt d'exports. Aucune requête ne sort de la machine.
- **Ou à la main** : `abonnements.json` à la racine. Ce fichier est personnel et jamais versionné ; `abonnements.exemple.json` en donne un modèle. Le serveur recharge les données tout seul après chaque modification.

| Champ | Rôle |
|---|---|
| `service`, `formule`, `options` | clés de la grille (ex. `netflix`, `Standard`, `["membre_supplementaire"]`). `service: "autre"` + `nom` pour un service absent de la grille |
| `pays` | pays de facturation, ISO-2 (défaut : `abonnements.pays_par_defaut`, sinon `top10.pays_par_defaut`, sinon `FR`) |
| `debut`, `fin` | date du premier prélèvement ; date de résiliation (aucun prélèvement à partir de cette date) |
| `jour` | jour de prélèvement (défaut : jour de `debut`). Ramené au dernier jour d'un mois court |
| `moyen` | `carte` (ou `banque`), `paypal`, `autre` |
| `montant`, `devise` | montant mensuel saisi pour tout l'abonnement (prime sur la grille) |
| `rythme` | facultatif : `mensuel` ou `annuel` (une échéance par an, à la date anniversaire ; le montant est alors celui de l'année). Par défaut : celui de la formule dans la grille |
| `periodes` | corrections : `{du, au, montant, motif}` (prix réduit ou différent ; `montant: 0` = offert ou inclus ailleurs, l'échéance existe toujours), `{du, formule}` (changement de formule), `{du, au, pause: true}` (aucun prélèvement), `{du, pays}`, `jour_de_facturation`, `moyen`. La plus récente de la liste l'emporte |
| `rapprochements` | décisions sur les opérations bancaires proposées : `confirme` (avec le montant prélevé) ou `rejete` |

**Chercher autour d'une date** (`POST /api/abonnements/chercher`, seulement si les montants sont affichés). Quand le libellé bancaire n'est pas reconnu, on indique un mois où l'on est sûr d'avoir payé : Rewind liste toutes les sorties d'argent à ± 3, 7 ou 15 jours (hors virements internes et remboursements). Une fois le prélèvement reconnu et confirmé, Rewind repère les opérations au même libellé (chiffres ignorés) au même décalage de jours pour les autres échéances ; elles sont proposées avec une case à cocher, jamais confirmées seules.

### Grille de tarifs indicatifs (`rewind/tarifs_abonnements.json`)
- Prix mensuels **publics** TTC, par **pays** (ISO-2) et **devise**, par formule et par option, avec leur **date d'effet**, l'**URL de la source** et la **date du relevé**. Elle est versionnée avec le code et ne déclenche aucune requête à l'exécution.
- Elle couvre la **France** au relevé du 12 décembre 2026 : Netflix, Spotify, YouTube Premium, Deezer, Disney+, Prime Video (Amazon Prime), Uber One et Deliveroo Plus. Les autres pays restent vides ; il suffit d'ajouter leurs entrées, avec la même structure, pour les accueillir sans toucher au code.
- Une formule facturée une fois par an porte `prix_annuel` à la place de `prix_mensuel` (Amazon Prime annuel, Uber One annuel). Une formule offerte a un prix de 0 (Deliveroo Plus Argent avec Amazon Prime) : elle compte comme abonnement, pour 0 €.
- `statut: "a_verifier"` : prix attesté par une source, mais dont la date d'effet (ou la valeur exacte) ne l'est pas. La note dit pourquoi. Les échéances qui en dépendent sont signalées.
- `du: null` : prix connu sans date de début ; il n'est jamais utilisé pour générer des périodes.
- `existants` : date plus tardive pour les abonnés déjà en place, quand la source la donne.
- `formules[].fin` : formule retirée. Rewind garde le dernier tarif relevé et le signale « à vérifier ».

### Génération des périodes
1. **Échéances** : la date de début, puis un prélèvement par mois au jour de prélèvement, jusqu'à aujourd'hui ou jusqu'à la résiliation.
2. **Montant de chaque échéance**, du plus fiable au moins fiable :
   - opération bancaire **confirmée** ;
   - montant **saisi** (période corrigée ou montant de l'abonnement) ;
   - **grille** du pays de l'échéance, marquée « estimé ».
   - Sans tarif pour ce pays ou cette formule, le montant reste **inconnu** avec un message (« pas de tarif indicatif pour le pays … : saisis le montant à la main ») : **jamais** de prix emprunté à un autre pays.
3. **Hausse** : elle s'applique au **premier prélèvement à partir de sa date d'effet**. Pour un abonnement commencé avant la hausse, c'est la date `existants` qui compte quand la source la donne. Sinon, l'hypothèse est que les abonnés en place sont alignés dès cette date d'effet ; l'utilisateur corrige si son prélèvement a changé plus tard.
4. **Périodes** : les échéances consécutives au même montant, de même origine et de même formule sont regroupées. La frise montre « 13,49 € → 14,99 € en mai 2025 ».
5. **Devises** : chaque échéance garde la sienne. Les totaux sont donnés par devise, sans conversion ni addition entre devises.

### Rapprochement bancaire (suggestions, jamais automatique)
- **Opérations examinées** : les sorties d'argent Bankin', hors virements internes, remboursements, revenus et opérations exclues (classement d'`engine.py`).
- **Proposées** quand :
  - le libellé contient le nom du service (`libelles` dans la grille) ou un intermédiaire (`abonnements.intermediaires`, par défaut PayPal, Apple, iTunes, Google Play) ;
  - **et** le montant est égal à l'attendu, à `abonnements.tolerance` près (0,02 par défaut) ;
  - **et** la date est à ± `abonnements.fenetre_jours` (3) de l'échéance, quand le jour de prélèvement est connu, sinon n'importe quand pendant la période.
- **Cas particulier** : un libellé au nom du service, à la bonne date mais d'un **autre montant**, est aussi proposé (« hausse ou formule à corriger ? »).
- **Ambiguïté** : si plusieurs opérations conviennent pour une échéance, toutes sont marquées « ambigu ». **Rien n'est jamais validé sans l'utilisateur.**
- **Décisions** : confirmer remplace le montant estimé par le montant prélevé ; rejeter écarte l'opération pour cet abonnement. Les décisions sont gardées dans `abonnements.json`.

### Coût par contenu, par visionnage, par heure
- **Unité « contenu »** : un film, ou une saison d'une série (« Série · Saison 2 ») ; un épisode sans saison compte pour sa série.
- **Unité « visionnage »** : une lecture (un épisode, un film). Pour Spotify : une écoute, et le coût par heure.
- **Répartition** : le montant de **chaque période de facturation** est réparti à parts égales entre les contenus (ou les visionnages) de cette période. Un contenu regardé pendant plusieurs périodes reçoit une part dans chacune ; son coût est la somme de ses parts.
  - Chiffre de synthèse : total payé ÷ contenus distincts.
  - Courbe : part d'un contenu dans le mois.
  - Par heure : total ÷ heures, d'après les durées de l'export complet.
- **Couverture** : une période ne compte que si l'export de visionnages la couvre entièrement. Pour les historiques complets (Netflix, Spotify étendu), la couverture va jusqu'à la date de l'export : « rien regardé » y est une information.
- **Cas limites** :
  - **Mois payé sans visionnage** : compté à part (« 3 mois payés sans rien regarder (≈ 43 €) »), inclus dans le total, absent de la courbe (pas de pic infini).
  - **Visionnage hors de toute période connue**, ou période au montant inconnu : « coût inconnu », jamais 0 €.
  - **Estimé ou confirmé** : distingués partout (frise hachurée ou pleine, tableaux, tops).
- **Courbe** : coût mensuel par contenu (ou par visionnage), lissé sur 3 mois (rapport des sommes), avec les dates de hausse de prix en repère.
- **Tendance** :
  - Elle compare les 12 derniers mois aux 12 précédents (à défaut, deux moitiés égales d'au moins 3 mois), avec la même fonction que la vue Usages (`usage.compare`). Le seuil de « stable » est de 5 %, car un prix bouge peu.
  - **Décomposition log-additive** : coût par contenu = payé par mois ÷ contenus par mois, donc `ln(variation) = ln(variation du prix mensuel) − ln(variation des contenus par mois)`.
  - Chaque effet reçoit une part de la variation proportionnelle à son logarithme, et les deux parts s'additionnent : « −24 % : +3 points dus aux tarifs, −27 points dus à ta consommation ».
- **Part des charges** : sur les mois bancaires complets, abonnements déclarés ÷ charges fixes du mois (ratio seulement). Un abonnement prélevé sur le compte fait déjà partie de ces charges.

### Confidentialité : où les montants peuvent apparaître
- Par défaut, **aucun montant** n'est affiché. Le réglage `abonnements.afficher_montants` (`config.json`, sinon le bouton de la vue) l'autorise **uniquement** dans la vue Abonnements : périodes, totaux, coût par contenu, opérations proposées.
- Toutes les autres réponses de l'API restent sans montant. Les opérations bancaires brutes ne sont visibles nulle part ailleurs.
- `python3 -m rewind check` :
  - ajoute les montants d'abonnement (échéances et grille) à la liste des montants recherchés dans **toutes** les réponses ;
  - contrôle **toujours** la version sans montants de la vue ;
  - si le réglage est actif, n'autorise des montants que sous les clés d'argent de cette vue.

| Réglage (`config.json`, bloc `abonnements`) | Défaut |
|---|---|
| `afficher_montants` | absent : choix fait dans la vue, sinon `false` |
| `fichier` | `abonnements.json` |
| `pays_par_defaut` | `top10.pays_par_defaut`, sinon `FR` |
| `intermediaires` | `["PAYPAL", "APPLE.COM", "ITUNES", "GOOGLE PLAY"]` |
| `tolerance`, `fenetre_jours` | `0.02`, `3` |

---

## 5. Ajouter un nouveau fournisseur (pour le code)
1. **Détection** : `rewind/importers/__init__.py`, fonction `detect`, par en-tête CSV ou nom de fichier JSON. Pour un zip, ajouter aussi un motif dans `MARKERS` (`rewind/ajouter.py`).
2. **Lecture** : `rewind/importers/sources.py`. Renvoyer `_res(source, events, cov=(début, fin), certainty=…, note=…)`. Chaque événement passe par `_ev(…, key=…)` avec une clé **stable** : l'horodatage d'origine, plus un identifiant du fournisseur s'il existe.
3. **Rangement** : une entrée dans `DEST` (`rewind/ajouter.py`) et, si besoin, un chemin dans `scan` (`config.json`, motifs `*` acceptés).
4. **Affichage** : `SOURCES` (`model.py`), `SRC`/`HEX`/`ICON` (`web/app.js`) et, pour la vue Usages, `ENT` (`usage.py`).
5. **Tests** : un test d'import, un test de réimport identique (aucun doublon) et un test de recouvrement (export plus récent). Puis `python3 -m rewind check` (aucun montant dans l'API hors de la vue Abonnements autorisée).
6. **Abonnements** : pour répartir le coût d'un abonnement sur ce service, renseigner `source` et `niveau` (`contenu`, `visionnage` ou `heure`) du service dans `rewind/tarifs_abonnements.json`.
