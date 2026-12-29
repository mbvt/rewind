"""Détection et lecture des exports. Les fichiers originaux ne sont JAMAIS modifiés (lecture seule).

Chaque importeur renvoie un dict :
  source      type d'import (bankin, netflix_full, netflix_simple, spotify, uber, tiktok, youtube, prime_video, amazon_orders)
  events      événements non bancaires (dict prêts pour la table events)
  bank        opérations bancaires brutes (montants : calcul local uniquement)
  private     {uid_événement: montant} pour le rapprochement Bankin' ↔ Uber (jamais exposé)
  cov         (date_début, date_fin) couverture déclarée de l'export
  certainty   'certaine' | 'incertaine'
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path

from . import sources

SKIP_DIRS = {"node_modules", ".git", ".thumbnails", ".waveform-cache", ".hyperframes", ".media", "renders", "snapshots", "images", "Semantic Location History"}


def _head(path: Path, n=300) -> str:
    with open(path, "rb") as f:
        return f.read(n).decode("utf-8-sig", errors="replace")


def _columns(path: Path) -> set:
    """Noms de colonnes d'un CSV (Amazon met parfois ses en-têtes entre guillemets, dans un ordre qui change)."""
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        try:
            return {c.strip().strip('"').strip() for c in next(csv.reader([f.readline(20000)]), [])}
        except csv.Error:
            return set()


# Version de chaque lecteur. Quand elle augmente, un fichier déjà importé par une version plus ancienne est relu une fois
# (mêmes identifiants : rien n'est dupliqué, les métadonnées sont mises à jour, les lignes jusque-là écartées s'ajoutent).
#   netflix_full 2 : tous les profils sont gardés, avec profil et appareil
#   spotify 2, prime_video 2 : appareil de chaque écoute ou visionnage
READER_VERSION = {"netflix_full": 2, "spotify": 2, "prime_video": 2}


def reader_version(source: str) -> int:
    return READER_VERSION.get(source, 1)


def detect(path: Path):
    """Retourne le type d'import reconnu, ou None."""
    name = path.name
    suf = path.suffix.lower()
    try:
        if suf == ".csv":
            h = _head(path)
            if h.startswith("Date;Description;Compte;Montant"):
                return "bankin"
            if h.startswith("Profile Name,Start Time,Duration"):
                return "netflix_full"
            if re.match(r'^"?Title"?,"?Date"?\s', h):
                return "netflix_simple"
            cols = _columns(path)
            if "Title" in cols and ("Playback Hour" in cols or {"Playback Start Datetime (UTC)", "Seconds Viewed"} <= cols):
                return "prime_video"
            if {"Order ID", "Order Date", "Product Name"} <= cols and cols & {"Total Owed", "Total Amount"}:
                return "amazon_orders"
        elif suf == ".json":
            if name.startswith("Streaming_History_Audio_"):
                return "spotify"
            if name == "watch-history.json":
                return "youtube"
            if name == "user_data_tiktok.json":
                return "tiktok"
        elif suf == ".zip":
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
            if any(n.startswith("Uber Data/") for n in names):
                return "uber"
    except (OSError, zipfile.BadZipFile):
        return None
    return None


def scan(paths):
    """Parcourt dossiers/fichiers et renvoie [(chemin, type)] pour les fichiers reconnus."""
    found = []
    for p in paths:
        p = Path(p)
        if p.is_file():
            t = detect(p)
            if t:
                found.append((p, t))
            continue
        if not p.is_dir():
            continue
        for root, dirs, files in __import__("os").walk(p):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in sorted(files):
                fp = Path(root) / f
                t = detect(fp)
                if t:
                    found.append((fp, t))
    return found


def load(path: Path, source: str, cfg: dict):
    fn = {
        "bankin": sources.bankin,
        "netflix_full": sources.netflix_full,
        "netflix_simple": sources.netflix_simple,
        "spotify": sources.spotify,
        "uber": sources.uber,
        "tiktok": sources.tiktok,
        "youtube": sources.youtube,
        "prime_video": sources.prime_video,
        "amazon_orders": sources.amazon_orders,
    }[source]
    return fn(Path(path), cfg)
