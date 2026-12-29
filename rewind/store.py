"""Import idempotent : un même fichier (empreinte SHA-256) n'est importé qu'une fois ; les événements
se dédoublonnent par identifiant stable ; les opérations bancaires par clé + nombre d'occurrences."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from . import importers
from .db import connect
from .util import sha256_file

ROOT = Path(__file__).resolve().parent.parent
# dossiers où `ajouter` range les exports (voir ajouter.DEST)
DEFAULT_SCAN = ["05_Banque", "01_Video-et-musique", "04_Uber", "02_Google/*_takeout-youtube", "06_Amazon"]


def load_cfg(path=None) -> dict:
    p = Path(path) if path else ROOT / "config.json"
    # Première utilisation : pas de config.json → réglages par défaut, exports rangés dans Rewind/exports/.
    cfg = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    cfg.setdefault("timezone", "Europe/Paris")
    cfg.setdefault("data_root", "exports")
    cfg.setdefault("scan", list(DEFAULT_SCAN))
    cfg.setdefault("inbox", "A-importer")
    cfg.setdefault("db", "data/rewind.db")
    cfg.setdefault("netflix_profiles", [])
    cfg.setdefault("bank", {})
    cfg["_root"] = str(ROOT)
    cfg["data_root"] = str((ROOT / cfg["data_root"]).resolve())     # un chemin relatif part du dossier Rewind
    return cfg


def _export_date(path, cov):
    """Date de l'export : date AAAA-MM-JJ dans le nom du fichier ou de ses dossiers parents (convention de rangement),
    sinon date du fichier ; jamais avant la dernière donnée qu'il contient (certains zips ont des dates fantaisistes)."""
    for p in (path, path.parent, path.parent.parent):
        m = re.match(r"(\d{4}-\d{2}-\d{2})_", p.name)
        if m:
            d = m.group(1)
            break
    else:
        d = dt.date.fromtimestamp(path.stat().st_mtime).isoformat()
    return max(d, cov[1]) if cov and cov[1] else d


def scan_paths(cfg):
    root = Path(cfg.get("data_root", "."))
    paths = []
    for p in cfg.get("scan", []):
        paths += sorted(root.glob(p)) if any(c in p for c in "*?[") else [root / p]   # ex. 02_Google/*_takeout-youtube
    if root / "06_Amazon" not in paths:           # dossier ajouté après coup : une configuration plus ancienne ne le liste pas
        paths.append(root / "06_Amazon")
    paths.append(Path(cfg["_root"]) / cfg.get("inbox", "A-importer"))
    return paths


def import_all(cfg, paths=None, log=print):
    con = connect(Path(cfg["_root"]) / cfg.get("db", "data/rewind.db"))
    report = []
    for path, source in importers.scan(paths or scan_paths(cfg)):
        sha = sha256_file(path)
        version = importers.reader_version(source)
        old = con.execute("SELECT id, reader FROM imports WHERE sha256=?", (sha,)).fetchone()
        if old and (old["reader"] or 1) >= version:
            report.append({"file": path.name, "source": source, "status": "déjà importé (même empreinte)"})
            continue
        res = importers.load(path, source, cfg)
        cov = res["cov"] or (None, None)
        if old:
            # relu par une version plus récente du lecteur : même import, mêmes identifiants d'événements
            iid = old["id"]
            con.execute("UPDATE imports SET reader=?, n_rows=?, note=?, cov_start=?, cov_end=?, certainty=? WHERE id=?",
                        (version, len(res["events"]) + len(res["bank"]), res["note"], cov[0], cov[1], res["certainty"], iid))
            export_date = con.execute("SELECT export_date FROM imports WHERE id=?", (iid,)).fetchone()[0]
        else:
            export_date = res.get("export_date") or _export_date(path, cov)
            # lot d'export : les fichiers d'un même export (ex. Spotify en plusieurs JSON) se complètent au lieu de se remplacer
            batch = f"{source}|{path if path.suffix.lower() == '.zip' else path.parent}|{export_date}"
            cur = con.execute(
                "INSERT INTO imports(source,path,sha256,size,imported_at,cov_start,cov_end,certainty,n_rows,note,export_date,batch,reader)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (source, str(path), sha, path.stat().st_size, dt.datetime.now().isoformat(timespec="seconds"),
                 cov[0], cov[1], res["certainty"], len(res["events"]) + len(res["bank"]), res["note"], export_date, batch, version))
            iid = cur.lastrowid
        if old and res["bank"]:
            con.execute("DELETE FROM bank_raw WHERE import_id=?", (iid,))
        new = dup = 0
        for o in res["bank"]:
            con.execute("INSERT INTO bank_raw VALUES(?,?,?,?,?,?,?,?,?)",
                        (iid, o["key"], o["occ"], o["date"], o["description"], o["account"], o["amount"],
                         o["category"], o["subcategory"]))
        for e in res["events"]:
            meta = json.dumps(e["meta"], ensure_ascii=False)
            c = con.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            (e["uid"], iid, e["source"], e["kind"], e["date"], e["start"], e["end"],
                             e["precision"], e["title"], e["subtitle"], meta))
            new += c.rowcount
            dup += 1 - c.rowcount
            if old and not c.rowcount:               # relecture : l'événement existe, ses métadonnées sont complétées
                con.execute("UPDATE events SET meta=? WHERE uid=?", (meta, e["uid"]))
            con.execute("INSERT OR IGNORE INTO event_imports VALUES(?,?)", (e["uid"], iid))
        for u, a in res["private"].items():
            con.execute("INSERT OR IGNORE INTO event_private VALUES(?,?)", (u, a))
        con.commit()
        report.append({"file": path.name, "source": source, "status": "relu (lecteur mis à jour)" if old else "importé", "export_du": export_date, "lignes": len(res["events"]) + len(res["bank"]),
                       "nouveaux": new, "doublons_ignorés": dup, "couverture": f"{cov[0]} → {cov[1]}",
                       "certitude": res["certainty"], "note": res["note"]})
    con.close()
    return report
