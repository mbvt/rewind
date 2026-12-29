"""Petits utilitaires : dates, fuseaux, empreintes. Aucune dépendance externe."""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None


def tz(name: str):
    return ZoneInfo(name) if ZoneInfo else dt.timezone.utc


def tz_problem(name: str):
    """None si le fuseau est utilisable, sinon un message qui dit quoi faire. Windows n'a pas de base de fuseaux :
    sans le paquet tzdata, tout import s'arrêterait sur une erreur peu lisible (ZoneInfoNotFoundError)."""
    if ZoneInfo is None:
        return None
    try:
        ZoneInfo(name)
        return None
    except Exception:       # ZoneInfoNotFoundError, ou nom mal formé (ValueError)
        pass
    try:
        ZoneInfo("Europe/Paris")
    except Exception:
        return ("Aucune base de fuseaux horaires sur cette machine (cas habituel sous Windows).\n"
                "Installe le paquet officiel, puis relance :  python -m pip install tzdata")
    return f"Fuseau horaire inconnu : « {name} » (réglage timezone de config.json). Exemple valide : Europe/Paris."


def utf8_output():
    """Les commandes affichent « → », « · »… Sous Windows, une sortie redirigée (fichier, tube, assistant) prend
    l'encodage du système (cp1252) et l'affichage plante. On écrit alors en UTF-8."""
    import sys
    for s in (sys.stdout, sys.stderr):
        enc = (getattr(s, "encoding", None) or "").lower().replace("-", "")
        if enc != "utf8" and hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def uid(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:20]


def utc_to_local(ts_utc: dt.datetime, tzname: str) -> dt.datetime:
    """ts_utc : naïf (considéré UTC) ou avec fuseau. Retourne un datetime local naïf."""
    if ts_utc.tzinfo is None:
        ts_utc = ts_utc.replace(tzinfo=dt.timezone.utc)
    return ts_utc.astimezone(tz(tzname)).replace(tzinfo=None)


def parse_iso_utc(s: str) -> dt.datetime:
    s = s.strip().replace("Z", "+00:00")
    d = dt.datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def parse_local(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.strip().replace("T", " ")[:19])


def date_in_name(name: str):
    """Premier AAAA-MM-JJ ou AAAAMMJJ trouvé dans un nom de fichier."""
    m = re.search(r"(20\d\d)[-_]?(\d\d)[-_]?(\d\d)", name)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def iso(d) -> str:
    return d.isoformat() if d else None


def month_of(d: str) -> str:
    return d[:7]


def days_in_month(ym: str) -> int:
    y, m = int(ym[:4]), int(ym[5:7])
    nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
    return (nxt - dt.date(y, m, 1)).days


def prev_month_same_day(date: str):
    """Même jour du mois précédent, ou None si ce jour n'existe pas (ex. 31 mars → 31 février)."""
    d = dt.date.fromisoformat(date)
    y, m = (d.year, d.month - 1) if d.month > 1 else (d.year - 1, 12)
    try:
        return dt.date(y, m, d.day).isoformat()
    except ValueError:
        return None
