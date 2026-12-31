"""Recherche par titre ou artiste, et fiche d'une série, d'un film, d'un artiste, d'un morceau, d'une vidéo.

Tout se calcule en mémoire à partir des événements déjà chargés par le modèle (donc dans la « Vue de » choisie).
Aucun montant : les dépenses (Bankin'), les trajets Uber et les vidéos TikTok, sans titre exploitable, ne sont pas
indexés, et chaque libellé passe par clean().
"""
from __future__ import annotations

from .i18n import tr, is_en

import datetime as dt
import re
from collections import Counter, defaultdict

from .top10 import norm, parse_view
from .util import uid

# type d'entité → (libellé au singulier, au pluriel) ; l'ordre est celui des sections de la vue
TYPES = {
    "serie": ("Série", "Séries"),
    "titre": ("Film ou titre", "Films et titres"),
    "artiste": ("Artiste", "Artistes"),
    "morceau": ("Morceau", "Morceaux"),
    "podcast": ("Podcast", "Podcasts"),
    "video": ("Vidéo", "Vidéos"),
    "commande": ("Article commandé", "Articles commandés"),
}
def type_labels(t):
    return tr(TYPES[t], {
        "serie": ("Series", "Series"), "titre": ("Film or title", "Films and titles"),
        "artiste": ("Artist", "Artists"), "morceau": ("Track", "Tracks"),
        "podcast": ("Podcast", "Podcasts"), "video": ("Video", "Videos"),
        "commande": ("Ordered item", "Ordered items"),
    }[t])


INDEXED = ("netflix", "prime", "spotify", "youtube", "amazon")
MIN_QUERY = 2
PER_TYPE = 8
MAX_DAYS = 400
# « Épisode 4 », « Episode 4 », « Ép. 4 », « Chapitre 6 », « Capítulo 2 » : un numéro sans titre (sur la forme normalisée)
EP_NUM_RE = re.compile(r"^(?:episode|ep|chapitre|chapter|capitulo|capitolo|folge|aflevering)\s*(\d+)$")


def _minutes(e):
    m = e["meta"]
    if m.get("duration_s"):
        return m["duration_s"] / 60
    if m.get("ms"):
        return m["ms"] / 60000
    return None


def episode_of(title):
    """Épisode d'une série → (n° de saison, libellé de saison, n° d'épisode ou None, titre d'épisode ou None).

    Les exports donnent le titre de l'épisode quand le service en a un (« Dark: Saison 1: Secrets »), sinon un simple
    numéro (« Épisode 4 »), qu'on garde comme numéro. None pour ce qui n'est pas un épisode.
    """
    p = parse_view(title)
    if p["kind"] != "episode":
        return None
    label = p["season_label"]
    if norm(label).startswith(norm(p["series"]) + " "):     # « Stranger Things: Stranger Things 4: … » → « Saison 4 »
        label = tr(f"Saison {p['season']}", f"Season {p['season']}")
    if is_en() and re.fullmatch(r"(?i)(saison|season)\s+\d+", label):
        label = f"Season {p['season']}"
    ep = p["episode"]
    m = EP_NUM_RE.match(norm(ep))
    if m:
        return p["season"], label, int(m.group(1)), None
    return p["season"], label, None, ep or None


def _keys(e):
    """Entités auxquelles appartient un événement : (type, libellé, précision)."""
    src, title, sub = e["source"], (e["title"] or "").strip(), (e["subtitle"] or "").strip()
    if not title:
        return []
    if src in ("netflix", "prime"):
        p = parse_view(title)
        return [("serie", p["series"], None)] if p["kind"] == "episode" else [("titre", title, None)]
    if src == "spotify":
        if e["meta"].get("podcast"):
            return [("podcast", sub or title, None)]
        out = [("morceau", title, sub or None)]
        if sub:
            out.append(("artiste", sub, None))
        return out
    if src == "youtube":
        return [("video", title, None)]
    if src == "amazon":
        return [("commande", title, None)]
    return []


class Recherche:
    def __init__(self, model, clean):
        self.clean = clean
        self.ent = {}                       # id → entité
        self.by_uid = defaultdict(list)     # uid d'événement → ids d'entités (liens depuis la vue Jour)
        for lst in model.events.values():
            for e in lst:
                if e["source"] not in INDEXED:
                    continue
                for typ, label, sub in _keys(e):
                    k = uid(e["source"], typ, norm(label), norm(sub or ""))
                    x = self.ent.get(k)
                    if x is None:
                        x = self.ent[k] = {"id": k, "source": e["source"], "type": typ, "label": label, "sub": sub,
                                           "norm": norm(label) + (" " + norm(sub) if sub else ""), "events": []}
                    x["events"].append(e)
                    self.by_uid[e["uid"]].append(k)
        for x in self.ent.values():
            x["events"].sort(key=lambda e: (e["date"], e["start"] or ""))
            x["n_days"] = len({e["date"] for e in x["events"]})

    # ------------------------------------------------------------ résumés
    def _summary(self, x):
        ev = x["events"]
        mins = [m for m in map(_minutes, ev) if m is not None]
        return {"id": x["id"], "source": x["source"], "type": x["type"], "type_label": type_labels(x["type"])[0],
                "label": self.clean(x["label"]), "sub": self.clean(x["sub"]) if x["sub"] else None,
                "count": len(ev), "days": x["n_days"], "first": ev[0]["date"], "last": ev[-1]["date"],
                "minutes": round(sum(mins)) if mins else None}

    def fiche_of(self, event_uid, prefer=("serie", "titre", "video", "commande", "podcast", "artiste")):
        """Fiche la plus parlante pour un événement (la série plutôt que l'épisode, l'artiste plutôt que le morceau)."""
        ids = self.by_uid.get(event_uid) or []
        for t in prefer:
            for k in ids:
                if self.ent[k]["type"] == t:
                    return k
        return None

    def artist_of(self, event_uid):
        return next((k for k in self.by_uid.get(event_uid, []) if self.ent[k]["type"] == "artiste"), None)

    # ------------------------------------------------------------ recherche
    def search(self, q, per_type=PER_TYPE):
        nq = norm(q)
        if len(nq) < MIN_QUERY:
            return self.highlights(per_type)
        words = nq.split()
        hits = []
        for x in self.ent.values():
            n = x["norm"]
            if not all(w in n for w in words):
                continue
            lab = norm(x["label"])
            rank = 0 if lab == nq else 1 if lab.startswith(nq) else 2 if (" " + nq) in (" " + lab) else 3
            hits.append((rank, -x["n_days"], -len(x["events"]), lab, x))
        hits.sort(key=lambda t: t[:4])
        groups = defaultdict(list)
        for *_, x in hits:
            groups[x["type"]].append(x)
        return {"q": q, "total": len(hits), "highlights": False,
                "groups": [{"type": t, "label": type_labels(t)[1], "total": len(groups[t]),
                            "items": [self._summary(x) for x in groups[t][:per_type]]}
                           for t in TYPES if groups.get(t)]}

    def highlights(self, per_type=6):
        """Sans requête : ce qui revient le plus souvent, par type (en nombre de jours, pas de lectures)."""
        groups = defaultdict(list)
        for x in self.ent.values():
            groups[x["type"]].append(x)
        out = []
        for t in TYPES:
            lst = sorted(groups.get(t, []), key=lambda x: (-x["n_days"], -len(x["events"]), norm(x["label"])))
            if lst:
                out.append({"type": t, "label": type_labels(t)[1], "total": len(lst), "items": [self._summary(x) for x in lst[:per_type]]})
        return {"q": "", "total": 0, "highlights": True, "groups": out}

    # ------------------------------------------------------------ fiche
    def fiche(self, k):
        x = self.ent.get(k)
        if x is None:
            return None
        ev, clean = x["events"], self.clean
        out = self._summary(x)
        per_day = defaultdict(list)
        for e in ev:
            per_day[e["date"]].append(e)
        months = Counter(e["date"][:7] for e in ev)
        mins_m = defaultdict(float)
        for e in ev:
            mins_m[e["date"][:7]] += _minutes(e) or 0
        first_m, last_m = ev[0]["date"][:7], ev[-1]["date"][:7]
        ym, series = first_m, []
        while ym <= last_m:
            series.append({"ym": ym, "count": months.get(ym, 0), "minutes": round(mins_m.get(ym, 0)) if out["minutes"] is not None else None})
            y, m = int(ym[:4]), int(ym[5:])
            ym = f"{y + (m == 12)}-{(m % 12) + 1:02d}"
        hours = [0] * 24
        for e in ev:
            if e["start"] and e["precision"] == "minute":
                hours[int(e["start"][11:13])] += 1
        weekdays = [0] * 7
        for d in per_day:
            weekdays[dt.date.fromisoformat(d).weekday()] += 1

        def day_row(d):
            lst = per_day[d]
            mins = [m for m in map(_minutes, lst) if m is not None]
            if x["type"] == "serie":
                return {"date": d, "count": len(lst), "minutes": round(sum(mins)) if mins else None, "seasons": self._seasons(lst)}
            items = []
            for e in lst[:8]:
                t = clean(e["title"])
                items.append({"time": e["start"][11:16] if e["start"] and e["precision"] == "minute" else None, "title": t})
            return {"date": d, "count": len(lst), "minutes": round(sum(mins)) if mins else None, "items": items}

        if x["type"] == "serie":
            out["single_season"] = len({ep[0] for ep in map(episode_of, (e["title"] for e in ev)) if ep}) <= 1
        days = sorted(per_day, reverse=True)
        best = max(per_day, key=lambda d: (len(per_day[d]), sum(_minutes(e) or 0 for e in per_day[d])))
        out.update({
            "months": series, "hours": hours if any(hours) else None, "weekdays": weekdays,
            "record": {"date": best, "count": len(per_day[best])},
            "first_item": {"date": ev[0]["date"], "title": self._short(x, ev[0]["title"])},
            "by_day": [day_row(d) for d in days[:MAX_DAYS]], "days_truncated": max(0, len(days) - MAX_DAYS),
            "parts": self._parts(x),
            "related": self._related(x),
        })
        return out

    def _parts(self, x):
        """Ce qui compose l'entité : les morceaux d'un artiste, les saisons d'une série."""
        ev, clean = x["events"], self.clean
        if x["type"] == "artiste":
            c = Counter(e["title"] for e in ev if e["title"])
            return {"label": tr("Morceaux les plus écoutés", "Most played tracks"), "items": [{"title": clean(t), "count": n} for t, n in c.most_common(12)]}
        if x["type"] == "serie":
            items = []
            for g in self._seasons(ev, count=True):          # déjà triés par date : la première vue fixe l'ordre
                g["episodes"].sort(key=lambda p: (p["n"] is None, p["n"] or 0))    # numérotés d'abord, puis par première vue
                items.append({"title": g["label"], "count": sum(p["count"] for p in g["episodes"]),
                              "episodes": len(g["episodes"]), "list": g["episodes"]})
            return {"label": tr("Saisons", "Seasons"), "items": items} if items else None
        return None

    def _short(self, x, title):
        """Titre d'un épisode sans le nom de la série : « Saison 1 · ép. 4 » ou « Saison 1 · Secrets »."""
        ep = episode_of(title) if x["type"] == "serie" else None
        if ep is None:
            return self.clean(title)
        _, label, n, t = ep
        return self.clean(f"{label}\u00a0· {t}" if t else tr(f"{label}\u00a0· ép. {n}", f"{label}\u00a0· ep. {n}") if n is not None else label)

    def _seasons(self, events, count=False):
        """Épisodes groupés par saison, dans l'ordre de la première vue ; un épisode revu n'apparaît qu'une fois."""
        groups, seen = {}, {}
        for e in events:
            ep = episode_of(e["title"])
            if ep is None:
                continue
            s, label, n, t = ep
            g = groups.setdefault(s, {"season": s, "label": self.clean(label), "episodes": []})
            k = (s, n, norm(t or ""))
            if k not in seen:
                seen[k] = {"n": n, "title": self.clean(t) if t else None}
                if count:
                    seen[k]["count"] = 0
                g["episodes"].append(seen[k])
            if count:
                seen[k]["count"] += 1
        return list(groups.values())

    def _related(self, x):
        """Le lien inverse : l'artiste d'un morceau."""
        if x["type"] == "morceau" and x["sub"]:
            k = uid(x["source"], "artiste", norm(x["sub"]), "")
            if k in self.ent:
                return [self._summary(self.ent[k])]
        return []
