"""Modèle en mémoire : couverture, opérations, mois, événements. Construit les réponses de l'API.

Règle de confidentialité : AUCUN montant ne sort de ce module (ni clé « amount », ni valeur en euros).
Seuls sortent des pourcentages, des durées, des nombres d'événements et des libellés.
"""
from __future__ import annotations

from .i18n import tr, is_en, import_note

import datetime as dt
import json
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from . import engine
from . import insights
from . import personnes
from .usage import Usage
from .top10 import Top10
from . import __version__
from .db import connect
from .util import prev_month_same_day

SOURCES = {
    "bankin": ("Dépenses", "Bankin'"),
    "uber": ("Trajets & repas", "Uber"),
    "netflix": ("Visionnages", "Netflix"),
    "prime": ("Visionnages", "Prime Video"),
    "amazon": ("Achats", "Amazon"),
    "youtube": ("Visionnages", "YouTube"),
    "tiktok": ("Visionnages", "TikTok"),
    "spotify": ("Écoutes", "Spotify"),
}
IMPORT_TO_SOURCE = {"bankin": "bankin", "netflix_full": "netflix", "netflix_simple": "netflix", "spotify": "spotify",
                    "uber": "uber", "tiktok": "tiktok", "youtube": "youtube", "prime_video": "prime", "amazon_orders": "amazon"}
SESSION_GAP_MIN = 30
_MONEY = __import__("re").compile(r"\d[\d\s.,]*\s?(€|EUR\b)|(€|\bEUR)\s?\d[\d.,]*", __import__("re").I)


def clean(s):
    """Aucun montant visible, même dans un libellé ou un titre de vidéo (« … 4€ … » → « … ··€ … »)."""
    return _MONEY.sub("··€", s) if s else s


def hhmm(iso):
    return iso[11:16] if iso else None


class Model:
    def __init__(self, cfg, vue=None):
        self.cfg = cfg
        self.vue = vue or personnes.MOI
        self.bank_cfg = engine.bank_cfg(cfg)
        con = connect(Path(cfg["_root"]) / cfg.get("db", "data/rewind.db"))
        self.imports = [dict(r) for r in con.execute("SELECT * FROM imports ORDER BY source, cov_start")]
        self._load_coverage()
        raw = [dict(r) for r in con.execute("SELECT * FROM bank_raw")]
        self._load_bank(raw)
        full_end = max([i["cov_end"] for i in self.imports if i["source"] == "netflix_full"], default=None)
        self.events = defaultdict(list)
        priv = {r["uid"]: r["amount"] for r in con.execute("SELECT * FROM event_private")}
        member = defaultdict(set)
        for r in con.execute("SELECT uid, import_id FROM event_imports"):
            member[r["uid"]].add(r["import_id"])
        auth = self._event_authority()
        self.superseded = Counter()
        # profils et personnes : tout est en base ; la vue (« Moi » par défaut) dit quelles personnes sont affichées
        self.attrib = personnes.Attribution(cfg)
        try:
            self.vue_keep = personnes.vue_ids(self.vue, self.attrib)  # None = tout le foyer
        except ValueError:                                            # personne supprimée entre-temps : retour à « Moi »
            self.vue, self.vue_keep = personnes.MOI, {personnes.MOI}
        self.profiles = defaultdict(Counter)        # source → profil → visionnages (pour « Hypothèses » : nombres seulement)
        self.hidden_profiles = Counter()            # source → visionnages d'autres personnes, masqués dans cette vue
        self.partage = []                           # tous les visionnages et écoutes des comptes partageables, toutes personnes
        for r in con.execute("SELECT * FROM events ORDER BY date, start"):
            e = dict(r)
            imps = member.get(e["uid"]) or {e["import_id"]}
            fam = self._imp[e["import_id"]]["source"]
            a = auth(fam, e["date"])
            if a is not None and not (imps & a):
                self.superseded[fam] += 1          # remplacé par un export plus récent qui couvre ce jour
                continue
            e["meta"] = json.loads(e["meta"] or "{}")
            # l'export Netflix complet (profils, heures, durées) prime sur le CSV simple là où ils se chevauchent
            if e["meta"].get("variant") == "simple" and full_end and e["date"] <= full_end:
                continue
            if e["source"] in personnes.SOURCES:
                e["qui"] = self.attrib.qui(e)
                if e["meta"].get("profile") is not None:
                    self.profiles[e["source"]][e["meta"]["profile"]] += 1
                self.partage.append(e)
                if self.vue_keep is not None and e["qui"] not in self.vue_keep:
                    self.hidden_profiles[e["source"]] += 1
                    continue
            e["_amount"] = priv.get(e["uid"])
            self.events[e["date"]].append(e)
        top10_rows = [dict(r) for r in con.execute("SELECT * FROM top10")]
        con.close()
        self._counts()
        self.stats_day = insights.day_stats(self)
        self.days_sorted = sorted(self.stats_day)
        self._home = {}
        self.usage = Usage(self)
        # Top 10 Netflix : classement public par pays, rapproché localement de chaque visionnage
        self.top10 = Top10(cfg, top10_rows, [e for lst in self.events.values() for e in lst if e["source"] == "netflix"], clean)
        self._abos = None
        self._recherche = None

    def recherche(self):
        """Index de recherche (titres, artistes), construit à la première recherche."""
        if self._recherche is None:
            from .recherche import Recherche
            self._recherche = Recherche(self, clean)
        return self._recherche

    def abonnements(self):
        """Couche « Abonnements », recalculée quand abonnements.json change (sans recharger la base)."""
        from .abonnements import Abonnements, stamp
        s = (stamp(self.cfg), is_en())
        if self._abos is None or self._abos[0] != s:
            self._abos = (s, Abonnements(self.cfg, self))
        return self._abos[1]

    # ------------------------------------------------------------ chargement
    def _event_authority(self):
        """Pour une famille d'export et une date : les imports du lot le plus récent qui couvre cette date."""
        self._imp = {i["id"]: i for i in self.imports}
        lots = defaultdict(lambda: defaultdict(lambda: {"ids": set(), "cov": [], "date": ""}))
        for i in self.imports:
            if i["source"] == "bankin" or not i["cov_start"]:
                continue
            b = lots[i["source"]][i.get("batch") or f"#{i['id']}"]
            b["ids"].add(i["id"])
            b["cov"].append((i["cov_start"], i["cov_end"]))
            b["date"] = max(b["date"], i.get("export_date") or "")
        ranked = {f: sorted(v.values(), key=lambda b: b["date"], reverse=True) for f, v in lots.items()}
        cache = {}

        def auth(fam, d):
            k = (fam, d)
            if k not in cache:
                lst = ranked.get(fam, [])
                cache[k] = next((b["ids"] for b in lst if any(s <= d <= e for s, e in b["cov"])), None) if len(lst) > 1 else None
            return cache[k]
        return auth

    def _load_coverage(self):
        cov = defaultdict(list)
        full_end = max([i["cov_end"] for i in self.imports if i["source"] == "netflix_full"], default=None)
        for i in self.imports:
            if not i["cov_start"]:
                continue
            s, e = i["cov_start"], i["cov_end"]
            if i["source"] == "netflix_simple" and full_end:
                s = max(s, (dt.date.fromisoformat(full_end) + dt.timedelta(days=1)).isoformat())
            if s <= e:
                cov[IMPORT_TO_SOURCE[i["source"]]].append((s, e, i["certainty"]))
        self.cov = dict(cov)
        self.bank_cov = [(s, e) for s, e, _ in self.cov.get("bankin", [])]

    def _load_bank(self, raw):
        imps = {i["id"]: i for i in self.imports if i["source"] == "bankin"}
        ops, self.bank_report = engine.reconcile_bank(raw, {k: {"export_date": v.get("export_date"), "cov_start": v["cov_start"],
                                                                 "cov_end": v["cov_end"]} for k, v in imps.items()})
        self.n_bank_raw = len(raw)
        for o in ops:
            o["kind"] = engine.classify(o, self.bank_cfg)
        engine.pair_internal(ops, self.bank_cfg)
        self.ops = ops
        self.months = engine.build_months(ops, self.bank_cov, self.bank_cfg)
        self.stats = engine.share_stats(ops, self.months, self.bank_cfg["min_share_n"])
        self.ops_by_date = defaultdict(list)
        for o in ops:
            self.ops_by_date[o["date"]].append(o)

    def _counts(self):
        c = defaultdict(Counter)
        for d, lst in self.events.items():
            for e in lst:
                c[d][e["source"]] += 1
        for d, lst in self.ops_by_date.items():
            c[d]["bankin"] += len(lst)
        self.day_counts = c

    # ------------------------------------------------------------ couverture
    def state(self, source, date):
        n = self.day_counts.get(date, {}).get(source, 0)
        if n:
            return "activite"
        for s, e, cert in self.cov.get(source, []):
            if s <= date <= e:
                return "aucune_incertaine" if cert != "certaine" else "aucune"
        return "non_couvert"

    # ------------------------------------------------------------ API : méta
    def meta(self):
        kinds = Counter(o["kind"] for o in self.ops)
        months = []
        for ym, m in self.months.items():
            k = Counter(o["kind"] for o in self.ops if o["date"][:7] == ym)
            months.append({"ym": ym, "complete": m["complete"], "status": m["status"],
                           "text": engine.status_text(m["status"]), "n_accounts": len(m["accounts"]),
                           "n_ops": sum(k.values()), "n_income_ops": m["n_income"], "n_fixed_ops": k["fixed"],
                           "n_transfers": k["transfer_internal"], "n_external": k["transfer_external"]})
        unpaired = sum(1 for o in self.ops if o["kind"] == "transfer_internal" and o["paired"] is False)
        b = self.bank_cfg
        spend_days = sorted(d for d in self.ops_by_date if self.months[d[:7]]["status"] == "ok")
        default = None
        if spend_days:
            ym = max({d[:7] for d in spend_days})
            cand = [d for d in self.day_counts if d[:7] == ym]
            default = max(cand, key=lambda d: (sum(self.day_counts[d].values()), d))
        return {
            "app": "rewind",                       # permet à `serve` de reconnaître un Rewind déjà lancé
            "version": __version__,
            "default_date": default,
            "sources": {k: {"group": tr(v[0], {"bankin": "Spending", "uber": "Rides & meals", "netflix": "Viewings", "prime": "Viewings", "amazon": "Orders", "youtube": "Viewings", "tiktok": "Viewings", "spotify": "Listening"}[k]), "label": v[1],
                            "coverage": [{"start": s, "end": e, "certainty": c} for s, e, c in self.cov.get(k, [])]}
                        for k, v in SOURCES.items()},
            "imports": [{"source": i["source"], "file": Path(i["path"]).name, "start": i["cov_start"], "end": i["cov_end"],
                         "export_date": i.get("export_date"), "certainty": i["certainty"], "rows": i["n_rows"], "note": import_note(i["note"]),
                         "reconciliation": self.bank_report.get(i["id"]) if i["source"] == "bankin" else None}
                        for i in self.imports],
            "superseded_events": dict(self.superseded),
            # nombres seulement : les noms des profils n'apparaissent pas ici (seulement dans « Qui regarde ? »)
            "profiles": {src: {"n": len(c), "hidden_events": self.hidden_profiles.get(src, 0),
                               "filtered": bool(self.hidden_profiles.get(src))}
                         for src, c in self.profiles.items()},
            "vue": {"id": self.vue, "nom": tr("Tout le foyer", "Entire household") if self.vue == personnes.FOYER else self._person_label(self.vue),
                    "masques": dict(self.hidden_profiles)},
            "personnes": [{"id": p["id"], "nom": self._person_label(p["id"])} for p in self.attrib.personnes()],
            "top10": {"available": self.top10.available},
            "abonnements": {"n": len(self.abonnements().decl)},
            "months": months,
            "assumptions": {
                "kinds": {k: {"label": engine.kind_label(k), "categories": [list(x) for x in b.get(k, [])],
                              "n_ops": kinds.get(k, 0)}
                          for k in ("income", "income_maybe", "fixed", "transfer_internal", "transfer_external", "refund", "excluded")},
                "variable_note": tr("toute autre sortie d'argent est une dépense variable", "any other outflow is a variable expense"),
                "include_maybe_income": b["include_maybe_income"],
                "include_external_transfers": b["include_external_transfers"],
                "reserve_active": bool(b["reserve_per_month"]),
                "transfers_unpaired": unpaired,
                "bank_ops_deduplicated": self.n_bank_raw - len(self.ops),
                "notes": [
                    tr("100 % = revenus du mois − charges fixes, base calculée sur le mois complet.", "100% = monthly income minus fixed expenses, calculated over the complete month."),
                    tr("Seuls les mois antérieurs complets, à marge positive connue et au même périmètre de comptes entrent dans la médiane (un compte compte s’il porte au moins 10 % des opérations de dépense du mois).", "Only prior complete months with a known positive margin and matching account scope enter the median (an account counts if it carries at least 10% of that month's spending transactions)."),
                    tr("Un mois où le jour n'existe pas (31 en février) est exclu de la comparaison.", "A month without that calendar day (31 February, for example) is excluded."),
                    tr("Les virements sortants vers des tiers ne sont pas des achats : exclus des dépenses variables tant que vous ne les confirmez pas.", "Outgoing transfers to third parties are not purchases; excluded from variable spending until you confirm them."),
                    tr("Les remboursements sont déduits des dépenses variables du jour où ils arrivent.", "Refunds are deducted from variable spending on the day they arrive."),
                    tr("Netflix : l'export complet (profil, heure) prime sur le CSV simple (date seule) là où ils se chevauchent.", "Netflix: the full export (profile, time) takes precedence over the simple CSV (date only) where they overlap."),
                    tr("TikTok : heures supposées en UTC. YouTube : couverture incertaine (historique clairsemé).", "TikTok: times assumed UTC. YouTube: uncertain coverage (sparse history)."),
                    tr("Uber : le paiement est déjà dans Bankin' ; il n'est jamais ajouté une seconde fois.", "Uber: payment is already in Bankin’; it is never added twice."),
                    tr("Amazon : une commande est un événement, pas une dépense ; son paiement n'est compté que s'il est dans Bankin'.", "Amazon: an order is an event, not an expense; payment counts only if it is in Bankin’."),
                ],
            },
        }

    def frise(self):
        return {d: dict(c) for d, c in sorted(self.day_counts.items())}

    # ------------------------------------------------------------ personnes
    def _person_label(self, pid):
        if pid == personnes.MOI and self.attrib.nom(pid) == "Moi":
            return tr(self.attrib.nom(pid), "Me")
        if pid == personnes.AUTRES:
            return tr(self.attrib.nom(pid), "Other profiles")
        return self.attrib.nom(pid)

    def _qui_ev(self, g):
        """Ce dont le bouton « Ce n'est pas moi » a besoin : la personne actuelle, les visionnages concernés, et de quoi
        proposer une règle (série ou artiste, appareil, profil)."""
        qui = Counter(x.get("qui", personnes.MOI) for x in g).most_common(1)[0][0]
        dev = Counter(x["meta"].get("device") for x in g if x["meta"].get("device")).most_common(1)
        ser = Counter(personnes.serie(x) for x in g if personnes.serie(x)).most_common(1)
        prof = {x["meta"].get("profile") for x in g} - {None}
        out = {"qui": qui, "qui_nom": self._person_label(qui), "uids": [x["uid"] for x in g]}
        if dev:
            out["appareil"] = dev[0][0]
        if ser:
            out["serie"] = ser[0][0]
        if len(prof) == 1:
            out["profil"] = prof.pop()
        return out

    def qui_regarde(self):
        """Écran « Qui regarde ? » : profils et appareils détectés, avec leur volume, leur période et leur personne.
        C'est le seul endroit où les noms de profils sont envoyés au navigateur."""
        doc, at = self.attrib.doc, self.attrib
        prof, dev, per = defaultdict(dict), defaultdict(dict), defaultdict(Counter)
        for e in self.partage:
            src, m = e["source"], e["meta"]
            per[e["qui"]][src] += 1
            for bucket, k in ((prof, m.get("profile")), (dev, m.get("device"))):
                if k is None or k == "":
                    continue
                x = bucket[src].setdefault(k, {"n": 0, "du": e["date"], "au": e["date"], "qui": Counter()})
                x["n"] += 1
                x["du"], x["au"] = min(x["du"], e["date"]), max(x["au"], e["date"])
                x["qui"][e["qui"]] += 1

        def rows(bucket, mapped=None):
            out = {}
            for src, d in bucket.items():
                out[src] = sorted(({"nom": k, "n": v["n"], "du": v["du"], "au": v["au"],
                                    "personne": (mapped or {}).get(src, {}).get(k),
                                    "repartition": [{"id": q, "nom": self._person_label(q), "n": n} for q, n in v["qui"].most_common()]}
                                   for k, v in d.items()), key=lambda r: -r["n"])
            return out
        regles = []
        for r in doc["regles"]:
            n = sum(1 for e in self.partage if personnes.correspond(r, e))
            regles.append(dict(r, n=n, personne_nom=self._person_label(r["personne"])))
        exc = Counter(doc["exceptions"].values())
        return {"personnes": [dict(p, nom=self._person_label(p["id"]), n=dict(per.get(p["id"], {})), exceptions=exc.get(p["id"], 0)) for p in at.personnes()],
                "profils": rows(prof, doc["profils"]), "appareils": rows(dev), "regles": regles,
                "netflix_profiles": bool(self.cfg.get("netflix_profiles")),
                "sources": {s: SOURCES[s][1] for s in personnes.SOURCES if s in SOURCES}}

    def apercu_regle(self, regle):
        """Combien de visionnages une règle toucherait, et combien changeraient de personne, avant de l'enregistrer."""
        ids = {p["id"] for p in self.attrib.doc["personnes"]}
        r = personnes.valider_regle(regle, ids)
        hit = [e for e in self.partage if personnes.correspond(r, e)]
        change = [e for e in hit if e["qui"] != r["personne"] and e["uid"] not in self.attrib.exc]
        ex = Counter(personnes.serie(e) for e in hit).most_common(3)
        return {"n": len(hit), "changent": len(change), "exemples": [k for k, _ in ex],
                "du": min((e["date"] for e in hit), default=None), "au": max((e["date"] for e in hit), default=None)}

    # ------------------------------------------------------------ API : un jour
    def day(self, date, lang="fr"):
        dt.date.fromisoformat(date)
        timed, anyday, types = [], [], {}
        # --- dépenses (Bankin') : précision jour uniquement
        for o in self.ops_by_date.get(date, []):
            st = self.stats[(o["key"], o["occ"])]
            ev = {"id": f"b:{o['key']}:{o['occ']}", "source": "bankin", "kind": "spend", "precision": "day",
                  "time": None, "end": None, "title": clean(o["description"]), "subtitle": clean(o["subcategory"]),
                  "bank_kind": o["kind"], "bank_kind_label": engine.kind_label(o["kind"]),
                  "raw_category": o["category"], "raw_subcategory": o["subcategory"],
                  "badges": []}
            if o["kind"] == "variable":
                ev.update(share=st["share"], median_share=st["median_share"], n_median=st["n_median"])
                types["sub:" + o["subcategory"]] = o["subcategory"]
            if o["kind"] == "transfer_internal" and o.get("paired") is False:
                ev["badges"].append(tr("virement interne non apparié", "unmatched internal transfer"))
            if o.get("requalified"):
                ev["badges"].append(tr("requalifié par appariement", "reclassified by reconciliation"))
            anyday.append(ev)
        # --- autres sources
        buckets = defaultdict(list)
        for e in self.events.get(date, []):
            buckets[e["source"]].append(e)
        for src, lst in buckets.items():
            types["src:" + src] = SOURCES[src][1]
            if src == "spotify":
                timed += self._sessions(lst, "spotify", "listen", tr("Écoute", "Listening"), tr("titre", "track"))
            elif src == "tiktok":
                timed += self._sessions(lst, "tiktok", "scroll", "TikTok", tr("vidéo", "video"))
            else:
                for e in lst:
                    ev = {"id": "e:" + e["uid"], "source": src, "kind": e["kind"], "precision": e["precision"],
                          "time": hhmm(e["start"]), "end": hhmm(e["end"]), "title": clean(e["title"]),
                          "subtitle": clean(e["subtitle"]), "badges": []}
                    if is_en() and src == "uber" and e["kind"] == "ride" and ev["title"].startswith("Trajet Uber ("):
                        ev["title"] = "Uber ride (" + ev["title"][len("Trajet Uber ("):]
                    if is_en() and src == "amazon" and ev["subtitle"].startswith("Commande Amazon"):
                        ev["subtitle"] = ev["subtitle"].replace("Commande Amazon", "Amazon order", 1)
                        ev["subtitle"] = ev["subtitle"].replace(" exemplaires", " copies")
                    if e["meta"].get("duration_s"):
                        ev["minutes"] = round(e["meta"]["duration_s"] / 60)
                    if e["meta"].get("km"):
                        ev["km"] = e["meta"]["km"]
                    if src == "uber":
                        ev["badges"].append(self._uber_badge(e))
                    if src == "amazon":
                        b = self._amazon_badge(e, lst)
                        if b:
                            ev["badges"].append(b)
                    if src == "netflix" and self.top10.available:
                        ev["top10"] = self.top10.badge(e["uid"])
                    if src in personnes.SOURCES:
                        ev.update(self._qui_ev([e]))
                    f = self.recherche().fiche_of(e["uid"])
                    if f:
                        ev["fiche"] = f
                    (timed if e["precision"] == "minute" else anyday).append(ev)
        timed.sort(key=lambda x: (x["time"] or "", x["id"]))
        covs = {s: self.state(s, date) for s in SOURCES}
        pos = engine.position(self.months, date)
        if pos.get("mine"):
            pos["mine_day"] = pos["mine"][int(date[8:10]) - 1]
        st = self.stats_day.get(date)
        return {
            "date": date, "weekday": tr(["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"], ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])[dt.date.fromisoformat(date).weekday()],
            "coverage": covs,
            "timed": timed, "any_day": anyday,
            "types": [{"key": k, "label": v} for k, v in sorted(types.items())],
            "position": pos,
            "prev_month_date": prev_month_same_day(date),
            "summary": insights.parts(st, lang) if st else [],
            "tags": self._tags(date, lang),
            "strip": self._strip(timed),
            "neighbors": self._neighbors(date),
            "similar": self.similar(date, lang=lang),
        }

    # ------------------------------------------------------------ exploration
    def home(self, today=None, lang="fr"):
        today = today or dt.date.today().isoformat()
        lang = "en" if lang == "en" else "fr"
        cached = self._home.get(lang)
        if cached is None or cached[0] != today:
            sections = insights.build(self, self.stats_day, today, lang)
            tags = defaultdict(list)
            for sec in sections:
                for c in sec["cards"]:
                    if sec["key"] not in ("today", "rich"):
                        tags[c["date"]].append(f"{c['kicker']} · {c['title']}")
            rich = sum(1 for s in self.stats_day.values() if len(s["sources"]) >= 3)
            cached = (today, {
                "today": today, "sections": sections,
                "totals": {"days": len(self.stats_day), "rich_days": rich,
                           "first": self.days_sorted[0] if self.days_sorted else None,
                           "last": self.days_sorted[-1] if self.days_sorted else None},
            }, dict(tags))
            self._home[lang] = cached
        return cached[1]

    def _tags(self, date, lang="fr"):
        self.home(lang=lang)
        return self._home[lang][2].get(date, [])

    def recap(self, year, lang="fr"):
        """Récap léger de chaque journée d'une année (pour l'infobulle du calendrier)."""
        y = str(year)
        return {d: insights.parts(st, lang)
                for d, st in self.stats_day.items() if d[:4] == y}

    def top(self, year, n=8, lang="fr"):
        """Les journées les plus riches d'une année."""
        c = sorted((s for d, s in self.stats_day.items() if d[:4] == str(year)), key=lambda s: -s["score"])[:n]
        return {"year": str(year), "cards": [insights.day_card(s, lang=lang) for s in c]}

    def similar(self, date, n=3, lang="fr"):
        """Journées au même profil de sources, les plus riches d'abord, hors voisinage immédiat."""
        st = self.stats_day.get(date)
        if not st:
            return []
        x = dt.date.fromisoformat(date)
        cand = [s for d, s in self.stats_day.items() if s["sources"] == st["sources"]
                and abs((dt.date.fromisoformat(d) - x).days) > 6]
        out, months = [], set()
        for s in sorted(cand, key=lambda s: -s["score"]):
            if s["date"][:7] in months:
                continue
            months.add(s["date"][:7])
            out.append(insights.day_card(s, lang=lang))
            if len(out) == n:
                break
        return out

    def _neighbors(self, date):
        from bisect import bisect_left, bisect_right
        ds = self.days_sorted
        i, j = bisect_left(ds, date), bisect_right(ds, date)
        x = dt.date.fromisoformat(date)
        try:
            ya = x.replace(year=x.year - 1).isoformat()
        except ValueError:
            ya = None
        return {"prev": ds[i - 1] if i > 0 else None, "next": ds[j] if j < len(ds) else None,
                "year_ago": ya if ya in self.stats_day else None}

    @staticmethod
    def _strip(timed):
        seg = []
        for e in timed:
            if not e.get("time"):
                continue
            a = int(e["time"][:2]) * 60 + int(e["time"][3:])
            b = int(e["end"][:2]) * 60 + int(e["end"][3:]) if e.get("end") else a
            if b < a:
                b = 24 * 60
            seg.append({"source": e["source"], "from": a, "to": max(b, a + 6), "label": e["title"]})
        return seg

    def rich_random(self, date=None):
        pool = [d for d, s in self.stats_day.items() if len(s["sources"]) >= 3 and d != date] or list(self.stats_day)
        return {"date": random.choice(pool) if pool else None, "reason": None}

    def _sessions(self, lst, src, kind, label, unit):
        lst = sorted(lst, key=lambda e: e["start"])
        groups, cur, last_end = [], [], None
        for e in lst:
            s = dt.datetime.fromisoformat(e["start"])
            if cur and (s - last_end) > dt.timedelta(minutes=SESSION_GAP_MIN):
                groups.append(cur); cur = []
            cur.append(e)
            en = dt.datetime.fromisoformat(e["end"]) if e["end"] else s
            last_end = max(last_end, en) if last_end and cur[:-1] else en
        if cur:
            groups.append(cur)
        out = []
        for g in groups:
            s, e_ = g[0]["start"], max((x["end"] or x["start"]) for x in g)
            mins = round(sum(x["meta"].get("ms", 0) for x in g) / 60000) if src == "spotify" else \
                round((dt.datetime.fromisoformat(e_) - dt.datetime.fromisoformat(s)).total_seconds() / 60)
            ev = {"id": f"s:{g[0]['uid']}", "source": src, "kind": kind, "precision": "minute",
                  "time": hhmm(s), "end": hhmm(e_), "badges": [], "count": len(g), "minutes": mins}
            if src in personnes.SOURCES:
                ev.update(self._qui_ev(g))
            if src == "spotify":
                arts = Counter(x["subtitle"] for x in g if x["subtitle"]).most_common(3)
                ev["title"] = f"{label} · {len(g)} {unit}{'s' if len(g) > 1 else ''}"
                ev["subtitle"] = ", ".join(a for a, _ in arts)
                rec = self.recherche()
                ev["items"] = [{"time": hhmm(x["start"]), "title": clean(x["title"]), "subtitle": clean(x["subtitle"]),
                                "fiche": rec.artist_of(x["uid"])} for x in g[:60]]
            else:
                ev["title"] = tr(f"{len(g)} {unit}{'s' if len(g) > 1 else ''} regardée{'s' if len(g) > 1 else ''}", f"{len(g)} {unit}{'s' if len(g) > 1 else ''} watched")
                ev["subtitle"] = ""
            out.append(ev)
        return out

    def _uber_badge(self, e):
        """Rapprochement Bankin' ↔ Uber : indicatif, jamais imposé, jamais additionné."""
        d = dt.date.fromisoformat(e["date"])
        near = [o for dd in (d - dt.timedelta(days=1), d, d + dt.timedelta(days=1))
                for o in self.ops_by_date.get(dd.isoformat(), []) if "uber" in o["description"].lower() and o["amount"] < 0]
        if not near:
            return tr("paiement non retrouvé dans Bankin'", "payment not found in Bankin’")
        amt = e.get("_amount")
        if amt is not None and any(abs(-o["amount"] - amt) < 0.011 for o in near):
            return tr("paiement déjà compté dans Bankin'", "payment already counted in Bankin’")
        return tr("paiement probable dans Bankin' (rapprochement incertain)", "probable payment in Bankin’ (uncertain match)")

    def _amazon_badge(self, e, same_day):
        """Rapprochement Bankin' ↔ Amazon : Amazon débite à l'expédition, parfois colis par colis. Indicatif seulement."""
        d = dt.date.fromisoformat(e["date"])
        if not any(s <= e["date"] <= en for s, en in self.bank_cov):
            return None
        near = [o for k in range(0, 8) for o in self.ops_by_date.get((d + dt.timedelta(days=k)).isoformat(), [])
                if o["amount"] < 0 and any(x in o["description"].lower() for x in ("amazon", "amzn"))]
        if not near:
            return tr("paiement non retrouvé dans Bankin'", "payment not found in Bankin’")
        lines = [x.get("_amount") for x in same_day if x["meta"].get("order") == e["meta"].get("order")]
        totals = [e.get("_amount")] + ([sum(lines)] if all(a is not None for a in lines) else [])
        if any(t is not None and abs(-o["amount"] - t) < 0.011 for t in totals for o in near):
            return tr("paiement déjà compté dans Bankin'", "payment already counted in Bankin’")
        return tr("paiement probable dans Bankin' (rapprochement incertain)", "probable payment in Bankin’ (uncertain match)")

    # ------------------------------------------------------------ API : sauts
    def jump(self, date, mode, key=None, direction="next"):
        if mode == "prev_month":
            d = prev_month_same_day(date)
            return {"date": d, "reason": None if d else tr("ce jour n'existe pas le mois précédent", "this day does not exist in the previous month")}
        if mode == "next_month":
            x = dt.date.fromisoformat(date)
            y, m = (x.year, x.month + 1) if x.month < 12 else (x.year + 1, 1)
            try:
                return {"date": dt.date(y, m, x.day).isoformat(), "reason": None}
            except ValueError:
                return {"date": None, "reason": tr("ce jour n'existe pas le mois suivant", "this day does not exist in the next month")}
        if mode == "similar" and key:
            if key.startswith("sub:"):
                sub = key[4:]
                days = sorted({o["date"] for o in self.ops if o["kind"] == "variable" and o["subcategory"] == sub})
            else:
                src = key[4:]
                days = sorted(d for d, c in self.day_counts.items() if c.get(src))
            days = [d for d in days if d != date]
            if not days:
                return {"date": None, "reason": tr("aucun autre jour de ce type", "no other day of this type")}
            if direction == "random":
                return {"date": random.choice(days), "reason": None}
            if direction == "prev":
                before = [d for d in days if d < date]
                return {"date": (before or days)[-1], "reason": None}
            after = [d for d in days if d > date]
            return {"date": (after or days)[0], "reason": None}
        return {"date": None, "reason": "mode inconnu"}
