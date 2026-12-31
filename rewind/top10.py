"""Couche « Top 10 Netflix » : les classements hebdomadaires publics par pays, rapprochés EN LOCAL des visionnages Netflix.

Source : https://www.netflix.com/tudum/top10/data/all-weeks-countries.tsv (un fichier pour tous les pays).
Format vérifié sur le fichier réel :
  colonnes  country_name, country_iso2, week, category, weekly_rank, show_title, season_title, cumulative_weeks_in_top_10
  week      date du DIMANCHE qui clôt la semaine (semaine Netflix = lundi → dimanche), depuis le 2021-07-04
  category  « Films » ou « TV » (classements séparés, 10 titres chacun)
  season    « N/A » pour les films et quelques séries ; sinon « Série: Season 2 », « Lupin: Part 3 »,
            « Stranger Things 4 », « Série: Limited Series » ou une saison nommée (anthologies)
  cumulative_weeks_in_top_10 repart de 1 au début de l'archive : un titre classé avant juillet 2021 n'y laisse pas de trace.

Confidentialité : le téléchargement est une simple requête GET du fichier public, sans corps, sans cookie, sans paramètre.
Aucune donnée de visionnage ne quitte la machine ; le rapprochement se fait ici.

Quatre états par visionnage :
  top           dans le Top 10 du pays cette semaine-là (film, ou série ET saison identifiées)
  hors          titre identifié dans l'archive, mais pas classé cette semaine-là (ou titre déclaré « jamais classé »)
  a_verifier    titre introuvable, ambigu, ou saison impossible à identifier : jamais validé automatiquement
  non_couverte  semaine absente de l'archive, pas encore publiée, ou pays non importé : ne compte PAS comme « hors »
"""
from __future__ import annotations

from .i18n import tr, is_en

import csv
import datetime as dt
import hashlib
import json
import re
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

URL = "https://www.netflix.com/tudum/top10/data/all-weeks-countries.tsv"
USER_AGENT = "Rewind (lecture du classement public Top 10)"
COLUMNS = ("country_name", "country_iso2", "week", "category", "weekly_rank", "show_title", "season_title",
           "cumulative_weeks_in_top_10")
CATEGORIES = {"Films": "films", "TV": "series"}
PAYS = {"FR": "France", "ES": "Espagne", "BE": "Belgique", "CH": "Suisse", "IT": "Italie", "PT": "Portugal",
        "DE": "Allemagne", "GB": "Royaume-Uni", "IE": "Irlande", "NL": "Pays-Bas", "US": "États-Unis", "CA": "Canada",
        "MA": "Maroc", "MX": "Mexique", "AR": "Argentine", "BR": "Brésil", "JP": "Japon"}
STATES = {"top": "dans le Top 10", "hors": "hors Top 10", "a_verifier": "titre ou saison à vérifier",
          "non_couverte": "semaine non couverte"}
BASE_ALIASES = Path(__file__).resolve().parent / "top10_alias_base.json"


def pays_nom(code):
    return tr(PAYS.get(code, code), {
        "FR":"France", "ES":"Spain", "BE":"Belgium", "CH":"Switzerland", "IT":"Italy", "PT":"Portugal",
        "DE":"Germany", "GB":"United Kingdom", "IE":"Ireland", "NL":"Netherlands", "US":"United States", "CA":"Canada",
        "MA":"Morocco", "MX":"Mexico", "AR":"Argentina", "BR":"Brazil", "JP":"Japan"
    }.get(code, code))


def state_labels():
    return tr(STATES, {"top":"in the Top 10", "hors":"outside the Top 10", "a_verifier":"title or season to check", "non_couverte":"uncovered week"})


def week_end(d: dt.date) -> dt.date:
    """Dimanche qui clôt la semaine (lundi → dimanche) contenant d : c'est la clé « week » du fichier Netflix."""
    return d + dt.timedelta(days=6 - d.weekday())


# ------------------------------------------------------------------ titres
_PUNCT = str.maketrans({"’": "'", "‘": "'", "`": "'", "´": "'", "“": '"', "”": '"', "–": "-", "—": "-", "‐": "-",
                        " ": " ", " ": " "})


def norm(s):
    """Forme de comparaison : sans accents, sans ponctuation, sans casse (« Élite » = « Elite »)."""
    s = unicodedata.normalize("NFKD", (s or "").translate(_PUNCT))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", s).split())


# « Saison 2 », « Season 2 », « Partie 3 », « Part 3 », « Temporada 2 », « Volume 1 », « Livre 1 »… (sur la forme normalisée)
SEASON_RE = re.compile(r"^(?:saison|season|temporada|partie|part|parte|volume|volumen|vol|livre|book|libro)\s*(\d+)$")
LIMITED_RE = re.compile(r"^(?:serie limitee|mini serie|miniserie|limited series|miniseries|mini series|serie limitada)$")
_SPLIT = re.compile(r"\s*:\s+")


def parse_view(title):
    """Titre d'un visionnage Netflix → série + saison quand on peut les identifier.

    « Lupin: Partie 2: Chapitre 6 » → série « Lupin », saison 2 ; « Stranger Things: Stranger Things 4: … » → saison 4 ;
    « X: Série limitée: Épisode 1 » → saison 1. « episode » garde ce qui suit la saison. Sans marqueur de saison : film, ou épisode d'une série sans saison.
    """
    parts = [p for p in (x.strip() for x in _SPLIT.split((title or "").strip())) if p]
    for i in range(1, len(parts)):
        series, p = ": ".join(parts[:i]), norm(parts[i])
        ep = ": ".join(parts[i + 1:])
        m = SEASON_RE.match(p)
        if m:
            return {"kind": "episode", "series": series, "season": int(m.group(1)), "season_label": parts[i], "episode": ep}
        if LIMITED_RE.match(p):
            return {"kind": "episode", "series": series, "season": 1, "season_label": parts[i], "episode": ep}
        m = re.fullmatch(re.escape(norm(series)) + r" (\d+)", p)
        if m:
            return {"kind": "episode", "series": series, "season": int(m.group(1)), "season_label": parts[i], "episode": ep}
    return {"kind": "inconnu", "parts": parts}


def archive_season(show, season_title):
    """Saison d'une ligne du classement : un numéro, None (« N/A »), ou « nom:… » pour une saison nommée."""
    if not season_title or season_title.strip().upper() == "N/A":
        return None
    ns, nt = norm(show), norm(season_title)
    if nt == ns:
        return None
    if nt.startswith(ns + " "):
        rest = nt[len(ns) + 1:]
        m = SEASON_RE.match(rest)
        if m:
            return int(m.group(1))
        if LIMITED_RE.match(rest):
            return 1
        if rest.isdigit():
            return int(rest)
    return "nom:" + nt


def season_label(season):
    if season is None:
        return ""
    return tr(f"saison {season}", f"season {season}") if isinstance(season, int) else tr("saison nommée", "named season")


# ------------------------------------------------------------------ lecture et import du fichier public
def read_tsv(path, countries):
    """Lit le fichier public en vérifiant ses colonnes ; ne garde que les pays demandés. Renvoie (lignes, compteurs)."""
    countries = {c.upper() for c in countries}
    rows, skipped = {}, Counter()
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        header = next(reader, None) or []
        missing = [c for c in COLUMNS if c not in header]
        if missing:
            raise ValueError(f"colonnes manquantes : {', '.join(missing)} (colonnes trouvées : {', '.join(header) or 'aucune'})")
        ix = {c: header.index(c) for c in COLUMNS}
        for line in reader:
            if len(line) < len(header):
                skipped["ligne incomplète"] += 1
                continue
            c = line[ix["country_iso2"]].strip().upper()
            if c not in countries:
                continue
            try:
                week = dt.date.fromisoformat(line[ix["week"]].strip())
            except ValueError:
                skipped["semaine illisible"] += 1
                continue
            if week.weekday() != 6:
                skipped["semaine qui ne finit pas un dimanche"] += 1
                continue
            cat = CATEGORIES.get(line[ix["category"]].strip())
            if not cat:
                skipped["catégorie inconnue"] += 1
                continue
            try:
                rank = int(line[ix["weekly_rank"]])
            except ValueError:
                rank = 0
            show = line[ix["show_title"]].strip()
            if not 1 <= rank <= 10 or not show:
                skipped["rang ou titre invalide"] += 1
                continue
            season = line[ix["season_title"]].strip()
            try:
                cum = int(line[ix["cumulative_weeks_in_top_10"]])
            except ValueError:
                cum = None
            key = (c, week.isoformat(), cat, rank)
            if key in rows:
                skipped["doublon dans le fichier (dernier gardé)"] += 1
            rows[key] = (show, None if season.upper() == "N/A" else season, cum)
    return rows, skipped


def import_tsv(con, path, countries, source="fichier"):
    """Import rejouable : chaque (pays, semaine, catégorie) du fichier remplace l'existant ; rien n'est dupliqué."""
    rows, skipped = read_tsv(path, countries)
    groups = defaultdict(list)
    for (c, w, cat, rank), (show, season, cum) in rows.items():
        groups[(c, w, cat)].append((rank, show, season, cum))
    new = upd = same = 0
    for k, lst in sorted(groups.items()):
        lst.sort()
        old = [tuple(r) for r in con.execute("SELECT rank, show_title, season_title, cum_weeks FROM top10"
                                            " WHERE country=? AND week=? AND category=? ORDER BY rank", k)]
        if old == lst:
            same += 1
            continue
        con.execute("DELETE FROM top10 WHERE country=? AND week=? AND category=?", k)
        con.executemany("INSERT INTO top10(country, week, category, rank, show_title, season_title, cum_weeks)"
                        " VALUES(?,?,?,?,?,?,?)", [(*k, *r) for r in lst])
        if old:
            upd += 1
        else:
            new += 1
    weeks = sorted({w for _, w, _ in groups})
    sha = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    found = sorted({c for c, _, _ in groups})
    con.execute("INSERT INTO top10_imports(sha256, source, imported_at, countries, first_week, last_week, n_rows)"
                " VALUES(?,?,?,?,?,?,?)", (sha, source, dt.datetime.now().isoformat(timespec="seconds"),
                                           ",".join(found), weeks[0] if weeks else None, weeks[-1] if weeks else None, len(rows)))
    con.commit()
    return {"pays": ", ".join(found) or "aucun", "semaines": f"{weeks[0]} → {weeks[-1]}" if weeks else "aucune",
            "lignes": len(rows), "classements_nouveaux": new, "classements_mis_a_jour": upd, "classements_inchangés": same,
            "lignes_ignorées": dict(skipped), "pays_absents": sorted({c.upper() for c in countries} - set(found))}


def download(dest_dir, url=URL, opener=None, today=None):
    """Télécharge le fichier public. Requête GET sans corps, sans cookie ni paramètre : aucune donnée personnelle envoyée."""
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": USER_AGENT, "Accept": "text/tab-separated-values"})
    assert req.data is None and "?" not in req.full_url
    opener = opener or urllib.request.build_opener()          # pas de gestionnaire de cookies
    with opener.open(req, timeout=180) as r:
        data = r.read()
    first = data[:400].decode("utf-8-sig", errors="replace").splitlines()[0] if data else ""
    if "country_iso2" not in first or "weekly_rank" not in first:
        raise ValueError(tr("le fichier reçu ne ressemble pas au classement attendu (en-tête inattendu)", "the received file does not look like the expected ranking (unexpected header)"))
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / f"{(today or dt.date.today()).isoformat()}_all-weeks-countries.tsv"
    tmp = out.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(out)
    return out


def pays_choisis(cfg, texte=None):
    """Pays à importer : « FR,ES » si donné, sinon le pays par défaut et ceux des périodes de config.json."""
    t = cfg.get("top10") or {}
    return [p.strip().upper() for p in (texte or "").split(",") if p.strip()] or \
        sorted({(t.get("pays_par_defaut") or "FR").upper(), *(p["pays"].upper() for p in t.get("periodes", [])),
                *(p.upper() for p in t.get("pays_importes", []))})


def mettre_a_jour(cfg, pays, fichier=None, telecharger=False, opener=None):
    """Télécharge (si demandé) ou lit le classement, l'importe pour `pays`, puis complète le pays des visionnages.
    Sert à la commande `top10` et au bouton de l'interface. Ne renvoie que des compteurs, jamais un titre vu."""
    from .db import connect
    con = connect(Path(cfg["_root"]) / cfg.get("db", "data/rewind.db"))
    try:
        path = download(Path(cfg["_root"]) / "data" / "top10", opener=opener) if telecharger else Path(fichier) if fichier else None
        r = import_tsv(con, path, pays, source="téléchargement" if telecharger else "fichier local") if path else None
        return {"fichier": str(path) if path else None, "pays": pays, "import": r, "pays_maj": refresh_view_countries(cfg, con)}
    finally:
        con.close()


def refresh_view_countries(cfg, con):
    """Ajoute le pays du visionnage (colonne Country de l'export complet) aux visionnages importés avant cette version."""
    from . import importers
    n = 0
    for imp in con.execute("SELECT path FROM imports WHERE source='netflix_full'").fetchall():
        p = Path(imp["path"])
        if not p.exists():
            continue
        for e in importers.load(p, "netflix_full", cfg)["events"]:
            c = e["meta"].get("country")
            if not c:
                continue
            row = con.execute("SELECT meta FROM events WHERE uid=?", (e["uid"],)).fetchone()
            if row is None:
                continue
            meta = json.loads(row["meta"] or "{}")
            if meta.get("country") != c:
                meta["country"] = c
                con.execute("UPDATE events SET meta=? WHERE uid=?", (json.dumps(meta, ensure_ascii=False), e["uid"]))
                n += 1
    con.commit()
    return n


# ------------------------------------------------------------------ alias
def load_aliases(cfg):
    """Alias titre vu → titre du classement. Valeur : un titre, {"titre": …, "saison": …}, ou null (vérifié : jamais classé).
    Le fichier de base (titres français courants) est complété, et au besoin contredit, par le fichier personnel."""
    out = {}
    for p in (BASE_ALIASES, _user_alias_path(cfg)):
        if p and p.exists():
            for k, v in json.loads(p.read_text(encoding="utf-8")).items():
                if not k.startswith("_"):
                    out[norm(k)] = v
    return out


def _user_alias_path(cfg):
    t = cfg.get("top10") or {}
    p = Path(t.get("alias", "top10_alias.json"))
    return p if p.is_absolute() else Path(cfg["_root"]) / p


def alias_stamp(cfg):
    p = _user_alias_path(cfg)
    return p.stat().st_mtime if p.exists() else None


# ------------------------------------------------------------------ rapprochement
class Top10:
    def __init__(self, cfg, rows, events, clean=lambda s: s):
        """rows : lignes de la table top10 ; events : visionnages Netflix (dict uid, date, title, meta)."""
        t = cfg.get("top10") or {}
        self.default = (t.get("pays_par_defaut") or "FR").upper()
        self.periods = [(p["du"], p["au"], p["pays"].upper()) for p in t.get("periodes", [])]
        self.use_view_country = t.get("pays_du_visionnage", True)
        self.aliases = load_aliases(cfg)
        self.clean = clean
        self.available = bool(rows)
        self.weeks = defaultdict(set)                      # (pays, catégorie) → semaines publiées
        self.film_rank = {}                                # (pays, semaine, titre) → rang
        self.tv_week = defaultdict(list)                   # (pays, semaine) → [(série, saison, rang, libellé)]
        self.first = {}                                    # (pays, cat, titre, saison) → première semaine classée
        self.best = {}                                     # (pays, cat, titre, saison) → meilleur rang
        self.names = {"films": defaultdict(set), "series": defaultdict(set)}
        seasons = defaultdict(set)
        raw = []
        for r in rows:
            c, w, cat, rank, show, st = r["country"], r["week"], r["category"], r["rank"], r["show_title"], r["season_title"]
            self.weeks[(c, cat)].add(w)
            self.names[cat][norm(show)].add(show)
            s = archive_season(show, st) if cat == "series" else None
            if cat == "series":
                seasons[show].add(s)
            raw.append((c, w, cat, rank, show, s, st))
        # saison nommée unique (ex. une série limitée d'anthologie) : c'est la saison 1 de cette série
        self.numbered = {show: any(isinstance(s, int) for s in ss) for show, ss in seasons.items()}
        solo = {show: next(iter(ss)) for show, ss in seasons.items() if len(ss) == 1 and isinstance(next(iter(ss)), str)}
        for c, w, cat, rank, show, s, st in raw:
            if cat == "series" and show in solo and s == solo[show]:
                s = 1
            if cat == "films":
                self.film_rank[(c, w, show)] = rank
            else:
                self.tv_week[(c, w)].append((show, s, rank, st))
            k = (c, cat, show, s)
            if k not in self.first or w < self.first[k]:
                self.first[k] = w
            self.best[k] = min(rank, self.best.get(k, 99))
        self.range = {}
        for (c, cat), ws in self.weeks.items():
            lo, hi = self.range.get(c, (min(ws), max(ws)))
            self.range[c] = (min(lo, min(ws)), max(hi, max(ws)))
        self.by_uid = {}
        self.views = []
        for e in events:
            m = self.match(e["title"], e["date"], self.country_for(e))
            m["uid"], m["date"], m["title"] = e["uid"], e["date"], e["title"]
            self.by_uid[e["uid"]] = m
            self.views.append(m)

    # --- pays d'un visionnage : celui noté dans l'export, sinon la période configurée, sinon le pays par défaut
    def country_for(self, e):
        c = ((e.get("meta") or {}).get("country") or "").upper() if self.use_view_country else ""
        if c:
            return c
        for a, b, p in self.periods:
            if a <= e["date"] <= b:
                return p
        return self.default

    def _alias(self, name):
        k = norm(name)
        return (True, self.aliases[k]) if k in self.aliases else (False, None)

    def identify(self, title):
        """→ (catégorie, titre du classement, saison | None, None) ou (None, None, None, raison)."""
        p = parse_view(title)
        if p["kind"] == "episode":
            has, a = self._alias(p["series"])
            season = p["season"]
            if has:
                if a is None:
                    return "series", None, season, "jamais_classe"
                if isinstance(a, dict):
                    name, season = a.get("titre"), a.get("saison", season)
                    if isinstance(season, str):
                        season = archive_season(name, season)
                else:
                    name = a
            else:
                name = p["series"]
            cands = self.names["series"].get(norm(name), set())
            if len(cands) == 1:
                return "series", next(iter(cands)), season, None
            films = self.names["films"].get(norm(title), set())   # « Film: Volume 2 » est un film, pas une saison
            if not cands and len(films) == 1 and not has:
                return "films", next(iter(films)), None, None
            return None, None, None, (tr("plusieurs séries portent ce nom", "several series have this name") if cands else
                                      tr("série introuvable dans l'archive (titre traduit ? ajoute un alias)", "series not found in the archive (translated title? add an alias)"))
        parts = p["parts"]
        cands = set()
        # 1) le titre entier : un film (ou une série dont le nom seul est le titre vu)
        has, a = self._alias(": ".join(parts))
        if has and a is None:
            return None, None, None, "jamais_classe"
        if has and isinstance(a, dict):
            season = a.get("saison")
            if isinstance(season, str):
                season = archive_season(a.get("titre"), season)
            cands_s = self.names["series"].get(norm(a.get("titre")), set())
            if len(cands_s) == 1:
                return "series", next(iter(cands_s)), season, None
            return None, None, None, tr("alias vers une série introuvable dans l'archive", "alias points to a series missing from the archive")
        full = a if has else ": ".join(parts)
        cands |= {("films", t) for t in self.names["films"].get(norm(full), ())}
        cands |= {("series", t) for t in self.names["series"].get(norm(full), ())}
        # 2) un début du titre : épisode d'une série sans saison (« Série: Titre de l'épisode »)
        for i in range(1, len(parts)):
            head = ": ".join(parts[:i])
            ha, hv = self._alias(head)
            if ha and hv is None:
                continue
            if ha:
                head = hv.get("titre") if isinstance(hv, dict) else hv
            cands |= {("series", t) for t in self.names["series"].get(norm(head), ())}
        if len(cands) == 1:
            cat, show = next(iter(cands))
            return cat, show, None, None
        if len(cands) > 1:
            kinds = {c for c, _ in cands}
            return None, None, None, (tr("film ou série ? les deux existent sous ce nom", "film or series? both exist with this name") if len(kinds) > 1 else
                                      tr("plusieurs titres correspondent", "several titles match"))
        return None, None, None, tr("titre introuvable dans l'archive (titre traduit ? ajoute un alias)", "title not found in the archive (translated title? add an alias)")

    def match(self, title, date, country):
        d = dt.date.fromisoformat(date)
        week = week_end(d).isoformat()
        cat, show, season, why = self.identify(title)
        base = {"week": week, "country": country, "category": cat, "show": show, "season": season,
                "rank": None, "note": ""}
        cats = [cat] if cat else ["films", "series"]
        if country not in self.range:
            return base | {"state": "non_couverte", "note": tr(f"classement {pays_nom(country)} non importé", f"{pays_nom(country)} ranking not imported")}
        if not all(week in self.weeks.get((country, c), ()) for c in cats):
            lo, hi = self.range[country]
            why_w = (tr("pas encore publiée", "not yet published") if week > hi else tr("avant le début de l'archive", "before the archive begins") if week < lo else tr("absente de l'archive", "missing from the archive"))
            return base | {"state": "non_couverte", "note": tr(f"semaine {why_w}", f"week {why_w}")}
        if why == "jamais_classe":
            return base | {"state": "hors", "note": tr("déclaré « jamais classé » dans les alias", "declared never ranked in aliases")}
        if why:
            return base | {"state": "a_verifier", "note": why}
        if cat == "films":
            r = self.film_rank.get((country, week, show))
            return base | ({"state": "top", "rank": r} if r else {"state": "hors"})
        entries = [x for x in self.tv_week.get((country, week), []) if x[0] == show]
        if season is None:
            if not entries:
                return base | {"state": "hors"}
            if not self.numbered.get(show) and all(x[1] is None for x in entries):
                return base | {"state": "top", "rank": min(x[2] for x in entries)}
            return base | {"state": "a_verifier", "note": tr("saison non identifiée alors que la série était classée cette semaine", "season unidentified although the series was ranked that week")}
        same = [x for x in entries if x[1] == season]
        if same:
            return base | {"state": "top", "rank": min(x[2] for x in same)}
        if entries and all(x[1] is None for x in entries):
            if not self.numbered.get(show):
                return base | {"state": "top", "rank": min(x[2] for x in entries)}
            return base | {"state": "a_verifier", "note": tr("la série était classée sans précision de saison", "series ranked without a season specified")}
        if entries:
            o = min(entries, key=lambda x: x[2])
            return base | {"state": "hors", "note": tr(f"une autre saison était classée : {o[3] or o[0]} (nº {o[2]})", f"another season was ranked: {o[3] or o[0]} (No. {o[2]})")}
        return base | {"state": "hors"}

    # ------------------------------------------------------------------ API
    def badge(self, uid):
        m = self.by_uid.get(uid)
        if not m:
            return None
        out = {"state": m["state"], "state_label": state_labels()[m["state"]], "country": pays_nom(m["country"]), "note": m["note"]}
        if m["state"] == "top":
            out["rank"] = m["rank"]
            out["label"] = tr(f"Nº {m['rank']} · Top 10 Netflix {pays_nom(m['country'])} cette semaine", f"No. {m['rank']} · Netflix Top 10 {pays_nom(m['country'])} that week")
        return out

    @staticmethod
    def _count(lst):
        c = Counter(m["state"] for m in lst)
        verif = c["top"] + c["hors"]
        return {"n": len(lst), "top": c["top"], "hors": c["hors"], "a_verifier": c["a_verifier"],
                "non_couverte": c["non_couverte"], "verifiables": verif,
                "ecartes": c["a_verifier"] + c["non_couverte"],
                "pct": round(100 * c["top"] / verif) if verif else None}

    def months(self):
        by = defaultdict(list)
        for m in self.views:
            by[m["date"][:7]].append(m)
        return {ym: self._count(lst) for ym, lst in sorted(by.items())}

    def before_entry(self):
        """« Je l'ai vu avant son entrée dans le Top 10 » : première semaine de visionnage vs première semaine classée."""
        groups = defaultdict(list)
        undecided = Counter()
        for m in self.views:
            if not m["show"] or m["state"] == "a_verifier":
                continue
            if m["category"] == "series" and m["season"] is None and self.numbered.get(m["show"]):
                undecided[(tr("saison non identifiée", "season unidentified"), m["show"], None, m["country"])] += 1
                continue
            groups[(m["country"], m["category"], m["show"], m["season"])].append(m)
        before, after, never = [], 0, 0
        for (c, cat, show, season), lst in groups.items():
            first_view = min(x["week"] for x in lst)
            entry = self.first.get((c, cat, show, season))
            lo, hi = self.range.get(c, (None, None))
            item = {"title": show, "season": season_label(season), "category": cat, "country": pays_nom(c),
                    "first_view": min(x["date"] for x in lst), "n_views": len(lst)}
            if lo is None:
                continue
            if entry is None:
                if first_view > hi:
                    undecided[(tr("visionnage plus récent que la dernière semaine publiée", "viewing after the latest published week"), show, season, c)] += len(lst)
                else:
                    never += 1                              # jamais entré dans ce Top 10 sur la période de l'archive
                continue
            if first_view < lo:
                undecided[(tr("visionnage antérieur au début de l'archive", "viewing before the archive begins"), show, season, c)] += len(lst)
                continue
            if entry == lo:
                after += 1                                 # entré au plus tard au début de l'archive : déjà classé
                continue
            if first_view < entry:
                weeks = (dt.date.fromisoformat(entry) - dt.date.fromisoformat(first_view)).days // 7
                before.append(item | {"entry_week": entry, "weeks_before": weeks, "best_rank": self.best[(c, cat, show, season)],
                                      "n_views_before": sum(1 for x in lst if x["week"] < entry)})
            else:
                after += 1
        before.sort(key=lambda x: (-x["weeks_before"], x["title"]))
        und = [{"reason": r, "title": show, "season": season_label(s), "country": pays_nom(c), "n_views": n}
               for (r, show, s, c), n in sorted(undecided.items(), key=lambda kv: -kv[1])]
        return {"before": before, "after": after, "never": never, "undecided": und}

    def to_check(self, limit=60):
        by = defaultdict(lambda: {"n": 0, "reasons": Counter()})
        for m in self.views:
            if m["state"] != "a_verifier":
                continue
            p = parse_view(m["title"])
            name = p["series"] if p["kind"] == "episode" else ": ".join(p["parts"][:1] if len(p["parts"]) > 1 else p["parts"])
            by[name]["n"] += 1
            by[name]["reasons"][m["note"]] += 1
        out = [{"viewed": self.clean(k), "n_views": v["n"], "reason": v["reasons"].most_common(1)[0][0]}
               for k, v in by.items()]
        out.sort(key=lambda x: (-x["n_views"], x["viewed"]))
        return out[:limit], len(out)

    def overview(self):
        checks, n_check = self.to_check()
        return {
            "available": self.available,
            "countries": [{"code": c, "name": pays_nom(c), "first_week": lo, "last_week": hi} for c, (lo, hi) in sorted(self.range.items())],
            "rule": tr(("Pays d'un visionnage : celui indiqué par l'export Netflix, sinon la période déclarée dans la configuration, "
                     f"sinon {pays_nom(self.default)}."), f"Viewing country: Netflix export country, otherwise the date range in configuration, otherwise {pays_nom(self.default)}."),
            "periods": [{"from": a, "to": b, "country": pays_nom(p)} for a, b, p in self.periods],
            "totals": self._count(self.views),
            "months": self.months(),
            "before_entry": self.before_entry(),
            "to_check": checks, "to_check_total": n_check,
            "states": state_labels(),
        }
