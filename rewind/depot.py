"""Dépôt d'exports depuis l'interface locale (onglet « Ajouter »).

Le navigateur envoie chaque fichier au serveur local (127.0.0.1) ; rien ne sort de la machine.
1. `stage`  : le fichier est écrit dans data/depot/<lot>/ sous son nom d'origine, puis reconnu d'après son contenu.
2. `ingest` : les fichiers reconnus du lot sont rangés (`ajouter`) puis importés (`import_all`).
Un fichier non reconnu, ou déjà importé, est retiré de la zone de dépôt : il n'est ni rangé ni importé.
Le contenu des fichiers est traité comme de la donnée : seuls des noms et des en-têtes sont inspectés ici.
"""
from __future__ import annotations

from .i18n import tr, is_en

import hashlib
import re
import shutil
import threading
import unicodedata
import zipfile
from pathlib import Path

from . import importers
from .ajouter import DEST, MARKERS, _zip_kind, ajouter
from .db import connect
from .model import IMPORT_TO_SOURCE
from .store import import_all
from .util import sha256_file

MAX_BYTES = 4 * 1024 ** 3          # 4 Gio par fichier : un Takeout YouTube avec vidéos peut être gros
EXTS = (".zip", ".csv", ".json")
_lock = threading.Lock()

# Catalogue affiché par l'interface. `kinds` : types d'import (importers.detect) rattachés à la carte.
PROVIDERS = [
    {"key": "spotify", "label": "Spotify", "what": "Musique & podcasts", "kinds": ["spotify"],
     "drop": "le zip reçu par e-mail, ou les fichiers Streaming_History_Audio_*.json",
     "expects": ["my_spotify_data.zip (historique étendu)", "Streaming_History_Audio_*.json"],
     "url": "https://www.spotify.com/account/privacy/", "delay": "jusqu'à 30 jours",
     "how": ["Compte › Confidentialité › « Télécharger vos données »",
             "Cocher « Historique de streaming étendu » (pas seulement « Données du compte »)",
             "Confirmer par e-mail, puis télécharger le zip quand il arrive"],
     "note": "L'export standard (1 an, sans heure précise) n'est pas lu : il faut l'historique étendu."},
    {"key": "netflix", "label": "Netflix", "what": "Séries & films", "kinds": ["netflix_full", "netflix_simple"],
     "drop": "le zip de l'export complet, ou le CSV « Activité de visionnage »",
     "expects": ["netflix-report.zip (export complet, avec durées)", "ViewingActivity.csv", "NetflixViewingHistory.csv (titre + date)"],
     "url": "https://www.netflix.com/account/getmyinfo", "delay": "jusqu'à 30 jours (complet) · immédiat (CSV simple)",
     "how": ["Export complet : Compte › Sécurité › « Télécharger vos informations personnelles »",
             "Version rapide : Profil › Activité de visionnage › « Télécharger tout » (titre + date seulement)"],
     "note": "Les deux se complètent : le complet fait foi sur sa période, le simple prolonge après. "
             "Compte partagé : tous les profils sont importés et gardés sur cette machine ; l'écran « Qui regarde ? » sert ensuite à dire lesquels sont les tiens."},
    {"key": "youtube", "label": "YouTube", "what": "Vidéos", "kinds": ["youtube"],
     "drop": "le zip Google Takeout, ou le fichier watch-history.json",
     "expects": ["takeout-*.zip", "watch-history.json"],
     "url": "https://takeout.google.com", "delay": "souvent le jour même",
     "how": ["Tout désélectionner, puis cocher « YouTube et YouTube Music »",
             "« Plusieurs formats » › Historique : choisir JSON (et non HTML)",
             "Créer l'export, puis télécharger le zip"],
     "note": "L'historique YouTube est souvent clairsemé : Rewind l'affiche sans en tirer de tendance."},
    {"key": "tiktok", "label": "TikTok", "what": "Vidéos courtes", "kinds": ["tiktok"],
     "drop": "le zip reçu dans l'application, ou user_data_tiktok.json",
     "expects": ["TikTok_Data_*.zip", "user_data_tiktok.json"],
     "url": None, "delay": "quelques jours, fichier disponible 4 jours",
     "how": ["Dans l'application : Profil › ☰ › Paramètres et confidentialité › Compte",
             "« Télécharger tes données » › format JSON › Demander les données",
             "Revenir dans le même écran pour télécharger le zip"],
     "note": "Seuls les horodatages des vidéos vues sont gardés : ni lien, ni identifiant."},
    {"key": "uber", "label": "Uber", "what": "Trajets & Uber Eats", "kinds": ["uber"],
     "drop": "le zip « Uber Data », tel quel",
     "expects": ["Uber Data*.zip"],
     "url": "https://myprivacy.uber.com/privacy/exploreyourdata/download", "delay": "non précisé (e-mail quand c'est prêt)",
     "how": ["Centre de confidentialité › « Télécharger vos données »", "Télécharger le zip reçu par e-mail"],
     "note": "Le zip est lu sans être extrait. Adresses, coordonnées et appareils ne sont pas lus."},
    {"key": "amazon", "label": "Amazon", "what": "Prime Video & commandes", "kinds": ["amazon", "prime_video", "amazon_orders"],
     "drop": "les zips reçus d'Amazon, tels quels (ou les fichiers CSV qu'ils contiennent)",
     "expects": ["Prime Video : PrimeVideo.ViewingHistory.csv ou « Viewing History.csv »", "Commandes : Retail.OrderHistory.*.csv ou « Order History.csv »"],
     "url": "https://www.amazon.fr/hz/privacy-central/data-requests/preview.html", "delay": "quelques jours, 30 jours au plus",
     "how": ["Compte › « Demander mes données » (le lien ci-dessous y mène, après connexion)",
             "Choisir « Prime Video » et « Vos commandes », ou « Demander toutes vos données »",
             "Confirmer avec le lien reçu par e-mail",
             "Quand Amazon prévient que c'est prêt, télécharger les zips et les déposer ici"],
     "note": "Rewind lit les visionnages Prime Video (titre, heure, durée) et les commandes (article, date). "
             "Adresses, appareils, moyens de paiement et recherches ne sont pas lus. Les prix servent au calcul local et ne sont jamais affichés."},
    {"key": "bankin", "label": "Bankin'", "what": "Dépenses", "kinds": ["bankin"],
     "drop": "le zip reçu par e-mail, ou le fichier export_banks_*.csv",
     "expects": ["export_banks_DEBUT_FIN.zip", "export_banks_DEBUT_FIN.csv"],
     "url": None, "delay": "quelques minutes (e-mail)",
     "how": ["Dans l'application Bankin' : Profil › « Exporter mes données »",
             "Choisir la période la plus longue possible", "Télécharger le zip reçu par e-mail"],
     "note": "Les montants servent au calcul local et ne sont jamais affichés. Le fichier .xls est ignoré."},
]
for _p in PROVIDERS:      # où se fait la demande : sur le site du service (cas général) ou dans son application mobile
    _p["where"] = "web" if _p["url"] else "app"
KIND_TO_PROVIDER = {k: p["key"] for p in PROVIDERS for k in p["kinds"]}
LABEL = {p["key"]: p["label"] for p in PROVIDERS}

# Fichiers qu'on reconnaît… pour expliquer pourquoi on ne les lit pas.
HINTS = [
    (re.compile(r"(^|/)StreamingHistory(_music)?_?\d*\.json$", re.I), "spotify",
     "C'est l'export Spotify standard (un an, sans heure précise). Redemande tes données en cochant « Historique de streaming étendu »."),
    (re.compile(r"(^|/)watch-history\.html$", re.I), "youtube",
     "L'historique YouTube est au format HTML. Refais l'export Takeout en choisissant JSON pour l'historique."),
    (re.compile(r"(^|/)(user_data(_tiktok)?\.txt|Watch History\.txt)$", re.I), "tiktok",
     "L'export TikTok est au format TXT. Redemande-le au format JSON."),
    (re.compile(r"(^|/)export_banks_[^/]*\.xlsx?$", re.I), "bankin",
     "Rewind lit le fichier .csv de l'export Bankin', pas le .xls : dépose le zip complet ou le .csv."),
    (re.compile(r"(^|/)Takeout/", re.I), "youtube",
     "Ce Takeout ne contient pas d'historique YouTube au format JSON (watch-history.json)."),
    (re.compile(r"(^|/)(Retail|Digital|PrimeVideo|Kindle|Audible|Advertising|Alexa|Search-Data)[.\w -]*/", re.I), "amazon",
     "Ce zip Amazon ne contient ni l'historique Prime Video ni les commandes : ce sont les seules catégories que Rewind lit."),
]


def safe_name(name: str) -> str:
    """Nom d'origine conservé (il sert à la reconnaissance), sans chemin ni caractère de contrôle."""
    name = unicodedata.normalize("NFC", name or "").replace("\\", "/").split("/")[-1]
    name = "".join(c for c in name if c.isprintable() and c not in '<>:"|?*').strip().lstrip(".")
    return name[:180]


def _hint(names):
    for rx, prov, msg in HINTS:
        if any(rx.search(n) for n in names):
            return prov, msg
    return None, None


def _known(cfg) -> set:
    con = connect(Path(cfg["_root"]) / cfg.get("db", "data/rewind.db"))
    try:
        return {r[0] for r in con.execute("SELECT sha256 FROM imports")}
    finally:
        con.close()


def _zip_member_hashes(path, kind):
    """Empreintes des fichiers d'un zip qui seront importés après extraction (pour repérer un export déjà importé)."""
    rx = dict(MARKERS)[kind]
    out = []
    with zipfile.ZipFile(path) as z:
        for m in z.infolist():
            if m.is_dir() or not rx.search(m.filename):
                continue
            hsh = hashlib.sha256()
            with z.open(m) as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    hsh.update(chunk)
            out.append(hsh.hexdigest())
    return out


def _drop(target: Path):
    """Retire un fichier de la zone de dépôt, et son lot s'il est vide."""
    target.unlink(missing_ok=True)
    try:
        target.parent.rmdir()
    except OSError:
        pass


def lot_dir(cfg, lot: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]{6,32}", lot or ""):
        raise ValueError(tr("identifiant de dépôt invalide", "invalid upload ID"))
    return Path(cfg["_root"]) / "data" / "depot" / lot


def stage(cfg, lot: str, name: str, stream, length: int, chosen=None) -> dict:
    """Écrit le fichier reçu dans la zone de dépôt et dit ce que c'est. Ne range et n'importe rien."""
    name = safe_name(name)
    if not name or Path(name).suffix.lower() not in EXTS:
        return {"file": name or "?", "status": "refusé", "message": "Formats acceptés : .zip, .csv ou .json."}
    if length <= 0 or length > MAX_BYTES:
        return {"file": name, "status": "refusé", "message": "Fichier vide ou trop volumineux (4 Gio au plus)."}
    d = lot_dir(cfg, lot)
    d.mkdir(parents=True, exist_ok=True)
    target = d / name
    left = length
    with open(target, "wb") as out:
        while left > 0:
            chunk = stream.read(min(1 << 20, left))
            if not chunk:
                break
            out.write(chunk)
            left -= len(chunk)
    if left:
        _drop(target)
        return {"file": name, "status": "refusé", "message": "Envoi interrompu : réessaie."}

    kind, names = None, [name]
    try:
        if target.suffix.lower() == ".zip":
            kind, names, _ = _zip_kind(target)
        else:
            kind = importers.detect(target)
    except (zipfile.BadZipFile, OSError):
        _drop(target)
        return {"file": name, "status": "refusé", "message": "Ce zip est illisible (téléchargement incomplet ?)."}
    if kind not in DEST:
        _drop(target)
        prov, msg = _hint(names)
        return {"file": name, "status": "non reconnu", "provider": prov,
                "message": msg or "Rewind ne reconnaît pas ce fichier. Vérifie qu'il s'agit bien de l'export d'origine, non modifié."}
    prov = KIND_TO_PROVIDER[kind]
    known = _known(cfg)
    hashes = _zip_member_hashes(target, kind) if target.suffix.lower() == ".zip" and kind != "uber" else [sha256_file(target)]
    if hashes and all(x in known for x in hashes):
        _drop(target)
        return {"file": name, "status": "déjà importé", "provider": prov, "kind": kind,
                "message": "Cet export est déjà dans Rewind (même empreinte) : rien à faire."}
    res = {"file": name, "status": "prêt", "provider": prov, "kind": kind, "message": tr(f"Reconnu : {LABEL[prov]}.", f"Recognised: {LABEL[prov]}.")}
    if chosen and chosen != prov:
        res["message"] = tr(f"Reconnu comme {LABEL[prov]} (et non {LABEL.get(chosen, chosen)}) : il sera rangé avec {LABEL[prov]}.", f"Recognised as {LABEL[prov]} (not {LABEL.get(chosen, chosen)}): it will be stored with {LABEL[prov]}.")
    return res


def ingest(cfg, lot: str) -> dict:
    """Range puis importe les fichiers en attente du lot. Renvoie un compte rendu sans aucun montant."""
    d = lot_dir(cfg, lot)
    files = sorted(p for p in d.iterdir() if p.is_file()) if d.is_dir() else []
    out = []
    with _lock:
        if files:
            staged = {p.name: p for p in files}
            done = ajouter(cfg, files, log=lambda *a: None)
            dest_of = {f.name: (kind, dest) for f, kind, dest in done}
            report = import_all(cfg, log=lambda *a: None)
            root = Path(cfg["data_root"])
            for name in staged:
                if name not in dest_of:
                    out.append({"file": name, "status": "non reconnu", "message": "Laissé de côté."})
                    continue
                kind, dest = dest_of[name]
                rows = [r for r in report if r.get("status") == "importé" and KIND_TO_PROVIDER.get(r["source"]) == KIND_TO_PROVIDER[kind]]
                item = {"file": name, "provider": KIND_TO_PROVIDER[kind], "kind": kind, "status": "importé" if rows else "rangé",
                        "stored": str(dest.relative_to(root)) if root in dest.parents else dest.name,
                        "rows": sum(r["lignes"] for r in rows), "new": sum(r["nouveaux"] for r in rows) if kind != "bankin" else None,
                        "coverage": [min((r["couverture"].split(" → ")[0] for r in rows), default=None),
                                     max((r["couverture"].split(" → ")[1] for r in rows), default=None)]}
                out.append(item)
        shutil.rmtree(d, ignore_errors=True)
    return {"files": out}


def catalogue(model) -> dict:
    """Fournisseurs + ce que Rewind a déjà pour chacun."""
    provs = []
    for p in PROVIDERS:
        imps = [i for i in model.imports if i["source"] in p["kinds"]]
        cov = [c for s in sorted({IMPORT_TO_SOURCE.get(k, k) for k in p["kinds"]}) for c in model.cov.get(s, [])]
        provs.append({**p, "have": {
            "n_files": len(imps),
            "last_export": max((i.get("export_date") or i["cov_end"] or "" for i in imps), default=None) or None,
            "start": min((c[0] for c in cov), default=None), "end": max((c[1] for c in cov), default=None)}})
    return {"providers": provs, "max_bytes": MAX_BYTES, "exts": list(EXTS)}
