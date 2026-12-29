"""Sélection d'insights : des journées et des périodes qui « veulent dire quelque chose ».

Tout est déterministe et local. Aucun montant ne sort d'ici : seulement des durées, des nombres,
des pourcentages de marge et des libellés.
"""
from __future__ import annotations

import datetime as dt
from bisect import bisect_left
from collections import Counter, defaultdict

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
ORDER = ["bankin", "uber", "amazon", "netflix", "prime", "youtube", "tiktok", "spotify"]


def fr_date(d, year=True, weekday=False):
    x = dt.date.fromisoformat(d)
    s = f"{'1er' if x.day == 1 else x.day} {MOIS[x.month - 1]}" + (f" {x.year}" if year else "")
    return f"{JOURS[x.weekday()]} {s}" if weekday else s


def dur(minutes):
    minutes = int(round(minutes))
    if minutes < 60:
        return f"{minutes} min"
    h, m = divmod(minutes, 60)
    return f"{h} h {m:02d}" if m else f"{h} h"


def pl(n, word, plural=None):
    return f"{n} {word if n == 1 else (plural or word + 's')}"


def pct(x):
    v = x * 100
    return (f"{v:.1f}".replace(".", ",") if v < 10 else str(round(v))) + " %"


def series_of(title):
    return title.split(":")[0].strip() if ":" in title else title.strip()


def _minute_of(iso):
    return int(iso[11:13]) * 60 + int(iso[14:16])


# ------------------------------------------------------------------ statistiques par jour
def day_stats(model):
    """{date: stats} pour chaque jour ayant au moins une donnée."""
    out = {}
    for d in set(model.events) | set(model.ops_by_date):
        s = {"date": d, "sources": set(), "sp_min": 0.0, "sp_n": 0, "sp_artists": Counter(),
             "nf_min": 0.0, "nf_n": 0, "nf_series": Counter(), "tt_n": 0, "yt_n": 0,
             "pv_min": 0.0, "pv_n": 0, "pv_titles": Counter(), "am_n": 0, "am_orders": set(),
             "rides": 0, "km": 0.0, "eats": 0, "late_rides": 0, "night": set(),
             "bank_n": 0, "bank_var": 0, "share": None, "first": None, "last": None,
             "uber_min": 0.0, "tt_min": 0.0}
        tt_stamps = []
        for e in model.events.get(d, []):
            src = e["source"]
            s["sources"].add(src)
            if e["precision"] == "minute" and e["start"]:
                mn = _minute_of(e["start"])
                s["first"] = mn if s["first"] is None else min(s["first"], mn)
                s["last"] = mn if s["last"] is None else max(s["last"], mn)
                if 120 <= mn < 300:
                    s["night"].add(src)
            if src == "spotify":
                s["sp_min"] += e["meta"].get("ms", 0) / 60000
                s["sp_n"] += 1
                if e["subtitle"] and not e["meta"].get("podcast"):
                    s["sp_artists"][e["subtitle"]] += e["meta"].get("ms", 0) / 60000
            elif src == "netflix":
                s["nf_min"] += e["meta"].get("duration_s", 0) / 60
                s["nf_n"] += 1
                s["nf_series"][series_of(e["title"])] += 1
            elif src == "prime":
                s["pv_min"] += e["meta"].get("duration_s", 0) / 60
                s["pv_n"] += 1
                s["pv_titles"][series_of(e["title"])] += 1
            elif src == "amazon":
                s["am_n"] += 1
                s["am_orders"].add(e["meta"].get("order") or e["uid"])
            elif src == "tiktok":
                s["tt_n"] += 1
                if e["start"]:
                    tt_stamps.append(dt.datetime.fromisoformat(e["start"]))
            elif src == "youtube":
                s["yt_n"] += 1
            elif src == "uber":
                if e["kind"] == "ride":
                    s["rides"] += 1
                    s["km"] += e["meta"].get("km") or 0
                    if e["start"] and e["end"]:
                        s["uber_min"] += max(0.0, (dt.datetime.fromisoformat(e["end"]) - dt.datetime.fromisoformat(e["start"])).total_seconds() / 60)
                    mn = _minute_of(e["start"])
                    if mn >= 23 * 60 or mn < 5 * 60:
                        s["late_rides"] += 1
                else:
                    s["eats"] += 1
        s["am_orders"] = len(s["am_orders"])
        s["tt_min"] = _session_minutes(tt_stamps)
        ops = model.ops_by_date.get(d, [])
        if ops:
            s["sources"].add("bankin")
            s["bank_n"] = len(ops)
            var = [o for o in ops if o["kind"] == "variable"]
            s["bank_var"] = len(var)
            sh = [o["share"] for o in var if o.get("share") is not None]
            if sh:
                s["share"] = sum(sh)
        out[d] = s
    last_op = {}
    for d in model.ops_by_date:
        last_op[d[:7]] = max(last_op.get(d[:7], d), d)
    for d, s in out.items():      # un mois dont les opérations s'arrêtent avant la fin a une marge douteuse
        m = model.months.get(d[:7])
        s["share_ok"] = bool(m and m["status"] == "ok" and m["days"] - int(last_op[d[:7]][8:]) <= 3)
    _score(out)
    return out


def _session_minutes(stamps, gap=30):
    """TikTok ne donne que l'heure de chaque vidéo : durée estimée = somme des sessions (écart > 30 min = nouvelle session),
    plus 30 s pour la dernière vidéo de chaque session."""
    if not stamps:
        return 0.0
    stamps.sort()
    total, start, prev = 0.0, stamps[0], stamps[0]
    for t in stamps[1:] + [None]:
        if t is None or (t - prev).total_seconds() > gap * 60:
            total += (prev - start).total_seconds() / 60 + 0.5
            if t is not None:
                start = t
        if t is not None:
            prev = t
    return total


def _score(stats):
    """Richesse d'une journée : nombre de sources d'abord, intensité relative ensuite."""
    def ranks(key):
        vals = sorted(v[key] for v in stats.values() if v[key])
        return lambda x: (bisect_left(vals, x) + 1) / len(vals) if x and vals else 0.0
    r = {k: ranks(k) for k in ("sp_min", "nf_n", "pv_n", "am_n", "tt_n", "yt_n", "rides", "eats", "bank_var")}
    for s in stats.values():
        inten = sum(r[k](s[k]) for k in r)
        s["score"] = round(len(s["sources"]) * 10 + inten, 3)


def parts(s):
    """Résumé d'une journée, source par source, du plus chronophage au moins chronophage.
    → [{source, text, minutes, estimated}] ; minutes = None quand la source ne mesure pas le temps."""
    p = []
    if s["bank_n"]:
        t = pl(s["bank_var"], "dépense") if s["bank_var"] else pl(s["bank_n"], "opération")
        if s["share"]:
            t += f" · {pct(s['share'])} de la marge"
        p.append(("bankin", t, None, False))
    if s["rides"] or s["eats"]:
        t = []
        if s["rides"]:
            t.append(pl(s["rides"], "trajet") + (f" · {dur(s['uber_min'])}" if s["uber_min"] >= 1 else ""))
        if s["eats"]:
            t.append(pl(s["eats"], "commande Eats", "commandes Eats"))
        p.append(("uber", " + ".join(t), s["uber_min"] or None, False))
    if s["nf_n"]:
        top = s["nf_series"].most_common(1)[0][0]
        t = dur(s["nf_min"]) if s["nf_min"] >= 1 else pl(s["nf_n"], "titre")
        p.append(("netflix", f"{t} · {top}", s["nf_min"] or None, False))
    if s["pv_n"]:
        top = s["pv_titles"].most_common(1)[0][0]
        t = dur(s["pv_min"]) if s["pv_min"] >= 1 else pl(s["pv_n"], "titre")
        p.append(("prime", f"{t} · {top}", s["pv_min"] or None, False))
    if s["am_n"]:
        t = pl(s["am_orders"], "commande")
        p.append(("amazon", t + (f" · {pl(s['am_n'], 'article')}" if s["am_n"] > s["am_orders"] else ""), None, False))
    if s["yt_n"]:
        p.append(("youtube", pl(s["yt_n"], "vidéo"), None, False))
    if s["tt_n"]:
        p.append(("tiktok", pl(s["tt_n"], "vidéo") + f" · ~{dur(s['tt_min'])}", s["tt_min"] or None, True))
    if s["sp_n"]:
        top = s["sp_artists"].most_common(1)
        p.append(("spotify", dur(s["sp_min"]) + (f" · {top[0][0]}" if top else ""), s["sp_min"] or None, False))
    p.sort(key=lambda x: (x[2] is None, -(x[2] or 0), ORDER.index(x[0])))
    return [{"source": a, "text": b, "minutes": round(m) if m else None, "estimated": e} for a, b, m, e in p]


def card(s, kicker, title, text=None, figure=None, figure_label=None, key=None):
    ps = parts(s)
    return {"id": key or f"{kicker}:{s['date']}", "kicker": kicker, "title": title,
            "text": text if text is not None else "", "date": s["date"], "when": fr_date(s["date"], weekday=True),
            "sources": [x for x in ORDER if x in s["sources"]], "figure": figure, "figure_label": figure_label,
            "parts": ps}


def day_card(s, kicker=None):
    n = len(s["sources"])
    return card(s, kicker or pl(n, "source"), fr_date(s["date"], weekday=True).capitalize(), key=f"day:{s['date']}")


# ------------------------------------------------------------------ sections
def build(model, stats, today):
    S = list(stats.values())
    sections = []

    def add(key, title, blurb, cards):
        cards = [c for c in cards if c]
        if cards:
            sections.append({"key": key, "title": title, "blurb": blurb, "cards": cards})

    # --- Ce jour-là, les autres années
    md = today[5:]
    same = sorted((s for s in S if s["date"][5:] == md and s["date"] < today), key=lambda s: s["date"], reverse=True)
    add("today", f"Un {fr_date(today, year=False)}, les autres années",
        "La même date, quand tes données en gardent une trace.",
        [card(s, f"il y a {pl(int(today[:4]) - int(s['date'][:4]), 'an')}", fr_date(s["date"], weekday=True).capitalize(),
              key=f"today:{s['date']}") for s in same[:6]])

    # --- Journées pleines : le plus de sources qui se recoupent
    rich, per_year = [], Counter()
    for s in sorted(S, key=lambda s: -s["score"]):
        y = s["date"][:4]
        if len(s["sources"]) >= 3 and per_year[y] < 2:
            per_year[y] += 1
            rich.append(s)
        if len(rich) == 6:
            break
    add("rich", "Journées pleines", "Celles où le plus de sources se recoupent : on peut presque les rejouer heure par heure.",
        [day_card(s) for s in rich])

    # --- Croisements
    cross = []
    sofa = [s for s in S if s["eats"] and (s["nf_min"] >= 90 or s["nf_n"] >= 3)]
    if sofa:
        b = max(sofa, key=lambda s: (s["nf_min"], s["nf_n"]))
        cross.append(card(b, "Netflix + livraison", "Les soirées canapé",
                          "Un repas livré et au moins trois épisodes ou 1 h 30 de Netflix le même jour. La plus marquée :",
                          str(len(sofa)), "soirées"))
    def pick(lst):
        used = {c["date"] for c in cross}
        return max([s for s in lst if s["date"] not in used] or lst, key=lambda s: s["score"])
    late = [s for s in S if s["late_rides"]]
    if late:
        b = pick(late)
        cross.append(card(b, "Uber après 23 h", "Les retours tardifs",
                          "Des trajets commandés entre 23 h et 5 h. Celui qui a le plus de contexte autour :",
                          str(sum(s["late_rides"] for s in late)), "trajets de nuit"))
    night = [s for s in S if len(s["night"]) >= 2]
    if night:
        b = pick(night)
        cross.append(card(b, "Entre 2 h et 5 h", "Les nuits très courtes",
                          "Au moins deux sources actives en pleine nuit, le même jour.", str(len(night)), "nuits"))
    zero = [s for d, s in stats.items() if s["bank_n"] == 0 and len(s["sources"]) >= 2 and model.state("bankin", d) == "aucune"]
    zero += [s for s in S if s["bank_n"] and not s["bank_var"] and len(s["sources"]) >= 3]
    if zero:
        b = pick(zero)
        cross.append(card(b, "Zéro dépense", "Les journées sans rien dépenser",
                          "Aucune dépense variable, mais de l'activité ailleurs. Par exemple :", str(len(zero)), "journées"))
    used = {c["date"] for c in cross}
    heavy = sorted((s for s in S if s["share"] and s["share_ok"] and len(s["sources"]) >= 3 and s["date"] not in used),
                   key=lambda s: -s["share"])[:2]
    for s in heavy:
        cross.append(card(s, "Dépense + contexte", "Une grosse journée de dépenses",
                          "Avec ce que tu faisais autour, ce jour-là.", pct(s["share"]), "de la marge du mois"))
    add("cross", "Quand les sources se croisent", "Des motifs qui n'apparaissent qu'en superposant plusieurs exports.", cross)

    # --- Records
    rec = []

    def best(key, cond=lambda s: True):
        c = [s for s in S if s[key] and cond(s)]
        return max(c, key=lambda s: s[key]) if c else None
    b = best("sp_min")
    if b:
        top = b["sp_artists"].most_common(1)
        rec.append(card(b, "Spotify", "Ta plus longue journée d'écoute",
                        f"{pl(b['sp_n'], 'titre')}" + (f", surtout {top[0][0]}." if top else "."), dur(b["sp_min"]), "d'écoute"))
    b = best("nf_min")
    if b:
        top, n = b["nf_series"].most_common(1)[0]
        rec.append(card(b, "Netflix", "Ton plus gros marathon", f"Dont {pl(n, 'épisode')} de {top}.", dur(b["nf_min"]), "devant Netflix"))
    b = best("tt_n")
    if b:
        rec.append(card(b, "TikTok", "Ta plus grosse journée de scroll", "Le record de vidéos vues en un jour.", str(b["tt_n"]), "vidéos"))
    b = best("rides")
    if b and b["rides"] >= 3:
        rec.append(card(b, "Uber", f"Le jour aux {b['rides']} trajets", f"{str(round(b['km'], 1)).replace('.', ',')} km au total." if b["km"] else "", str(b["rides"]), "trajets"))
    b = best("km")
    if b and b["km"] >= 5:
        rec.append(card(b, "Uber", "Ta plus longue journée en Uber", pl(b["rides"], "trajet") + ".", str(round(b["km"], 1)).replace(".", ","), "km"))
    b = best("share", lambda s: s["share_ok"])
    if b:
        rec.append(card(b, "Dépenses", "La journée la plus lourde pour ta marge", pl(b["bank_var"], "dépense variable", "dépenses variables") + " ce jour-là.",
                        pct(b["share"]), "de la marge du mois"))
    b = best("yt_n")
    if b and b["yt_n"] >= 3:
        rec.append(card(b, "YouTube", "Ta plus grosse journée YouTube", "", str(b["yt_n"]), "vidéos"))
    add("records", "Records personnels", "Les extrêmes de chaque source. Ouvre-les pour voir ce qui se passait ce jour-là.", rec)

    # --- Bande-son, année par année
    by_year = defaultdict(Counter)
    best_day = {}
    for s in S:
        y = s["date"][:4]
        for a, m in s["sp_artists"].items():
            by_year[y][a] += m
            if m > best_day.get((y, a), (0, None))[0]:
                best_day[(y, a)] = (m, s)
    sound = []
    for y in sorted(by_year, reverse=True):
        a, m = by_year[y].most_common(1)[0]
        if m < 30:
            continue
        dm, s = best_day[(y, a)]
        sound.append(card(s, y, a, f"Ton artiste le plus écouté en {y}. Le jour où tu l'as le plus écouté : {dur(dm)}.",
                          dur(m), f"d'écoute en {y}", key=f"sound:{y}"))
    add("sound", "Ta bande-son, année par année", "L'artiste qui a dominé chaque année, et sa journée la plus intense.", sound)

    # --- Séries
    ser = defaultdict(lambda: {"n": 0, "first": "9", "last": "0", "best": None, "bn": 0})
    for s in S:
        for name, n in s["nf_series"].items():
            x = ser[name]
            x["n"] += n
            x["first"], x["last"] = min(x["first"], s["date"]), max(x["last"], s["date"])
            if n > x["bn"]:
                x["bn"], x["best"] = n, s
    top = sorted(ser.items(), key=lambda kv: -kv[1]["n"])[:6]
    add("series", "Tes séries au long cours", "Les titres que tu as le plus lancés, et le jour où tu as le plus enchaîné.",
        [card(x["best"], "Netflix", name, f"Du {fr_date(x['first'])} au {fr_date(x['last'])}. Record : {pl(x['bn'], 'épisode')} en un jour.",
              str(x["n"]), "lectures", key=f"serie:{name}") for name, x in top if x["n"] >= 5])

    # --- Budget : les mois par rapport à la marge
    bud = []
    reliable = {s["date"][:7] for s in S if s.get("share_ok")}
    ok = [(ym, m) for ym, m in model.months.items() if m["status"] == "ok" and m["complete"] and ym in reliable]
    if len(ok) >= 2:
        ratio = {ym: sum(m["daily"]) / m["margin"] for ym, m in ok}

        def month_card(ym, kicker, title):
            days = [s for s in S if s["date"][:7] == ym and s["share"]]
            if not days:
                return None
            s = max(days, key=lambda s: s["share"])
            y, mo = ym.split("-")
            return card(s, kicker, title.format(mois=f"{MOIS[int(mo) - 1]} {y}"),
                        f"Sa journée la plus dépensière : {pct(s['share'])} de la marge.", pct(ratio[ym]), "de la marge utilisée", key=f"month:{ym}")
        hi, lo = max(ratio, key=ratio.get), min(ratio, key=ratio.get)
        bud.append(month_card(hi, "Mois le plus serré", "{mois}"))
        if lo != hi:
            bud.append(month_card(lo, "Mois le plus léger", "{mois}"))
    add("budget", "Où tu en étais dans tes mois", "Tes dépenses variables rapportées à ta marge, sans afficher aucun montant.", bud)
    return sections
