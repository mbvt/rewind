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
JOURS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MOIS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
ORDER = ["bankin", "uber", "amazon", "netflix", "prime", "youtube", "tiktok", "spotify"]


def fr_date(d, year=True, weekday=False, lang="fr"):
    x = dt.date.fromisoformat(d)
    mois, jours = (MOIS_EN, JOURS_EN) if lang == "en" else (MOIS, JOURS)
    s = f"{'1er' if x.day == 1 and lang == 'fr' else x.day} {mois[x.month - 1]}" + (f" {x.year}" if year else "")
    return f"{jours[x.weekday()]} {s}" if weekday else s


def dur(minutes):
    minutes = int(round(minutes))
    if minutes < 60:
        return f"{minutes} min"
    h, m = divmod(minutes, 60)
    return f"{h} h {m:02d}" if m else f"{h} h"


def pl(n, word, plural=None):
    return f"{n} {word if n == 1 else (plural or word + 's')}"


def pct(x, lang="fr"):
    v = x * 100
    return ((f"{v:.1f}" if lang == "en" else f"{v:.1f}".replace(".", ",")) if v < 10 else str(round(v))) + " %"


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


def parts(s, lang="fr"):
    """Résumé d'une journée, source par source, du plus chronophage au moins chronophage.
    → [{source, text, minutes, estimated}] ; minutes = None quand la source ne mesure pas le temps."""
    p = []
    en = lang == "en"
    count = lambda n, fr, eng, fr_pl=None, en_pl=None: pl(n, eng, en_pl) if en else pl(n, fr, fr_pl)
    if s["bank_n"]:
        t = count(s["bank_var"], "dépense", "expense") if s["bank_var"] else count(s["bank_n"], "opération", "transaction")
        if s["share"]:
            t += f" · {pct(s['share'], lang)}" + (" of available margin" if en else " de la marge")
        p.append(("bankin", t, None, False))
    if s["rides"] or s["eats"]:
        t = []
        if s["rides"]:
            t.append(count(s["rides"], "trajet", "ride") + (f" · {dur(s['uber_min'])}" if s["uber_min"] >= 1 else ""))
        if s["eats"]:
            t.append(count(s["eats"], "commande Eats", "Eats order", "commandes Eats"))
        p.append(("uber", " + ".join(t), s["uber_min"] or None, False))
    if s["nf_n"]:
        top = s["nf_series"].most_common(1)[0][0]
        t = dur(s["nf_min"]) if s["nf_min"] >= 1 else count(s["nf_n"], "titre", "title")
        p.append(("netflix", f"{t} · {top}", s["nf_min"] or None, False))
    if s["pv_n"]:
        top = s["pv_titles"].most_common(1)[0][0]
        t = dur(s["pv_min"]) if s["pv_min"] >= 1 else count(s["pv_n"], "titre", "title")
        p.append(("prime", f"{t} · {top}", s["pv_min"] or None, False))
    if s["am_n"]:
        t = count(s["am_orders"], "commande", "order")
        p.append(("amazon", t + (f" · {count(s['am_n'], 'article', 'item')}" if s["am_n"] > s["am_orders"] else ""), None, False))
    if s["yt_n"]:
        p.append(("youtube", count(s["yt_n"], "vidéo", "video"), None, False))
    if s["tt_n"]:
        p.append(("tiktok", count(s["tt_n"], "vidéo", "video") + f" · ~{dur(s['tt_min'])}", s["tt_min"] or None, True))
    if s["sp_n"]:
        top = s["sp_artists"].most_common(1)
        p.append(("spotify", dur(s["sp_min"]) + (f" · {top[0][0]}" if top else ""), s["sp_min"] or None, False))
    p.sort(key=lambda x: (x[2] is None, -(x[2] or 0), ORDER.index(x[0])))
    return [{"source": a, "text": b, "minutes": round(m) if m else None, "estimated": e} for a, b, m, e in p]


def card(s, kicker, title, text=None, figure=None, figure_label=None, key=None, lang="fr"):
    ps = parts(s, lang)
    return {"id": key or f"{kicker}:{s['date']}", "kicker": kicker, "title": title,
            "text": text if text is not None else "", "date": s["date"], "when": fr_date(s["date"], weekday=True, lang=lang),
            "sources": [x for x in ORDER if x in s["sources"]], "figure": figure, "figure_label": figure_label,
            "parts": ps}


def day_card(s, kicker=None, lang="fr"):
    n = len(s["sources"])
    date = fr_date(s["date"], weekday=True, lang=lang)
    return card(s, kicker or pl(n, "source"), date[:1].upper() + date[1:], key=f"day:{s['date']}", lang=lang)


# ------------------------------------------------------------------ sections
def build(model, stats, today, lang="fr"):
    S = list(stats.values())
    sections = []
    en = lang == "en"

    def msg(fr, eng):
        return eng if en else fr

    def date(d, **kwargs):
        return fr_date(d, lang=lang, **kwargs)

    def c(s, kicker, title, text=None, figure=None, figure_label=None, key=None):
        # Display labels may be bilingual tuples; the French kicker remains the stable ID.
        def display(x):
            return msg(*x) if isinstance(x, tuple) else x
        original = kicker[0] if isinstance(kicker, tuple) else kicker
        return card(s, display(kicker), display(title), display(text), figure, display(figure_label),
                    key=key or f"{original}:{s['date']}", lang=lang)

    def add(key, title, blurb, cards):
        cards = [c for c in cards if c]
        if cards:
            sections.append({"key": key, "title": msg(*title) if isinstance(title, tuple) else title, "blurb": msg(*blurb) if isinstance(blurb, tuple) else blurb, "cards": cards})

    # --- Ce jour-là, les autres années
    md = today[5:]
    same = sorted((s for s in S if s["date"][5:] == md and s["date"] < today), key=lambda s: s["date"], reverse=True)
    add("today", (f"Un {date(today, year=False)}, les autres années", f"On {date(today, year=False)} in other years"),
        ("La même date, quand tes données en gardent une trace.", "The same date, whenever your data has a trace of it."),
        [c(s, (f"il y a {pl(int(today[:4]) - int(s['date'][:4]), 'an')}", f"{pl(int(today[:4]) - int(s['date'][:4]), 'year')} ago"), (date(s["date"], weekday=True) if en else date(s["date"], weekday=True).capitalize()),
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
    add("rich", ("Journées pleines", "Full days"), ("Celles où le plus de sources se recoupent : on peut presque les rejouer heure par heure.", "Days where the most sources overlap: you can almost replay them hour by hour."),
        [day_card(s, lang=lang) for s in rich])

    # --- Croisements
    cross = []
    sofa = [s for s in S if s["eats"] and (s["nf_min"] >= 90 or s["nf_n"] >= 3)]
    if sofa:
        b = max(sofa, key=lambda s: (s["nf_min"], s["nf_n"]))
        cross.append(c(b, ("Netflix + livraison", "Netflix + delivery"), ("Les soirées canapé", "Nights on the sofa"),
                          ("Un repas livré et au moins trois épisodes ou 1 h 30 de Netflix le même jour. La plus marquée :", "A delivered meal and at least three episodes or 90 minutes of Netflix on the same day. The most notable:"),
                          str(len(sofa)), ("soirées", "evenings")))
    def pick(lst):
        used = {c["date"] for c in cross}
        return max([s for s in lst if s["date"] not in used] or lst, key=lambda s: s["score"])
    late = [s for s in S if s["late_rides"]]
    if late:
        b = pick(late)
        cross.append(c(b, ("Uber après 23 h", "Uber after 11 pm"), ("Les retours tardifs", "Late returns"),
                          ("Des trajets commandés entre 23 h et 5 h. Celui qui a le plus de contexte autour :", "Rides booked between 11 pm and 5 am. The one with the most context:"),
                          str(sum(s["late_rides"] for s in late)), ("trajets de nuit", "night rides")))
    night = [s for s in S if len(s["night"]) >= 2]
    if night:
        b = pick(night)
        cross.append(c(b, ("Entre 2 h et 5 h", "Between 2 and 5 am"), ("Les nuits très courtes", "Very short nights"),
                          ("Au moins deux sources actives en pleine nuit, le même jour.", "At least two sources active in the early hours on the same day."), str(len(night)), ("nuits", "nights")))
    zero = [s for d, s in stats.items() if s["bank_n"] == 0 and len(s["sources"]) >= 2 and model.state("bankin", d) == "aucune"]
    zero += [s for s in S if s["bank_n"] and not s["bank_var"] and len(s["sources"]) >= 3]
    if zero:
        b = pick(zero)
        cross.append(c(b, ("Zéro dépense", "Zero spending"), ("Les journées sans rien dépenser", "Days without spending"),
                          ("Aucune dépense variable, mais de l'activité ailleurs. Par exemple :", "No variable spending, but activity elsewhere. For example:"), str(len(zero)), ("journées", "days")))
    used = {c["date"] for c in cross}
    heavy = sorted((s for s in S if s["share"] and s["share_ok"] and len(s["sources"]) >= 3 and s["date"] not in used),
                   key=lambda s: -s["share"])[:2]
    for s in heavy:
        cross.append(c(s, ("Dépense + contexte", "Spending + context"), ("Une grosse journée de dépenses", "A big spending day"),
                          ("Avec ce que tu faisais autour, ce jour-là.", "Alongside what you were doing that day."), pct(s["share"], lang), ("de la marge du mois", "of monthly available margin")))
    add("cross", ("Quand les sources se croisent", "When sources overlap"), ("Des motifs qui n'apparaissent qu'en superposant plusieurs exports.", "Patterns that emerge only when several exports overlap."), cross)

    # --- Records
    rec = []

    def best(key, cond=lambda s: True):
        c = [s for s in S if s[key] and cond(s)]
        return max(c, key=lambda s: s[key]) if c else None
    b = best("sp_min")
    if b:
        top = b["sp_artists"].most_common(1)
        rec.append(c(b, "Spotify", ("Ta plus longue journée d'écoute", "Your longest listening day"),
                        (pl(b["sp_n"], "track" if en else "titre") + ((f", especially {top[0][0]}." if en else f", surtout {top[0][0]}.") if top else ".")), dur(b["sp_min"]), ("d'écoute", "of listening")))
    b = best("nf_min")
    if b:
        top, n = b["nf_series"].most_common(1)[0]
        rec.append(c(b, "Netflix", ("Ton plus gros marathon", "Your biggest marathon"), (f"Including {pl(n, 'episode')} of {top}." if en else f"Dont {pl(n, 'épisode')} de {top}."), dur(b["nf_min"]), ("devant Netflix", "watching Netflix")))
    b = best("tt_n")
    if b:
        rec.append(c(b, "TikTok", ("Ta plus grosse journée de scroll", "Your biggest scrolling day"), ("Le record de vidéos vues en un jour.", "The record number of videos watched in one day."), str(b["tt_n"]), ("vidéos", "videos")))
    b = best("rides")
    if b and b["rides"] >= 3:
        rec.append(c(b, "Uber", (f"Le jour aux {b['rides']} trajets", f"The day with {b['rides']} rides"), (f"{round(b['km'], 1)} km in total." if en else f"{str(round(b['km'], 1)).replace('.', ',')} km au total.") if b["km"] else "", str(b["rides"]), ("trajets", "rides")))
    b = best("km")
    if b and b["km"] >= 5:
        rec.append(c(b, "Uber", ("Ta plus longue journée en Uber", "Your longest Uber day"), pl(b["rides"], "ride" if en else "trajet") + ".", (str(round(b["km"], 1)) if en else str(round(b["km"], 1)).replace(".", ",")), "km"))
    b = best("share", lambda s: s["share_ok"])
    if b:
        rec.append(c(b, ("Dépenses", "Spending"), ("La journée la plus lourde pour ta marge", "The day that used the most available margin"), (pl(b["bank_var"], "variable expense") + " that day." if en else pl(b["bank_var"], "dépense variable", "dépenses variables") + " ce jour-là."),
                        pct(b["share"], lang), ("de la marge du mois", "of monthly available margin")))
    b = best("yt_n")
    if b and b["yt_n"] >= 3:
        rec.append(c(b, "YouTube", ("Ta plus grosse journée YouTube", "Your biggest YouTube day"), "", str(b["yt_n"]), ("vidéos", "videos")))
    add("records", ("Records personnels", "Personal records"), ("Les extrêmes de chaque source. Ouvre-les pour voir ce qui se passait ce jour-là.", "The extremes for each source. Open them to see what happened that day."), rec)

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
        sound.append(c(s, y, a, (f"Your most-listened-to artist in {y}. The day you listened most: {dur(dm)}." if en else f"Ton artiste le plus écouté en {y}. Le jour où tu l'as le plus écouté : {dur(dm)}."),
                          dur(m), (f"d'écoute en {y}", f"of listening in {y}"), key=f"sound:{y}"))
    add("sound", ("Ta bande-son, année par année", "Your soundtrack, year by year"), ("L'artiste qui a dominé chaque année, et sa journée la plus intense.", "The artist that dominated each year, and their most intense day."), sound)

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
    add("series", ("Tes séries au long cours", "Your long-running series"), ("Les titres que tu as le plus lancés, et le jour où tu as le plus enchaîné.", "The titles you played most, and the day you watched the most."),
        [c(x["best"], "Netflix", name, (f"From {date(x['first'])} to {date(x['last'])}. Record: {pl(x['bn'], 'episode')} in one day." if en else f"Du {date(x['first'])} au {date(x['last'])}. Record : {pl(x['bn'], 'épisode')} en un jour."),
              str(x["n"]), ("lectures", "plays"), key=f"serie:{name}") for name, x in top if x["n"] >= 5])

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
            return c(s, kicker, title.format(mois=f"{(MOIS_EN if en else MOIS)[int(mo) - 1]} {y}"),
                        (f"Its highest-spending day: {pct(s['share'], lang)} of available margin." if en else f"Sa journée la plus dépensière : {pct(s['share'])} de la marge."), pct(ratio[ym], lang), ("de la marge utilisée", "of available margin used"), key=f"month:{ym}")
        hi, lo = max(ratio, key=ratio.get), min(ratio, key=ratio.get)
        bud.append(month_card(hi, ("Mois le plus serré", "Tightest month"), "{mois}"))
        if lo != hi:
            bud.append(month_card(lo, ("Mois le plus léger", "Lightest month"), "{mois}"))
    add("budget", ("Où tu en étais dans tes mois", "How your months went"), ("Tes dépenses variables rapportées à ta marge, sans afficher aucun montant.", "Your variable spending relative to your available margin, without displaying any amounts."), bud)
    return sections
