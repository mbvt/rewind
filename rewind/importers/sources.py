from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

from ..util import date_in_name, parse_iso_utc, parse_local, uid, utc_to_local

csv.field_size_limit(10 ** 9)


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").casefold().strip()


def _res(source, events=None, bank=None, private=None, cov=None, certainty="certaine", note=""):
    return {"source": source, "events": events or [], "bank": bank or [], "private": private or {},
            "cov": cov, "certainty": certainty, "note": note}


def _ev(source, kind, local_start, title, subtitle="", end=None, precision="minute", meta=None, key=None):
    """local_start : datetime local (précision minute) ou date (précision jour)."""
    if isinstance(local_start, dt.datetime):
        date = local_start.date().isoformat()
        start = local_start.isoformat(timespec="seconds")
    else:
        date, start = local_start.isoformat(), None
    return {"uid": uid(source, kind, key if key is not None else (start or date), title),
            "source": source, "kind": kind, "date": date, "start": start,
            "end": end.isoformat(timespec="seconds") if end else None,
            "precision": precision, "title": title, "subtitle": subtitle, "meta": meta or {}}


# ------------------------------------------------------------------ Bankin'
BANK_GRACE_DAYS = 7

def bankin(path: Path, cfg: dict):
    ops, seen = [], defaultdict(int)
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            d, m, y = r["Date"].split("/")
            date = f"{y}-{m}-{d}"
            amount = float(r["Montant"].replace(",", "."))
            key = uid(date, r["Description"], r["Compte"], f"{amount:.2f}")
            seen[key] += 1  # occurrence n° : deux achats identiques le même jour restent deux achats
            ops.append({"key": key, "occ": seen[key], "date": date, "description": r["Description"],
                        "account": r["Compte"], "amount": amount,
                        "category": r["Catégorie"], "subcategory": r["Sous-Catégorie"]})
    dates = sorted(o["date"] for o in ops)
    start, end = (dates[0], dates[-1]) if dates else (None, None)
    # Couverture : bornes du nom de fichier (export_banks_AAAA-MM-JJ_AAAA-MM-JJ), plafonnée à la date réelle de l'export.
    m = re.search(r"(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})", path.name)
    note = "couverture déduite des dates des opérations"
    if m:
        mtime = dt.date.fromtimestamp(path.stat().st_mtime).isoformat()
        last_op = end
        start, end = m.group(1), min(m.group(2), max(mtime, end or mtime))
        note = "couverture : bornes du nom de fichier, plafonnées à la date de l'export"
        # Une fin annoncée très au-delà de la dernière opération (synchro bancaire arrêtée ?) n'est pas une preuve
        # d'absence de dépenses : on ne garde que la dernière opération + BANK_GRACE_DAYS.
        if last_op:
            limit = (dt.date.fromisoformat(last_op) + dt.timedelta(days=BANK_GRACE_DAYS)).isoformat()
            if end > limit:
                end = limit
                note += f" ; fin ramenée à {end} (dernière opération le {last_op} + {BANK_GRACE_DAYS} jours)"
        first_op = dates[0] if dates else None
        if first_op and first_op > (dt.date.fromisoformat(start) + dt.timedelta(days=BANK_GRACE_DAYS)).isoformat():
            note += f" ; début ramené au {first_op} (aucune opération avant)"
            start = first_op
    res = _res("bankin", bank=ops, cov=(start, end), note=note)
    if m:   # date de l'export : borne de fin du nom, sans dépasser la date du fichier
        res["export_date"] = min(m.group(2), dt.date.fromtimestamp(path.stat().st_mtime).isoformat())
    return res


# ------------------------------------------------------------------ Netflix
def _hms(s: str) -> int:
    h, m, sec = (int(x) for x in s.split(":"))
    return h * 3600 + m * 60 + sec


def netflix_full(path: Path, cfg: dict):
    """Tous les profils sont importés, chaque visionnage avec son profil et son appareil : le choix des profils
    (netflix_profiles, puis les personnes) se fait au chargement, sans réimporter."""
    tzname = cfg["timezone"]
    events, dates, profiles = [], [], set()
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            start_utc = parse_iso_utc(r["Start Time"].replace(" ", "T"))
            dates.append(utc_to_local(start_utc, tzname).date().isoformat())
            if r["Supplemental Video Type"]:  # bandes-annonces, aperçus : pas du visionnage
                continue
            secs = _hms(r["Duration"])
            if secs < 60:
                continue
            s = utc_to_local(start_utc, tzname)
            e = s + dt.timedelta(seconds=secs)
            profile = (r["Profile Name"] or "").strip()
            profiles.add(profile)
            meta = {"duration_s": secs, "variant": "full", "profile": profile}
            if (r.get("Device Type") or "").strip():
                meta["device"] = r["Device Type"].strip()
            m = re.match(r"\s*([A-Za-z]{2})\b", r.get("Country") or "")   # « FR (France) » : sert au Top 10 du bon pays
            if m:
                meta["country"] = m.group(1).upper()
            events.append(_ev("netflix", "watch", s, r["Title"], "", end=e,
                              meta=meta, key=r["Start Time"] + r["Profile Name"]))
    cov = (min(dates), max(dates)) if dates else None
    return _res("netflix_full", events, cov=cov,
                note=f"{len(profiles)} profil(s) lu(s), tous gardés ; le choix des profils s'applique à l'affichage")


def netflix_simple(path: Path, cfg: dict):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            a, b, c = r["Date"].split("/")
            rows.append((r["Title"], int(a), int(b), int(c)))
    # M/J/AA ou J/M/AA ? On tranche sur les valeurs > 12 ; si ambigu, on refuse de deviner.
    if any(a > 12 for _, a, _, _ in rows):
        order = "dmy"
    elif any(b > 12 for _, _, b, _ in rows):
        order = "mdy"
    else:
        raise ValueError(f"{path.name}: format de date ambigu (aucune valeur > 12)")
    events, seen = [], defaultdict(int)
    for title, a, b, y in rows:
        day, month = (a, b) if order == "dmy" else (b, a)
        d = dt.date(2000 + y, month, day)
        seen[(title, d)] += 1
        events.append(_ev("netflix", "watch", d, title, "", precision="day",
                          meta={"variant": "simple"}, key=f"{d}#{seen[(title, d)]}"))
    ds = [e["date"] for e in events]
    return _res("netflix_simple", events, cov=(min(ds), max(ds)) if ds else None,
                note=f"date seule (ordre {order}), sans profil ni durée")


# ------------------------------------------------------------------ Amazon : Prime Video
_NA = {"", "not available", "not applicable", "n/a"}
_PV_SEASON = re.compile(r"^(?P<rest>.+?)\s+[-–—]\s+(?:season|saison|staffel|temporada|stagione|seizoen|series)\s+(?P<n>\d+)\b.*$", re.I)


def _cell(v):
    """Cellule d'un export Amazon : les textes y sont entourés de guillemets en trop, les vides s'écrivent « Not available »."""
    v = (v or "").strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        v = v[1:-1].strip()
    return "" if v.casefold() in _NA else v


def _amazon_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            yield {_cell(k): _cell(v) for k, v in r.items() if k is not None}


def _amazon_dt(s):
    """« 2024-03-24 00:47:45.651 », « 2024-03-24T00:47:45Z » ou « 03/24/2024 22:00:00 » (UTC) → datetime UTC, sinon None."""
    s = s.replace(" UTC", "").strip()
    m = re.fullmatch(r"(\d\d)/(\d\d)/(\d{4}) (\d\d):(\d\d):(\d\d)", s)
    try:
        if m:
            mo, d, y, hh, mi, ss = (int(x) for x in m.groups())
            return dt.datetime(y, mo, d, hh, mi, ss, tzinfo=dt.timezone.utc)
        return parse_iso_utc(s.replace(" ", "T", 1))
    except ValueError:
        return None


def _pv_titles(raws):
    """Titre Prime Video → titre façon Rewind. L'export écrit « Épisode-Série - Saison 2 » dans une seule colonne :
    quand un tiret peut couper à plusieurs endroits, on garde la série qui revient le plus souvent dans le fichier."""
    cands, count = {}, defaultdict(int)
    for raw in set(raws):
        m = _PV_SEASON.match(raw)
        if not m:
            continue
        rest, n = m.group("rest").strip(), int(m.group("n"))
        cuts = [i for i, c in enumerate(rest) if c == "-" and 0 < i < len(rest) - 1 and rest[i - 1] != " " and rest[i + 1] != " "]
        opts = [(rest[:i].strip(), rest[i + 1:].strip()) for i in cuts] + [("", rest)]
        cands[raw] = (n, opts)
        for _, serie in opts:
            count[(_nfc(serie), n)] += 1
    out = {}
    for raw, (n, opts) in cands.items():
        ep, serie = max(opts, key=lambda o: (bool(o[0]) and count[(_nfc(o[1]), n)], len(o[1])))
        if not ep and len(opts) > 1 and count[(_nfc(serie), n)] < 2:      # aucune série ne revient : première coupe
            ep, serie = opts[0]
        out[raw] = f"{serie}: Saison {n}" + (f": {ep}" if ep else "")
    return out


def prime_video(path: Path, cfg: dict):
    tzname = cfg["timezone"]
    rows = list(_amazon_rows(path))
    hourly = bool(rows) and "Playback Hour" in rows[0]            # ancien format : une ligne par heure, sans durée
    names = _pv_titles(r.get("Title", "") for r in rows)
    events, ds, seen, skipped = [], [], defaultdict(int), 0
    for r in rows:
        raw = r.get("Title", "")
        when = _amazon_dt(r.get("Playback Hour" if hourly else "Playback Start Datetime (UTC)", ""))
        if not when:
            continue
        s = utc_to_local(when, tzname)
        ds.append(s.date().isoformat())
        kind = (r.get("Video Type") or r.get("Material Type Description") or "").casefold()
        if not raw or kind in ("trailer", "promo"):                  # bandes-annonces : pas du visionnage
            skipped += 1
            continue
        title = names.get(raw, raw)
        if hourly:
            seen[(when, raw)] += 1
            events.append(_ev("prime", "watch", s, title, "", meta={"variant": "heure"}, key=f"{when.isoformat()}#{seen[(when, raw)]}"))
            continue
        try:
            secs = int(float(r.get("Seconds Viewed") or 0))
        except ValueError:
            secs = 0
        if secs < 60:
            skipped += 1
            continue
        meta = {"duration_s": secs}
        device = " ".join(x for x in (r.get("Device Manufacturer Name"), r.get("Device Model Name")) if x).strip()
        if device:
            meta["device"] = device
        if r.get("Profile Type"):                                   # « Adult », « Kids »… : pas de nom de profil dans l'export
            meta["profile_type"] = r["Profile Type"]
        if (r.get("Stream Type") or "").upper() in ("LINEAR_TV", "LIVE_EVENT"):
            meta["live"] = True
        events.append(_ev("prime", "watch", s, title, "", end=s + dt.timedelta(seconds=secs), meta=meta, key=when.isoformat() + raw))
    note = ("une ligne par heure de lecture, sans durée" if hourly else "durées lues dans « Seconds Viewed »") + \
           f" ; {skipped} lignes écartées (bandes-annonces, moins d'une minute)"
    return _res("prime_video", events, cov=(min(ds), max(ds)) if ds else None, note=note)


# ------------------------------------------------------------------ Amazon : commandes
def _amazon_amount(s):
    """« 77.42 », « "1,299.00" », « '-89' », « 12,34 », « Not Available » → nombre ou None."""
    s = re.sub(r"[^\d,.\-]", "", s or "")
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if re.search(r",\d{1,2}$", s) else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def amazon_orders(path: Path, cfg: dict):
    """Une ligne par article commandé (les deux présentations de l'export : « Total Owed » ou « Total Amount »).
    On ne garde que l'article, la date et la quantité ; le prix reste privé (rapprochement bancaire local)."""
    tzname = cfg["timezone"]
    events, private, ds, seen, cancelled = [], {}, [], defaultdict(int), 0
    for r in _amazon_rows(path):
        raw = r.get("Order Date", "")
        when = _amazon_dt(raw) if len(raw) > 10 else None
        try:
            s = utc_to_local(when, tzname) if when else dt.date.fromisoformat(raw[:10])
        except ValueError:
            continue
        day = s.date() if isinstance(s, dt.datetime) else s
        ds.append(day.isoformat())
        if "cancel" in r.get("Order Status", "").casefold():
            cancelled += 1
            continue
        oid, name = r.get("Order ID", ""), " ".join(r.get("Product Name", "").split())
        k = (oid, r.get("ASIN", ""), name)
        seen[k] += 1
        try:
            qty = int(float(r.get("Quantity") or r.get("Original Quantity") or 1))
        except ValueError:
            qty = 1
        title = (name[:87].rstrip() + "…") if len(name) > 88 else (name or "Article Amazon")
        ev = _ev("amazon", "order", s, title, "Commande Amazon" + (f" · {qty} exemplaires" if qty > 1 else ""),
                 precision="minute" if when else "day", meta={"order": uid("amazon", oid), "qty": qty},
                 key=f"{oid}|{r.get('ASIN', '')}|{name}|{seen[k]}")
        events.append(ev)
        amount = _amazon_amount(r.get("Total Owed") or r.get("Total Amount") or "")
        if amount is not None:
            private[ev["uid"]] = amount
    return _res("amazon_orders", events, private=private, cov=(min(ds), max(ds)) if ds else None,
                note=f"une ligne par article ; {cancelled} lignes de commandes annulées écartées ; achats numériques non lus")


# ------------------------------------------------------------------ Spotify
def _sp_device(platform: str) -> str:
    """Appareil d'une écoute Spotify, sans numéro de version : « Android · samsung SM-G960F », « iOS · iPhone12,1 »,
    « Mac », « Lecteur web », « Partenaire · sonos »… Ni IP ni user agent ne sont gardés."""
    p = (platform or "").strip()
    low = p.casefold()
    inside = re.search(r"\(([^)]*)\)", p)
    model = " ".join(x.strip() for x in inside.group(1).split(",")) if inside else ""
    if low.startswith("android"):
        return "Android" + (f" · {model}" if model else "")
    if low.startswith("ios"):
        return "iOS" + (f" · {model}" if model else "")
    if low.startswith("windows"):
        return "Windows"
    if low.startswith(("os x", "osx", "macos", "mac os")):
        return "Mac"
    if low.startswith("web_player") or low.startswith("webplayer"):
        return "Lecteur web"
    if low.startswith("partner"):
        parts = p.split()
        return "Partenaire" + (f" · {parts[1].split('_')[0]}" if len(parts) > 1 else "")
    return p.split()[0] if p else ""


def spotify(path: Path, cfg: dict):
    tzname = cfg["timezone"]
    data = json.loads(path.read_text(encoding="utf-8"))
    events, ds = [], []
    for x in data:
        title = x.get("master_metadata_track_name") or x.get("episode_name")
        if not title:
            continue
        end = utc_to_local(parse_iso_utc(x["ts"]), tzname)  # ts = fin de lecture
        ms = int(x.get("ms_played") or 0)
        start = end - dt.timedelta(milliseconds=ms)
        ds.append(end.date().isoformat())
        artist = x.get("master_metadata_album_artist_name") or x.get("episode_show_name") or ""
        meta = {"ms": ms, "skipped": bool(x.get("skipped")), "podcast": bool(x.get("episode_name"))}
        device = _sp_device(x.get("platform"))
        if device:
            meta["device"] = device
        if x.get("incognito_mode"):
            meta["incognito"] = True
        events.append(_ev("spotify", "listen", start, title, artist, end=end,
                          meta=meta, key=x["ts"] + str(x.get("spotify_track_uri") or x.get("spotify_episode_uri"))))
    return _res("spotify", events, cov=(min(ds), max(ds)) if ds else None)


# ------------------------------------------------------------------ Uber
def uber(path: Path, cfg: dict):
    events, private, ds = [], {}, []
    with zipfile.ZipFile(path) as z:
        with z.open("Uber Data/Rider/rider_lifetime_trips-0.csv") as fh:
            for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                if r.get("status") != "completed":
                    continue
                s = parse_local(r["begintrip_timestamp_local"] or r["request_timestamp_local"])
                e = parse_local(r["dropoff_timestamp_local"]) if r["dropoff_timestamp_local"] else None
                km = float(r["trip_distance_miles"] or 0) * 1.609344
                ev = _ev("uber", "ride", s, f"Trajet Uber ({r['product_type_name']})", r["city_name"], end=e,
                         meta={"km": round(km, 1), "kind2": "trip"}, key=r["request_timestamp_utc"])
                events.append(ev); ds.append(ev["date"])
                for col in ("original_fare_local", "client_upfront_fare_local"):
                    try:
                        private[ev["uid"]] = float(r[col]); break
                    except (ValueError, KeyError):
                        pass
        orders = {}
        with z.open("Uber Data/Eats/eats_order_details-0.csv") as fh:
            for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                if r["Order_Status"].lower() == "completed":
                    orders.setdefault(r["Order_UUID"], r)
        for oid, r in orders.items():
            s = parse_local(r["Request_Time_Local"])
            ev = _ev("uber", "eats", s, f"Uber Eats · {r['Restaurant_Name']}", r["City_Name"],
                     meta={"kind2": "eats"}, key=oid)
            events.append(ev); ds.append(ev["date"])
            try:
                private[ev["uid"]] = float(r["Order_Price"])
            except ValueError:
                pass
    end = date_in_name(path.name) or (max(ds) if ds else None)
    return _res("uber", events, private=private, cov=(min(ds), end.isoformat() if hasattr(end, "isoformat") else end) if ds else None)


# ------------------------------------------------------------------ TikTok
def tiktok(path: Path, cfg: dict):
    tzname = cfg["timezone"]
    t = json.loads(path.read_text(encoding="utf-8"))
    lst = t.get("Activity", {}).get("Video Browsing History", {}).get("VideoList", [])
    events, ds, seen = [], [], defaultdict(int)
    for x in lst:  # on ne garde ni le lien ni aucun identifiant de vidéo
        s = utc_to_local(parse_iso_utc(x["Date"].replace(" ", "T")), tzname)
        seen[s] += 1
        events.append(_ev("tiktok", "scroll", s, "Vidéo TikTok", "", key=f"{x['Date']}#{seen[s]}"))
        ds.append(s.date().isoformat())
    return _res("tiktok", events, cov=(min(ds), max(ds)) if ds else None,
                note="heures supposées en UTC dans l'export")


# ------------------------------------------------------------------ YouTube
def youtube(path: Path, cfg: dict):
    tzname = cfg["timezone"]
    data = json.loads(path.read_text(encoding="utf-8"))
    events, ds = [], []
    for x in data:
        s = utc_to_local(parse_iso_utc(x["time"]), tzname)
        title = re.sub(r"^(Watched|Vous avez regardé)\s+", "", x.get("title", ""))
        events.append(_ev("youtube", "watch", s, title or "Vidéo YouTube", "", key=x["time"]))
        ds.append(s.date().isoformat())
    return _res("youtube", events, cov=(min(ds), max(ds)) if ds else None, certainty="incertaine",
                note="historique clairsemé : impossible de distinguer 'pas regardé' de 'non enregistré'")
