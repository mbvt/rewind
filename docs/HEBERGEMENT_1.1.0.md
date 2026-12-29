# Rewind — peut-on l'héberger soi-même ? État des lieux (1.1.0)

État au 29 décembre 2026, sur `main` (commit `a0930da`). La 1.0.0 (17 décembre) relevait deux défauts sous Windows et une faille de lecture : la PR #9 les a corrigés, et cette version le reflète. La question : une personne qui télécharge le dépôt, sans rien connaître du projet, peut-elle le faire tourner chez elle ?

**Réponse courte.** Sur son propre ordinateur, oui, dès aujourd'hui, sous Linux, macOS et Windows. Sous Windows, il faut parfois ajouter un paquet (`tzdata`), et Rewind donne la commande. Sur un serveur (NAS, VPS, machine du salon) consulté depuis un autre appareil, non : Rewind n'écoute que sur la machine elle-même et n'a ni comptes ni mot de passe. Un tunnel SSH contourne cette limite sans rien changer au code.

Le guide d'installation destiné à un assistant (LLM) est dans [`AGENTS.md`](../AGENTS.md).

---

## 1. Ce qui a été vérifié

Vérifié sur une copie fraîche du dépôt, Debian 13 :

| Essai | Résultat |
|---|---|
| Tests (`python3 -m unittest discover -s tests`) en Python 3.9 et 3.15 | 112 tests passent sur les deux |
| Démo complète : `demo/generer.py`, `import`, `check`, `serve` | fonctionne, aucune dépendance à installer |
| Base de fuseaux horaires absente (cas d'un Windows nu) | arrêt propre, avec la commande à lancer : `python -m pip install tzdata` (en 1.0.0 : plantage `ZoneInfoNotFoundError`) |
| Sortie écrite dans un encodage `cp1252` (cas d'un Windows dont la sortie est redirigée) | fonctionne : la sortie passe en UTF-8 au démarrage (en 1.0.0 : plantage `UnicodeEncodeError`) |
| Requête de lecture avec un autre nom d'hôte (`Host: rewind.exemple.org`) | refusée (403) ; en 1.0.0, acceptée (200) |
| Requête d'écriture avec un autre nom d'hôte | refusée (403 « refusé ») |

Non vérifié : aucune machine Windows ou macOS réelle n'a servi aux essais. Les deux cas Windows sont reproduits en simulant leur cause sous Linux.

---

## 2. Trois façons d'héberger

### 2.1 Sur son ordinateur : prêt

Ce qui marche déjà :

- **Rien à installer** hors Python 3.9 ou plus récent. Pas de `pip`, pas de `npm`, pas de base de données à lancer.
- **Une commande** : `python3 -m rewind serve`, puis l'onglet **＋ Ajouter** explique quel export demander et accepte le fichier tel quel.
- **Une démo en données fictives**, pour voir le résultat avant de demander ses exports.
- **Les données personnelles sont hors de git** (`.gitignore`), donc `git pull` ne les touche pas.

Ce qui manque :

| Manque | Conséquence | Taille |
|---|---|---|
| **Le dépôt est privé et sans licence** | personne d'autre ne peut le télécharger, ni le réutiliser légalement | décision (MIT proposé dans la feuille de route) |
| **Windows : un paquet à ajouter** | Windows n'a pas de base de fuseaux : Rewind s'arrête et donne la commande `python -m pip install tzdata` | aucun : c'est la seule dépendance, et elle n'est utile que là |
| **Pas de prérequis par système dans le README** | `python3` n'existe pas sous Windows (`python` ou `py`) ; rien ne dit comment installer Python | petit (couvert par `AGENTS.md`) |
| **Pas de commande `rewind`** | il faut être dans le dossier du dépôt | moyen : `pyproject.toml` (prévu en 1.0.0) |
| **Pas de sauvegarde ni de restauration documentées** | les données sont réparties entre `data/`, `exports/` et quatre fichiers JSON à la racine | petit : une page, ou une commande `sauvegarder` |
| **`git clean -fdx` efface tout** | les données vivent dans le dossier du code | réglé par le dossier de données séparé (§ 2.2) |
| **`ajouter` déplace le fichier d'origine** | un export donné en ligne de commande quitte `Téléchargements` ; le README dit seulement que les originaux ne sont pas modifiés | petit : le dire, ou copier par défaut |
| **Pas de numéro de version ni de journal des changements** | impossible de savoir quelle version tourne | petit |

### 2.2 Sur un serveur à soi, consulté depuis un autre appareil : pas prévu

Rewind est conçu pour refuser ce cas :

- **L'adresse d'écoute est fixe** : `127.0.0.1`, écrite en dur dans `serve()`. Il n'y a pas d'option `--host`.
- **Les écritures exigent l'hôte `127.0.0.1` ou `localhost`** (`_local()`). Derrière un proxy (Caddy, nginx, `tailscale serve`), l'interface s'affiche mais l'ajout de fichiers, les abonnements et « Qui regarde ? » répondent 403.
- **Aucune authentification, aucun chiffrement** (HTTP simple). Ouvrir le port reviendrait à publier son historique.
- **Tout est rangé dans le dossier du code.** `config.json` accepte des chemins absolus pour la base, les exports et les fichiers personnels, mais `data/depot` (fichiers en cours de dépôt) et `data/top10` restent dans le dépôt. Un conteneur ou une installation en lecture seule sont donc malcommodes.
- **Rien pour tourner en service** : ni unité systemd, ni `Dockerfile`, ni point de contrôle de santé.

**Ce qui marche aujourd'hui sans toucher au code : le tunnel SSH.** Rewind tourne sur le serveur, et le navigateur de l'ordinateur y accède comme s'il était local :

```bash
ssh -L 8765:127.0.0.1:8765 utilisateur@serveur    # puis http://127.0.0.1:8765 sur l'ordinateur
```

L'hôte reste `127.0.0.1`, donc tout fonctionne, dépôt de fichiers compris, et SSH fournit l'authentification et le chiffrement.

Pour un vrai mode serveur, il faudrait, dans cet ordre :

1. Une option `--host` et une liste d'hôtes autorisés dans `config.json`, appliquée aux lectures comme aux écritures.
2. Un mot de passe ou un jeton, **obligatoire dès que l'écoute n'est plus locale** (refus de démarrer sinon).
3. Un dossier de données unique et séparé du code (`--donnees` ou variable `REWIND_HOME`).
4. Un exemple d'unité systemd, puis un `Dockerfile` avec un volume pour ce dossier.
5. Une page « sauvegarder, restaurer, mettre à jour ».

Le HTTPS peut rester à la charge d'un proxy ou de Tailscale.

### 2.3 Hébergement public ou à plusieurs : hors périmètre

Une instance qui servirait plusieurs personnes demanderait des comptes, une base par personne, des données chiffrées au repos et un responsable de traitement. C'est l'inverse de la promesse du projet (« 100 % locale, aucun service externe »). Recommandation : ne pas l'ouvrir. Le partage au sein d'un foyer est déjà couvert par « Qui regarde ? ».

---

## 3. Ce qui est déjà bon pour l'auto-hébergement

- **Aucune requête sortante**, sauf le téléchargement du Top 10 (`top10 --telecharger` ou le bouton de la vue Top 10 : un fichier public Netflix, sur demande). Un serveur sans accès Internet convient.
- **Pas de navigateur lancé sur un serveur** : `serve` n'ouvre la page qu'avec un écran (Windows, macOS, Linux avec affichage) et jamais en session SSH ; `--sans-navigateur` le garantit dans un service.
- **Imports sûrs** : contenu des zips traité comme de la donnée, pas de chemin absolu ni de `..` extrait, taille limitée à 4 Gio.
- **Import rejouable** : redonner le même fichier ne crée pas de doublon, et une mise à jour du code relit seule les fichiers dont le lecteur a changé.
- **Léger** : SQLite, un seul processus, environ une seconde de chargement par vue sur la démo (12 Mo de base).
- **Contrôle intégré** : `python3 -m rewind check` vérifie qu'aucun montant ne sort par l'API.

Corrigé depuis la 1.0.0 (PR #9) : la sortie des commandes en UTF-8 sous Windows, le message sur les fuseaux, et le refus des lectures sous un autre nom d'hôte, qui fermait une fuite possible par « DNS rebinding ».

À prévoir côté disque : les exports sont conservés, les zips extraits **et** gardés dans `99_A-supprimer-doublons/`. Compter deux à trois fois la taille des exports reçus.

---

## 4. Ordre proposé

| Priorité | Chantier | Pourquoi maintenant |
|---|---|---|
| 1 | Licence, puis dépôt public | condition pour que quelqu'un d'autre l'installe |
| 2 | Dossier de données séparé, `pyproject.toml` et commande `rewind` | simplifie l'installation, la sauvegarde et la mise à jour |
| 2 | Sauvegarde et restauration documentées | les données mettent jusqu'à 30 jours à se redemander |
| 3 | Mode serveur : `--host`, hôtes autorisés, mot de passe obligatoire | seulement si le besoin se confirme ; le tunnel SSH suffit d'ici là |
| 3 | systemd, Docker | après le dossier de données séparé |

Les deux chantiers de priorité 1 de la 1.0.0 qui touchaient au code (contrôle d'hôte sur les lectures, Windows) sont faits. Reste la licence, qui est une décision.
