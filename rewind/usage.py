"""Courbes d'usage par type de divertissement : semaine par semaine, avec phases (début, hausse,
baisse, pause, reprise, arrêt) détectées automatiquement. Aucun montant ici."""
from __future__ import annotations

from .i18n import tr, is_en

import datetime as dt
import math
import statistics
from collections import Counter, defaultdict

from .insights import MOIS, MOIS_EN, dur, pl, fr_date

# source → (libellé, unité principale, comment lire la valeur d'un jour)
ENT = {
    "spotify": {"label": "Spotify", "what": "Musique & podcasts", "unit": "h", "unit_label": "heures d'écoute",
                "measure": lambda s: s["sp_min"] / 60, "count": lambda s: s["sp_n"], "count_label": "titres"},
    "netflix": {"label": "Netflix", "what": "Séries & films", "unit": "n", "unit_label": "lectures",
                "measure": lambda s: s["nf_n"], "count": lambda s: s["nf_n"], "count_label": "lectures"},
    "prime": {"label": "Prime Video", "what": "Séries & films", "unit": "n", "unit_label": "lectures",
              "measure": lambda s: s["pv_n"], "count": lambda s: s["pv_n"], "count_label": "lectures"},
    "tiktok": {"label": "TikTok", "what": "Vidéos courtes", "unit": "n", "unit_label": "vidéos",
               "measure": lambda s: s["tt_n"], "count": lambda s: s["tt_n"], "count_label": "vidéos"},
    "youtube": {"label": "YouTube", "what": "Vidéos", "unit": "n", "unit_label": "vidéos",
                "measure": lambda s: s["yt_n"], "count": lambda s: s["yt_n"], "count_label": "vidéos"},
}
SMOOTH = 4          # moyenne glissante sur 4 semaines
STOP_DAYS = 60      # inactif ≥ 60 jours couverts jusqu'à la fin des données → arrêt
PAUSE_WEEKS = 6     # ≥ 6 semaines couvertes sans rien, puis reprise → pause


def monday(d):
    return d - dt.timedelta(days=d.weekday())


def fr_month(d):
    return f"{tr(MOIS, MOIS_EN)[d.month - 1]} {d.year}"


def qty(v, r):
    """« 4 h 30 d'écoute », « 12 vidéos »."""
    return f"{fmt(v, r['unit'])} " + (tr("d'écoute", "of listening") if r["unit"] == "h" else r["unit_label"])


def from_month(d):
    m = fr_month(d)
    return tr(("d'" if m[0] in "aeiouéèh" else "de ") + m, m)


def fmt(v, unit):
    if v is None:
        return "–"
    if unit == "h":
        return dur(v * 60) if v < 10 else f"{round(v)} h"
    return str(round(v)) if v >= 10 or v == int(v) else tr(f"{v:.1f}".replace(".", ","), f"{v:.1f}")


STABLE = 0.2        # variation de moins de 20 % entre deux fenêtres : « stable »


def compare(a, b, seuil=STABLE):
    """Tendance entre deux fenêtres (moyenne avant `a`, moyenne récente `b`) : même règle partout (usages, abonnements).
    → {"kind": stable|hausse|baisse|None, "ch": variation relative, "text": « En hausse de 25 % »}"""
    ch = (b - a) / a if a else None
    if ch is None:
        return {"kind": None, "ch": None, "text": ""}
    if abs(ch) < seuil:
        return {"kind": "stable", "ch": ch, "text": "Stable"}
    return {"kind": "hausse" if ch > 0 else "baisse", "ch": ch,
            "text": tr(f"{'En hausse' if ch > 0 else 'En baisse'} de {round(abs(ch) * 100)} %", f"{'Up' if ch > 0 else 'Down'} {round(abs(ch) * 100)}%")}


class Usage:
    def __init__(self, model):
        self.m = model
        self.stats = model.stats_day
        self.cache = {}

    # ------------------------------------------------------------ couverture
    def _cov(self, src):
        iv = [(dt.date.fromisoformat(s), dt.date.fromisoformat(e), c) for s, e, c in self.m.cov.get(src, [])]
        return sorted(iv)

    def _covered(self, iv, d):
        return any(s <= d <= e for s, e, _ in iv)

    # ------------------------------------------------------------ séries
    def series(self, src):
        key = (src, is_en())
        if key in self.cache:
            return self.cache[key]
        cfg, iv = ENT[src], self._cov(src)
        if not iv:
            return None
        uncertain = any(c != "certaine" for _, _, c in iv)
        first, last = min(s for s, _, _ in iv), max(e for _, e, _ in iv)
        daily = {}
        for d, s in self.stats.items():
            if src in s["sources"]:
                daily[d] = (cfg["measure"](s), cfg["count"](s))
        act_days = sorted(daily)
        weeks, w = [], monday(first)
        while w <= last:
            cov_n, val, cnt, best = 0, 0.0, 0, None
            for i in range(7):
                d = w + dt.timedelta(days=i)
                if not self._covered(iv, d):
                    continue
                cov_n += 1
                x = daily.get(d.isoformat())
                if x:
                    val += x[0]
                    cnt += x[1]
                    if best is None or x[0] > best[1]:
                        best = (d.isoformat(), x[0])
            weeks.append({"w": w.isoformat(), "v": round(val * 7 / cov_n, 2) if cov_n >= 4 else None,
                          "n": cnt, "cov": cov_n, "best": best[0] if best else None})
            w += dt.timedelta(days=7)
        vals = [x["v"] for x in weeks]
        for i, x in enumerate(weeks):        # moyenne glissante centrée, sans franchir les trous de couverture
            win = [v for v in vals[max(0, i - SMOOTH // 2): i + SMOOTH // 2 + 1] if v is not None]
            x["s"] = round(sum(win) / len(win), 2) if win and x["v"] is not None else None
        res = {"src": src, "label": cfg["label"], "what": tr(cfg["what"], {"spotify":"Music & podcasts","netflix":"TV series & films","prime":"TV series & films","tiktok":"Short videos","youtube":"Videos"}[src]), "unit": cfg["unit"], "unit_label": tr(cfg["unit_label"], {"spotify":"listening hours","netflix":"plays","prime":"plays","tiktok":"videos","youtube":"videos"}[src]),
               "uncertain": uncertain, "first_cov": first.isoformat(), "last_cov": last.isoformat(),
               "first": act_days[0] if act_days else None, "last": act_days[-1] if act_days else None,
               "active_days": len(act_days), "weeks": weeks,
               "coverage": [{"start": s.isoformat(), "end": e.isoformat(), "certainty": c} for s, e, c in iv]}
        res["events"] = self._events(res, iv)
        res["status"] = self._status(res, iv)
        self.cache[key] = res
        return res

    # ------------------------------------------------------------ phases
    def _events(self, r, iv):
        ev, weeks, unit = [], r["weeks"], r["unit"]
        if not r["first"]:
            return ev
        ev.append({"kind": "debut", "date": r["first"], "title": tr("Premières traces", "First traces"),
                   "text": tr(f"Première activité enregistrée le {self._fd(r['first'])}.", f"First recorded activity on {self._fd(r['first'])}.")})
        # pic : semaine lissée la plus haute
        sm = [(x["s"], x) for x in weeks if x["s"] is not None]
        if sm:
            top = max(sm, key=lambda t: t[0])[1]
            ev.append({"kind": "pic", "date": top["best"] or top["w"], "week": top["w"], "title": tr("Au plus haut", "At its peak"),
                       "text": tr(f"Autour de la semaine du {self._fd(top['w'])} : {qty(top['s'], r)} par semaine en moyenne.", f"Around the week of {self._fd(top['w'])}: {qty(top['s'], r)} per week on average.")})
        if not r["uncertain"]:
            # pauses : semaines couvertes à zéro, encadrées d'activité
            run = []
            for x in weeks + [{"v": 1, "w": None}]:
                if x["v"] == 0:
                    run.append(x)
                    continue
                # une pause ne compte que si l'activité reprend vraiment (une zone non couverte n'est pas une reprise)
                if len(run) >= PAUSE_WEEKS and x["w"] and x["v"] and run[0]["w"] > r["first"]:
                    ev.append({"kind": "pause", "date": run[0]["w"], "end": x["w"], "title": tr(f"Pause de {len(run)} semaines", f"Pause of {len(run)} weeks"),
                               "text": tr(f"Rien du {self._fd(run[0]['w'])} au {self._fd(x['w'])}, puis reprise.", f"No activity from {self._fd(run[0]['w'])} to {self._fd(x['w'])}, then resumed.")})
                run = []
        # ruptures : moyenne des 13 semaines suivantes vs 13 précédentes
        rup = []
        for i in range(13, len(weeks) - 13):
            a = [x["v"] for x in weeks[i - 13:i] if x["v"] is not None]
            b = [x["v"] for x in weeks[i:i + 13] if x["v"] is not None]
            if len(a) < 9 or len(b) < 9:
                continue
            ma, mb = statistics.mean(a), statistics.mean(b)
            ref = max(sm, key=lambda t: t[0])[0] if sm else 1
            if max(ma, mb) < 0.15 * ref:
                continue                     # variations dans un usage marginal : pas une phase
            if r["uncertain"] or not ma or not mb:
                continue                     # pas de rupture sur une couverture incertaine ni depuis/vers zéro
            ch = (mb - ma) / ma
            if abs(math.log(mb / ma)) >= math.log(1.8):     # ×1,8 ou ÷1,8 : symétrique hausse / baisse
                rup.append((abs(math.log(mb / ma)), i, ch, ma, mb))
        kept = []
        for c in sorted(rup, reverse=True):
            if all(abs(c[1] - k[1]) >= 26 for k in kept):
                kept.append(c)
            if len(kept) == 4:
                break
        for _, i, ch, ma, mb in kept:
            w = weeks[i]["w"]
            up = ch > 0
            ev.append({"kind": "hausse" if up else "baisse", "date": w, "week": w,
                       "title": (tr("Forte hausse", "Sharp increase") if up else tr("Forte baisse", "Sharp decline")) + f" ({'+' if up else '−'}{round(abs(ch) * 100)} %)",
                       "text": tr(f"De {fmt(ma, unit)} à {qty(mb, r)} par semaine en moyenne, à partir {from_month(dt.date.fromisoformat(w))}.", f"From {fmt(ma, unit)} to {qty(mb, r)} per week on average, starting {from_month(dt.date.fromisoformat(w))}.")})
        # arrêt ou fin des données
        last, end = dt.date.fromisoformat(r["last"]), dt.date.fromisoformat(r["last_cov"])
        if not r["uncertain"] and (end - last).days >= STOP_DAYS:
            ev.append({"kind": "arret", "date": r["last"], "title": tr("Arrêt", "Stopped"),
                       "text": tr(f"Plus rien depuis le {self._fd(r['last'])}, alors que les données continuent jusqu'au {self._fd(r['last_cov'])}.", f"No activity since {self._fd(r['last'])}, although data continues through {self._fd(r['last_cov'])}.")})
        else:
            ev.append({"kind": "fin", "date": r["last_cov"], "title": tr("Fin des données", "End of data"),
                       "text": tr(f"L'export s'arrête le {self._fd(r['last_cov'])} : la suite n'est pas connue.", f"The export ends on {self._fd(r['last_cov'])}: later activity is unknown.")})
        ev.sort(key=lambda e: e["date"])
        return ev

    def _status(self, r, iv):
        weeks = [x for x in r["weeks"] if x["v"] is not None]
        if not r["first"]:
            return {"kind": "vide", "text": tr("Aucune activité dans les exports.", "No activity in the exports.")}
        if r["uncertain"]:
            return {"kind": "incertain", "text": tr("Historique clairsemé : tendance non calculée", "Sparse history: no trend calculated")}
        if any(e["kind"] == "arret" for e in r["events"]):
            return {"kind": "arret", "text": tr(f"Arrêté depuis {fr_month(dt.date.fromisoformat(r['last']))}", f"Stopped since {fr_month(dt.date.fromisoformat(r['last']))}")}
        last13 = [x["v"] for x in weeks[-13:]]
        prev13 = [x["v"] for x in weeks[-26:-13]]
        if len(last13) < 6 or len(prev13) < 6:
            return {"kind": "court", "text": tr("Historique trop court pour une tendance", "History too short to establish a trend")}
        a, b = statistics.mean(prev13), statistics.mean(last13)
        end = fr_month(dt.date.fromisoformat(r["last_cov"]))
        t = compare(a, b)
        if t["kind"] is None:
            return {"kind": "hausse", "text": tr(f"Reprise sur les 3 derniers mois connus (jusqu'à {end})", f"Resumed in the last three known months (through {end})")}
        return {"kind": t["kind"], "text": tr(f"{t['text']} sur les 3 derniers mois connus (jusqu'à {end})", f"{t['text']} over the last three known months (through {end})"),
                "now": round(b, 2), "before": round(a, 2)}

    @staticmethod
    def _fd(d):
        x = dt.date.fromisoformat(d)
        return fr_date(d, lang=tr("fr", "en"))

    # ------------------------------------------------------------ API
    def overview(self):
        out = []
        for src in ENT:
            r = self.series(src)
            if not r or not r["first"]:
                continue
            vals = [x["s"] for x in r["weeks"] if x["s"] is not None]
            out.append({k: r[k] for k in ("src", "label", "what", "unit", "unit_label", "uncertain", "first", "last",
                                          "first_cov", "last_cov", "active_days", "status", "coverage")}
                       | {"spark": [[x["w"], x["s"], x["v"]] for x in r["weeks"]], "peak": max(vals) if vals else None,
                          "events": [e for e in r["events"] if e["kind"] in ("arret", "pause", "hausse", "baisse", "pic")]})
        return {"sources": out}

    def detail(self, src):
        r = self.series(src)
        if not r:
            raise KeyError(src)
        return r | {"years": self._years(src, r), "hours": self._hours(src), "weekdays": self._weekdays(src, r)}

    def _years(self, src, r):
        by = defaultdict(lambda: {"v": 0.0, "n": 0, "days": 0, "top": Counter(), "cov_weeks": 0})
        cfg = ENT[src]
        for d, s in self.stats.items():
            if src not in s["sources"]:
                continue
            y = by[d[:4]]
            y["v"] += cfg["measure"](s)
            y["n"] += cfg["count"](s)
            y["days"] += 1
            if src == "spotify":
                y["top"].update(s["sp_artists"])
            elif src == "netflix":
                y["top"].update(s["nf_series"])
            elif src == "prime":
                y["top"].update(s["pv_titles"])
        for x in r["weeks"]:
            if x["v"] is not None:
                by[x["w"][:4]]["cov_weeks"] += 1
        out = []
        for y in sorted(by):
            b = by[y]
            if not b["cov_weeks"]:
                continue
            out.append({"year": y, "per_week": round(b["v"] / b["cov_weeks"], 2), "count": b["n"], "days": b["days"],
                        "cov_weeks": b["cov_weeks"], "top": [t for t, _ in b["top"].most_common(3)],
                        "count_label": tr(cfg["count_label"], {"spotify":"tracks","netflix":"plays","prime":"plays","tiktok":"videos","youtube":"videos"}[src])})
        return out

    def _hours(self, src):
        h = [0] * 24
        for lst in self.m.events.values():
            for e in lst:
                if e["source"] == src and e["precision"] == "minute" and e["start"]:
                    h[int(e["start"][11:13])] += 1
        tot = sum(h)
        return [round(x / tot, 4) for x in h] if tot else None

    def _weekdays(self, src, r):
        cfg, tot, n = ENT[src], [0.0] * 7, [0] * 7
        iv = self._cov(src)
        for d, s in self.stats.items():
            if src in s["sources"]:
                tot[dt.date.fromisoformat(d).weekday()] += cfg["measure"](s)
        # nombre de jours couverts par jour de semaine, pour une moyenne honnête
        for s_, e_, _ in iv:
            d = s_
            while d <= e_:
                n[d.weekday()] += 1
                d += dt.timedelta(days=1)
        return [round(t / c, 3) if c else None for t, c in zip(tot, n)]
