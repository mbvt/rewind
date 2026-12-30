# Rewind — feuille de route (1.2.0)

État au 13 décembre 2026, version 0.10.0 (0.11.0 en revue) ; tableau du § 2 mis à jour le 30 décembre 2026 (0.13.1). Ce document propose l'ordre des prochains chantiers. Aucune date n'est promise : l'ordre peut changer selon les exports réellement reçus.

Ajouts du 17 décembre 2026 (1.1.0) : l'auto-hébergement (§ 6, détail dans `HEBERGEMENT_1.1.0.md`) et l'idée des notes et humeurs (§ 7, à revoir).

Ajouts du 30 décembre 2026 (1.2.0) : la prise en main sans terminal (§ 2 et § 6) : lanceurs à double-cliquer, bouton « Essayer avec des données fictives », zip publié sur la page Releases.

Les faits sur les formats viennent de pages d'aide officielles et de lecteurs open source, relevés le 12 décembre 2026. Tout ce qui est marqué **à confirmer** doit être vérifié sur un vrai fichier avant d'écrire le lecteur.

---

## 1. Comment un fournisseur entre dans la liste

Un export est retenu s'il coche les quatre cases :

1. **Lisible par machine et stable** : CSV ou JSON, pas un PDF.
2. **Horodaté** : à la minute de préférence. Une date seule reste « dans la journée ».
3. **Il apporte un croisement nouveau**, pas seulement un compteur de plus.
4. **Il respecte les règles du projet** : lecture seule, ni adresse ni position ni IP, aucun montant affiché hors de la vue Abonnements, jamais deux devises additionnées.

Chaque ajout suit la procédure du § 5 de `FORMATS_1.3.0.md` : détection, lecture, rangement, affichage, tests, puis `python3 -m rewind check`.

---

## 2. Ordre proposé

| Version | Chantier | État |
|---|---|---|
| 0.11.0 | Amazon : Prime Video et commandes | livré (PR #2) |
| 0.12.0 | **Profils et personnes** : filtrer par profil, dire « ce n'est pas moi », choisir qui paie un abonnement | livré (PR #4 et #5), voir § 3 |
| 0.13.0 | **Prise en main sans terminal** : lanceurs à double-cliquer (Windows, macOS, Linux), bouton « Essayer avec des données fictives », zip sur la page Releases | livré (PR #1 du dépôt public), voir § 6 ; à essayer sur un vrai Mac et un vrai Windows |
| 0.14.0 | Plusieurs sources d'argent + **Revolut** | à faire, demande un vrai relevé pour confirmer deux points |
| 0.15.0 | **PayPal** | à faire |
| 0.16.0 | Import bancaire générique (CSV à colonnes choisies, OFX, QIF) | à faire |
| 0.17.0 | Apple Music, Strava | à faire |
| 0.18.0 | Suivi des demandes et rappel de fraîcheur | à faire |
| avant 1.0.0 | **Auto-hébergement, priorité 1** : contrôle d'hôte sur les lectures, Windows (fuseaux, encodage) | fait (PR #9), voir `HEBERGEMENT_1.1.0.md` |
| 1.0.0 | Guide de contribution, commande `rewind` installable, dossier de données séparé | à faire (licence MIT : faite) |
| plus tard | Deezer, Disney+, Letterboxd, Instagram, Google Maps | en attente d'un vrai export ou d'un besoin |
| à revoir | **Notes et humeurs** sur les journées | idée, voir § 7 |
| à revoir | Mode serveur (`--host`, mot de passe obligatoire, systemd, Docker) | seulement si le besoin se confirme : le tunnel SSH suffit d'ici là |

---

## 3. Profils et personnes (0.12.0, livré)

Un compte Netflix ou Spotify est souvent partagé. Avant la 0.12.0, `netflix_profiles` filtrait à l'import : les visionnages des autres profils n'étaient pas enregistrés, et changer d'avis obligeait à réimporter. Spotify n'a pas de profils du tout.

### Ce que les exports permettent
| Service | Qui ? | Avec quoi |
|---|---|---|
| Netflix complet | le profil | `Profile Name`, et l'appareil (`Device Type`) |
| Netflix simple | aucun | téléchargé depuis un seul profil ; tri par titre ou par période seulement |
| Spotify | aucun profil | l'appareil (`platform`), le pays de connexion, le mode incognito |
| Prime Video | aucun nom | l'appareil, et le type de profil (adulte ou enfant) |

### Décisions prises (13/12/2026)
- **Tout garder en base.** Les visionnages des autres profils restent sur la machine, masqués par défaut, pour pouvoir réattribuer sans réimporter.
- **Abonnement partagé : un payeur, ou le foyer.** Chaque abonnement désigne qui le paie : une seule personne, ou le foyer (réparti). Le coût par contenu en découle.

### Découpage
- **PR A, sans changement visible** : chaque visionnage ou écoute garde son profil et son appareil ; tous les profils sont importés ; un fichier importé par une ancienne version d'un lecteur est réimporté une fois, sans doublon ; `netflix_profiles` continue de dire quels profils sont « moi ».
- **PR B, les personnes** :
  - fichier personnel `personnes.json` (modèle versionné `personnes.exemple.json`) : les personnes, l'attribution de chaque profil, des règles (service, profil, appareil, titre, période, créneau) et des exceptions par visionnage ;
  - priorité : exception, puis règle la plus précise, puis profil, puis « Moi » ; tout est recalculé au chargement ;
  - filtre global « Vue de : Moi ▾ » appliqué à toutes les vues ;
  - écran « Qui regarde ? » et action « Ce n'est pas moi » dans la vue Jour, avec aperçu du nombre de visionnages concernés et annulation ;
  - aucune attribution automatique.

## 4. L'argent au-delà de Bankin'

### 4.1 Préalable : plusieurs sources d'argent (0.14.0)

Aujourd'hui, Bankin' est « la seule source des dépenses ». Ajouter Revolut ou PayPal casse cette hypothèse, pour deux raisons :

- **Les doublons entre sources.** Si le compte Revolut est aussi branché dans Bankin', la même dépense arrive deux fois. Le rapprochement ligne à ligne existe déjà entre deux exports Bankin' (même date et même montant, puis compte et libellé). Il faut l'étendre entre sources, avec une règle de priorité : la source directe fait foi, l'agrégateur complète.
- **Les mouvements internes.** Un virement de la banque vers Revolut n'est pas une dépense. Les recharges (`TOPUP`), les changes (`EXCHANGE`) et les transferts doivent être reconnus et sortis du budget.

À décider avant de coder : une source directe remplace-t-elle l'agrégateur sur sa période, ou les deux sont-elles rapprochées ligne à ligne ? Recommandation : rapprocher ligne à ligne, comme pour Bankin', parce que rien n'est alors écarté sans trace.

### 4.2 Revolut (0.14.0)

- **Obtenir** : dans l'appli ou sur le web, ouvrir le compte d'une devise › Relevé › format Excel › choisir les dates › Générer. Le fichier arrive tout de suite. L'option « Excel » livre en fait un CSV.
- **Colonnes** : `Type, Product, Started Date, Completed Date, Description, Amount, Fee, Currency, State, Balance`. Dates au format `AAAA-MM-JJ HH:MM:SS`.
- **Ce que ça apporte** : l'heure. Bankin' ne donne qu'une date ; avec Revolut, une dépense peut se placer dans le fil de la journée, à côté du trajet ou de la série.
- **Règles de lecture** :
  - reconnaître les colonnes par leur nom, pas par leur position (le format a changé en 2018, 2019 et 2021) ;
  - ne garder que les lignes `COMPLETED` ;
  - un relevé par devise : plusieurs fichiers forment un seul lot ; une devise n'est jamais additionnée à une autre, et le budget relatif ne porte que sur la devise principale ;
  - frais (`Fee`) gardés à part, jamais affichés.
- **À confirmer sur un vrai relevé** : le fuseau des horodatages (UTC ou heure locale), les en-têtes quand l'appli est en français, la façon dont les coffres apparaissent, les autres valeurs de `Type` et `State`.
- **Autre voie** : la demande d'accès RGPD (Profil › Compte › Documents, ou dpo@revolut.com), délai légal d'un mois. Le relevé suffit pour Rewind.

### 4.3 PayPal (0.15.0)

- **Obtenir** : sur le web, Activité › icône de téléchargement › Personnalisé. CSV, 12 mois au maximum par rapport, 7 ans d'historique : il faut donc plusieurs fichiers.
- **Colonnes utiles** : `Date, Time, TimeZone, Name, Type, Status, Currency, Gross, Fee, Net, Transaction ID, Reference Txn ID, Balance Impact`.
- **Ce que ça apporte** : le nom du marchand derrière un prélèvement « PayPal ». La vue Abonnements rapproche aujourd'hui ces prélèvements par le montant et la date seulement, avec des cas ambigus. Avec l'export PayPal, l'ambiguïté disparaît.
- **Règles de lecture** : `Transaction ID` comme clé stable ; lignes `Memo` et en attente écartées ; une conversion de devise produit plusieurs lignes à regrouper ; les noms de marchands restent dans la table privée, comme les libellés bancaires.
- **À confirmer** : les en-têtes en français (prévoir une table d'équivalences), le format de date et la virgule décimale.

### 4.4 Import bancaire générique (0.16.0)

- **Pourquoi** : BoursoBank exporte en CSV, QIF et OFX ; BNP Paribas en CSV, OFX et QIF ; N26 en CSV depuis le web. Un lecteur par banque ne tiendrait pas dans le temps.
- **Quoi** : OFX et QIF lus directement ; pour un CSV inconnu, l'écran « Ajouter » demande quelles colonnes sont la date, le libellé et le montant, et garde ce choix pour la prochaine fois.
- **Limites à afficher** : date sans heure, et historique souvent court (quelques mois selon la banque). D'où le rappel de fraîcheur du § 6.

---

## 5. D'autres pans de vie

| Service | Obtenir | Ce qu'on lirait | Réserve |
|---|---|---|---|
| **Amazon** (0.11.0) | Compte › Données et confidentialité › Demander mes données | visionnages Prime Video, commandes (sans montant affiché) | déjà sur une branche ; le format change selon les générations d'export |
| **Apple Music** | privacy.apple.com › copie des données › Apple Media Services | `Apple Music Play Activity.csv` : titre, début, fin, durée en millisecondes, décalage UTC | pas de colonne artiste fiable ; le fichier contient IP et appareils, à ignorer ; colonnes réordonnées d'un export à l'autre |
| **Strava** | strava.com/account › Download your account | `activities.csv` : date, type, durée, distance | fuseau à confirmer ; les tracés GPX et FIT ne sont **pas** lus |
| **Deezer** | deezer.com › Compte › Mes données personnelles, environ 7 jours | historique d'écoute | format à confirmer sur un vrai export |
| **Disney+** | portail de droits de Disney, pas de bouton | visionnages horodatés, d'après un lecteur open source | à confirmer, délai d'un mois |
| **Letterboxd** | Réglages › Data › Export | `diary.csv`, dates seules | « dans la journée » uniquement |
| **Instagram / Meta** | Espace Comptes › Télécharger vos informations, JSON, « depuis toujours » | activité horodatée | beaucoup de tiers dans l'export : ne lire que sa propre activité |
| **Google Maps** | export depuis le téléphone (`Timeline.json`), plus dans Takeout | lieux | contraire à la règle « ni position » tel quel : seulement avec un floutage par ville, à décider |

Écartés pour l'instant, faute d'export exploitable : Deliveroo (formulaire de contact, contenu inconnu), Twitch (pas d'historique de visionnage), Steam (totaux seulement), Lydia (PDF).

---

## 6. Faciliter l'adoption

- **Suivi des demandes** (0.18.0). Noter pour chaque service la date de la demande ; Rewind affiche l'échéance légale d'un mois et le délai réellement constaté. Tout reste local, dans un fichier personnel jamais versionné.
- **Rappel de fraîcheur.** « Ton export Spotify date de huit mois » sur la carte du service, avec le lien pour redemander. Utile surtout pour les banques à historique court.
- **Kit contributeur** (1.0.0). Un guide pas à pas à partir du § 5 de `FORMATS`, un générateur de faux export par fournisseur dans `demo/`, et les trois tests imposés : import, réimport sans doublon, recouvrement par un export plus récent.
- **Licence.** MIT, choisie avant de rendre le dépôt public (fichier `LICENSE`).
- **Démarrer sans terminal** (fait). Un zip publié sur la page Releases à chaque tag `v*` (workflow `.github/workflows/release.yml`, après les tests), et des lanceurs à double-cliquer : `Rewind-Windows.py`, `Rewind.command`, `rewind.sh`, et `Rewind.bat` en secours sous Windows. En 0.13.1, `Rewind-Windows.py` devient le lanceur Windows recommandé : Windows 11 bloque sans recours un `.bat` venu d'Internet quand le Contrôle intelligent des applications est actif, alors qu'un `.py` est ouvert par Python, un programme signé. Ils trouvent Python, expliquent comment l'installer s'il manque, ajoutent `tzdata` sous Windows avec l'accord de la personne, puis lancent `serve`. Sur l'accueil vide, le bouton « Essayer avec des données fictives » lance la démo à part. Reste à faire : les essayer sur un vrai Mac et un vrai Windows ; plus tard, signer les lanceurs ou proposer une vraie application, pour éviter l'avertissement du premier lancement.
- **Installation en une commande.** Un point d'entrée `rewind` installable, pour ne plus dépendre du dossier courant. Moins urgent depuis les lanceurs : il sert surtout à qui utilise un terminal.
- **Installation avec un assistant.** `AGENTS.md`, à la racine, guide un LLM : repérage du système, démo, demandes d'export, ajout, analyses, sans jamais lui faire lire les exports. À tenir à jour quand une commande change.
- **Auto-hébergement.** L'état des lieux et l'ordre des chantiers sont dans `HEBERGEMENT_1.1.0.md` : l'ordinateur personnel est couvert (Windows à corriger), le serveur passe aujourd'hui par un tunnel SSH.
- **Logos.** Décision du 17/12/2026 : logos officiels pour Netflix, Spotify, YouTube, TikTok et Uber (tracés Simple Icons, non modifiés), uniquement pour désigner la source d'une donnée. Amazon, Prime Video et Bankin' gardent un pictogramme maison, faute de tracé disponible. Tout est dans `LOGO` (`rewind/web/app.js`) : retirer une ligne ramène le pictogramme. À revoir avant de rendre le dépôt public (charte de chaque marque).

---

## 7. Notes et humeurs sur les journées (idée, à revoir)

Aujourd'hui, Rewind ne montre que ce que les services ont enregistré. Une note ou une humeur serait la première donnée **saisie** par la personne : elle dit pourquoi une journée ressemble à ça (« déménagement », « malade », « vacances »), ce qu'aucun export ne sait.

Ce que ça pourrait être :

- **Dans la vue Jour** : un champ de texte court et une humeur sur une petite échelle (cinq niveaux), tous deux facultatifs.
- **Stockage** : un fichier personnel `notes.json`, jamais versionné, sur le modèle de `personnes.json` (écriture locale, aperçu, annulation).
- **Dans Parcourir** : un rendu « humeur » du calendrier, et un repère sur les jours annotés.
- **Croisement** : l'humeur en regard des usages (les semaines de forte écoute, les jours sans rien).

Points à trancher avant de coder :

1. **Est-ce encore Rewind ?** Le projet relit des exports ; il deviendrait aussi un journal. Une note demande une saisie régulière, donc un usage quotidien que rien d'autre dans Rewind ne demande.
2. **Sensibilité.** Une note est plus intime que tout le reste, et une humeur touche à la santé. Elle ne doit sortir ni dans une capture, ni vers un assistant (`AGENTS.md` l'interdit déjà pour les fichiers personnels), et le mode serveur ne devrait pas exister sans mot de passe si elle existe.
3. **Import plutôt que saisie ?** Des applications de suivi d'humeur exportent en CSV (Daylio, par exemple, à confirmer sur un vrai fichier). Lire leur export resterait dans la logique du projet.
4. **Aucune interprétation automatique.** Afficher côte à côte, sans conclure qu'un service « rend » de bonne ou de mauvaise humeur.

Proposition : commencer par la note seule (un texte par jour, affiché dans Jour et repéré dans Parcourir), et décider de l'humeur ensuite.

---

## 8. Ce dont j'ai besoin pour avancer

1. Un vrai relevé Revolut (même court), pour confirmer le fuseau et les en-têtes.
2. La revue de la PR #2 (Amazon).
3. Le choix de la licence.
4. Une décision sur Google Maps : floutage par ville, ou exclu.
5. Une décision sur les notes et humeurs (§ 7) : note seule, note et humeur, ou import d'une application dédiée.
6. Un essai sur un vrai Windows des corrections de la PR #9 (fuseaux, encodage), simulées sous Linux jusqu'ici.
7. Un essai des lanceurs sur un vrai Mac (`Rewind.command`, avertissement du premier lancement) et un vrai Windows (`Rewind-Windows.py` et `Rewind.bat`, installation de `tzdata`), depuis le zip de la page Releases.
