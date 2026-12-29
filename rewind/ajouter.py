"""Ajout d'un nouvel export : reconnaissance du fournisseur, rangement dans le dossier des exports, journal.

Usage : python3 -m rewind ajouter [fichiers ou dossiers]
Sans argument : traite ce qui est déposé dans A-importer/ et à la racine du dossier des exports.

- Un zip est extrait dans un dossier daté (dates des fichiers du zip conservées), puis le zip d'origine est
  déplacé dans 99_A-supprimer-doublons/ (rien n'est supprimé). Exception : Uber, lu directement dans son zip.
- Chaque déplacement est noté dans _journal/ajouts.tsv.
- Les fichiers non reconnus restent où ils sont.
- Le contenu des zips est traité comme de la donnée : aucun chemin absolu ni « .. » n'est extrait.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

from . import importers
from .util import date_in_name

# fournisseur → (dossier de destination, modèle de nom)
DEST = {
    "bankin": ("05_Banque", "{d}_export_{a}_a_{b}"),
    "spotify": ("01_Video-et-musique/Spotify", "{d}_historique-etendu"),
    "netflix_full": ("01_Video-et-musique/Netflix", "{d}_export-complet"),
    "netflix_simple": ("01_Video-et-musique/Netflix", "{d}_historique-simple.csv"),
    "tiktok": ("01_Video-et-musique/TikTok", "{d}_export"),
    "youtube": ("02_Google", "{d}_takeout-youtube"),
    "uber": ("04_Uber", "{d}_uber-data.zip"),
    "amazon": ("06_Amazon", "{d}_export"),                 # un zip Amazon peut contenir visionnages ET commandes
    "prime_video": ("06_Amazon", "{d}_export"),
    "amazon_orders": ("06_Amazon", "{d}_export"),
}
AMAZON_FILES = (r"(^|/)(Digital\.)?PrimeVideo\.Viewing[Hh]istory[^/]*\.csv$"
                r"|(^|/)Your Prime Video Viewing Activity/Viewing History\.csv$"
                r"|(^|/)Retail\.OrderHistory[^/]*\.csv$"
                r"|(^|/)Your Amazon Orders/Order History\.csv$")
MARKERS = [  # reconnaissance du contenu d'un zip
    ("uber", re.compile(r"^Uber Data/")),
    ("bankin", re.compile(r"(^|/)export_banks_[^/]*\.csv$")),
    ("spotify", re.compile(r"(^|/)Streaming_History_Audio_[^/]*\.json$")),
    ("netflix_full", re.compile(r"(^|/)ViewingActivity\.csv$")),
    ("tiktok", re.compile(r"(^|/)user_data_tiktok\.json$")),
    ("youtube", re.compile(r"(^|/)watch-history\.json$")),
    ("amazon", re.compile(AMAZON_FILES)),
]


def _zip_kind(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        infos = z.infolist()
    for kind, rx in MARKERS:
        if any(rx.search(n) for n in names):
            stamp = max((i.date_time for i in infos if i.date_time[0] >= 2000), default=None)
            return kind, names, (dt.date(*stamp[:3]).isoformat() if stamp else None)
    return None, names, None


def _export_date(path, zip_stamp=None):
    d = date_in_name(path.name)
    if d and "export_banks_" in path.name:       # Bankin' : export_banks_DEBUT_FIN → la fin est la date d'export
        ds = re.findall(r"\d{4}-\d{2}-\d{2}", path.name)
        return ds[-1] if ds else d.isoformat()
    if zip_stamp:
        return zip_stamp
    return d.isoformat() if d else dt.date.fromtimestamp(path.stat().st_mtime).isoformat()


def _safe_extract(z, member, dest_dir):
    name = member.filename
    parts = [p for p in Path(name).parts if p not in ("", ".")]
    if not parts or name.startswith("/") or ".." in parts or member.is_dir():
        return None
    target = dest_dir.joinpath(*parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    with z.open(member) as src, open(target, "wb") as dst:
        shutil.copyfileobj(src, dst)
    if member.date_time[0] >= 2000:
        t = time.mktime(member.date_time + (0, 0, -1))
        os.utime(target, (t, t))
    return target


def _unique(p: Path) -> Path:
    if not p.exists():
        return p
    stem, suf = (p.stem, p.suffix) if p.suffix else (p.name, "")
    i = 2
    while (p.parent / f"{stem}_{i}{suf}").exists():
        i += 1
    return p.parent / f"{stem}_{i}{suf}"


def ajouter(cfg, paths=None, log=print):
    root = Path(cfg["data_root"])
    inbox = Path(cfg["_root"]) / cfg.get("inbox", "A-importer")
    trash = root / "99_A-supprimer-doublons"
    journal = root / "_journal" / "ajouts.tsv"
    cands = []
    for p in (paths or [inbox, root]):
        p = Path(p)
        if p.is_file():
            cands.append(p)
        elif p.is_dir():   # uniquement le premier niveau : on ne fouille pas les dossiers déjà rangés
            cands += sorted(x for x in p.iterdir() if x.is_file() and not x.name.startswith(".") and x.suffix.lower() in (".zip", ".csv", ".json"))
    done = []
    for f in cands:
        kind, names, stamp = (None, [], None)
        if f.suffix.lower() == ".zip":
            try:
                kind, names, stamp = _zip_kind(f)
            except zipfile.BadZipFile:
                kind = None
        else:
            kind = importers.detect(f)
        if kind not in DEST:
            log(f"  · {f.name} : non reconnu, laissé en place")
            continue
        d = _export_date(f, stamp)
        folder, pattern = DEST[kind]
        a = b = d
        if kind == "bankin":
            ds = re.findall(r"\d{4}-\d{2}-\d{2}", f.name)
            a, b = (ds[0], ds[-1]) if len(ds) >= 2 else (d, d)
        dest = root / folder / pattern.format(d=d, a=a, b=b)
        loose_into_folder = f.suffix.lower() != ".zip" and kind not in ("netflix_simple",)
        if not loose_into_folder:                 # un fichier isolé rejoint le dossier de son export (ex. JSON Spotify)
            dest = _unique(dest)
        moves = []
        if kind == "uber" or f.suffix.lower() != ".zip":
            # lu tel quel : un fichier isolé (CSV, JSON) ou le zip Uber
            if f.suffix.lower() == ".zip" or kind == "netflix_simple":
                target = dest
            else:
                dest.mkdir(parents=True, exist_ok=True)
                target = _unique(dest / f.name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(target))
            moves.append(("MV", f, target))
        else:
            dest.mkdir(parents=True, exist_ok=True)
            n = 0
            with zipfile.ZipFile(f) as z:
                safe = [m.filename for m in z.infolist() if not m.is_dir() and not m.filename.startswith("/")
                        and ".." not in Path(m.filename).parts]
                tops = {n.split("/", 1)[0] for n in safe}
                # un zip qui contient un seul dossier racine : on extrait son contenu directement dans le dossier daté
                strip = tops.pop() + "/" if len(tops) == 1 and all("/" in n for n in safe) else ""
                for m in z.infolist():
                    if strip and m.filename.startswith(strip):
                        m.filename = m.filename[len(strip):]
                    if _safe_extract(z, m, dest):
                        n += 1
            trash.mkdir(exist_ok=True)
            kept = _unique(trash / f"{d}_{kind}_zip-deja-extrait.zip")
            shutil.move(str(f), str(kept))
            moves += [("EXTRACT", f, dest), ("MV", f, kept)]
        journal.parent.mkdir(exist_ok=True)
        with open(journal, "a", encoding="utf-8") as j:
            for op, a_, b_ in moves:
                j.write(f"{dt.datetime.now().isoformat(timespec='seconds')}\t{op}\t{a_}\t{b_}\n")
        log(f"  · {f.name} : {kind}, exporté le {d} → {dest.relative_to(root)}")
        done.append((f, kind, dest))
    return done
