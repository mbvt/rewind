"""Calculs de la marge et de la position dans le mois. Fonctions pures, testables.

Les montants n'existent QUE ici (et dans la base locale) : tout ce qui sort de ce module
est un ratio, un pourcentage, un nombre de mois ou un libellé.
"""
from __future__ import annotations

from .i18n import tr, is_en

import statistics
from collections import Counter, defaultdict

from .util import days_in_month

INTERNAL_SUB = "Virements internes"

# Hypothèses par défaut, toutes visibles dans l'interface et modifiables dans config.json.
DEFAULT_BANK = {
    "income": [["Entrées d'argent", "Salaires"], ["Entrées d'argent", "Loyers reçus"], ["Entrées d'argent", "Ventes"]],
    "income_maybe": [["Entrées d'argent", "Autres rentrées"]],
    "excluded": [["Entrées d'argent", "Economies"], ["Entrées d'argent", "Dépôt d'argent"]],
    "refund": [["Entrées d'argent", "Remboursements"]],
    "transfer_internal": [["Entrées d'argent", INTERNAL_SUB], ["Retraits, Chq. et Vir.", INTERNAL_SUB]],
    "fixed": [["Logement", "Loyer"], ["Abonnements", None], ["Banque", None]],
    # virements sortants vers des tiers : pas des achats → hors dépenses variables tant que non confirmé
    "transfer_external": [["Retraits, Chq. et Vir.", "Virements"]],
    "include_external_transfers": False,
    "include_maybe_income": False,
    "reserve_per_month": 0.0,
    "min_share_n": 3,
    # un compte entre dans le périmètre d'un mois s'il porte au moins cette part de ses opérations de dépense
    "account_min_share": 0.10,
    # une contrepartie non catégorisée « interne » n'est requalifiée que si elle vient de ces catégories
    "transfer_like": ["Entrées d'argent", "Retraits, Chq. et Vir."],
}

KIND_LABEL = {
    "income": "revenu", "income_maybe": "entrée à confirmer", "fixed": "charge fixe",
    "transfer_internal": "virement interne", "transfer_external": "virement sortant (à confirmer)", "refund": "remboursement", "variable": "dépense variable",
    "excluded": "exclu du calcul",
}


def kind_label(kind):
    return tr(KIND_LABEL[kind], {
        "income": "income", "income_maybe": "unconfirmed inflow", "fixed": "fixed expense",
        "transfer_internal": "internal transfer", "transfer_external": "outgoing transfer (unconfirmed)",
        "refund": "refund", "variable": "variable expense", "excluded": "excluded from calculations",
    }[kind])


def bank_cfg(cfg: dict) -> dict:
    b = dict(DEFAULT_BANK)
    b.update((cfg or {}).get("bank", {}))
    return b


# ------------------------------------------------------------------ classification
def classify(op: dict, bank: dict) -> str:
    cat, sub, amt = op["category"], op["subcategory"], op["amount"]
    kind = None
    for k in ("transfer_internal", "transfer_external", "refund", "income", "income_maybe", "excluded", "fixed"):
        for c, s in bank.get(k, []):
            if c == cat and (s is None or s == sub):
                kind = k
                break
        if kind:
            break
    if kind is None:
        if amt < 0:
            return "variable"
        return "income_maybe" if cat == "Entrées d'argent" else "refund"
    if kind == "transfer_external":
        return "variable" if bank.get("include_external_transfers") else ("transfer_external" if amt < 0 else "income_maybe")
    # incohérences de signe : on n'invente rien
    if kind == "fixed" and amt > 0:
        return "excluded"
    if kind in ("income", "income_maybe") and amt < 0:
        return "excluded"
    if kind == "refund" and amt < 0:
        return "variable"
    return kind


def dedupe_bank(raw_rows):
    """raw_rows : lignes bank_raw (dict) de tous les exports.
    Un même achat présent dans deux exports qui se chevauchent n'est compté qu'une fois ; deux achats
    identiques du même jour dans UN export restent deux achats (on garde le max d'occurrences par clé)."""
    per_key = defaultdict(lambda: defaultdict(list))
    for r in raw_rows:
        per_key[r["key"]][r["import_id"]].append(r)
    out = []
    for key, by_imp in per_key.items():
        best = max(by_imp.values(), key=len)
        out.extend(sorted(best, key=lambda r: r["occ"]))
    out.sort(key=lambda r: (r["date"], r["key"], r["occ"]))
    return out


def reconcile_bank(raw_rows, imports):
    """Croise des exports Bankin' qui se chevauchent (ex. historique complet redonné après des exports partiels).

    Règle : pour chaque date, l'export le plus récent qui la couvre fait foi. Les opérations des exports plus
    anciens sont rapprochées des siennes, du plus strict au plus souple :
      1. même clé (date, libellé, compte, montant)       → identique
      2. même date, libellé et montant, autre compte      → compte renommé
      3. même date, compte et montant, autre libellé      → libellé modifié
      4. même date et montant, une seule candidate        → rapprochement probable
    Une opération ancienne non rapprochée est écartée (la mise à jour fait foi), SAUF si son compte n'existe
    pas dans la mise à jour (compte déconnecté de Bankin') : elle est alors conservée.
    imports : {import_id: {"export_date", "cov_start", "cov_end"}}.
    → (opérations retenues, rapport par import)"""
    by = defaultdict(lambda: defaultdict(list))          # date → import → lignes
    for r in raw_rows:
        by[r["date"]][r["import_id"]].append(r)
    order = sorted(imports, key=lambda i: (imports[i].get("export_date") or "", i), reverse=True)
    rep = {i: Counter() for i in imports}
    acc_of = defaultdict(set)
    for r in raw_rows:
        acc_of[r["import_id"]].add(r["account"])

    def covering(d):
        return [i for i in order if (imports[i].get("cov_start") or "9") <= d <= (imports[i].get("cov_end") or "0")]

    def match(pool, o):
        lv = [("same", lambda p: p["key"] == o["key"]),
              ("renamed", lambda p: p["date"] == o["date"] and p["description"] == o["description"] and abs(p["amount"] - o["amount"]) < 0.005),
              ("relabeled", lambda p: p["account"] == o["account"] and abs(p["amount"] - o["amount"]) < 0.005)]
        for name, f in lv:
            for j, p in enumerate(pool):
                if f(p):
                    return name, j
        c = [j for j, p in enumerate(pool) if abs(p["amount"] - o["amount"]) < 0.005]
        return ("probable", c[0]) if len(c) == 1 else (None, None)

    # passe 1 : rapprochements, et comptes renommés (ancien nom → nouveau nom)
    alias = defaultdict(Counter)
    plan = []
    for d in sorted(by):
        cov = [i for i in covering(d)]
        auth = cov[0] if cov else None
        if auth is None:                                   # hors de toute couverture déclarée : ancienne règle
            plan.append((d, None, None, None))
            continue
        pool = list(by[d].get(auth, []))
        rep[auth]["auth_rows"] += len(pool)
        unmatched = []
        for i in cov[1:]:
            for o in by[d].get(i, []):
                lvl, j = match(pool, o)
                if lvl:
                    rep[i][lvl] += 1
                    if pool[j]["account"] != o["account"]:
                        alias[(i, o["account"])][pool[j]["account"]] += 1
                    pool.pop(j)
                else:
                    unmatched.append((i, o))
        # lignes d'imports qui ne couvrent pas d (hors couverture déclarée) : rapprochées aussi
        for i, rows in by[d].items():
            if i != auth and i not in cov:
                for o in rows:
                    lvl, j = match(pool, o)
                    if lvl:
                        rep[i][lvl] += 1
                        pool.pop(j)
                    else:
                        unmatched.append((i, o))
        plan.append((d, auth, unmatched, None))
    # passe 2 : décisions
    out = []
    for d, auth, unmatched, _ in plan:
        if auth is None:
            per_key = defaultdict(lambda: defaultdict(list))
            for i, rows in by[d].items():
                for r in rows:
                    per_key[r["key"]][i].append(r)
            for key, b in per_key.items():
                out.extend(max(b.values(), key=len))
            continue
        out.extend(by[d].get(auth, []))
        for i, o in unmatched:
            known = alias.get((i, o["account"])) or o["account"] in acc_of[auth]
            if known:
                rep[i]["dropped"] += 1
            else:
                rep[i]["kept_missing_account"] += 1
                out.append(o)
    for (i, _old), news in alias.items():
        rep[i]["renamed_accounts"] += 1
    out.sort(key=lambda r: (r["date"], r["key"], r["occ"]))
    return out, {i: dict(c) for i, c in rep.items()}


def pair_internal(ops, bank=None, window_days=3):
    """Marque `paired` sur les virements internes dont la contrepartie (montant opposé, autre compte,
    ±window_days) existe. Une contrepartie non catégorisée « interne » est requalifiée si l'un des
    deux côtés est catégorisé interne. Les paires sans aucun côté catégorisé ne sont pas touchées."""
    import datetime as dt
    def d(o): return dt.date.fromisoformat(o["date"])
    for o in ops:
        o["paired"] = None
    like = set((bank or DEFAULT_BANK)["transfer_like"])
    cands = [o for o in ops if o["kind"] == "transfer_internal"]
    pool = [o for o in ops if o["kind"] == "transfer_internal" or (o["kind"] != "fixed" and o["category"] in like)]
    for o in sorted(cands, key=lambda o: o["date"]):
        if o["paired"]:
            continue
        for p in pool:
            if p is o or p["paired"] or p["account"] == o["account"]:
                continue
            if abs(p["amount"] + o["amount"]) < 0.005 and abs((d(p) - d(o)).days) <= window_days:
                o["paired"] = p["paired"] = True
                if p["kind"] != "transfer_internal":
                    p["kind"] = "transfer_internal"
                    p["requalified"] = True
                break
        else:
            o["paired"] = False
    return ops


# ------------------------------------------------------------------ mois
def _month_complete(ym, cov_intervals):
    first, last = f"{ym}-01", f"{ym}-{days_in_month(ym):02d}"
    return any(s <= first and e >= last for s, e in cov_intervals)


def build_months(ops, bank_cov, bank: dict):
    """ops : opérations dédoublonnées (avec `kind` posé). bank_cov : [(début, fin)]. → {ym: Month}"""
    by = defaultdict(list)
    for o in ops:
        by[o["date"][:7]].append(o)
    months = {}
    for ym, lst in sorted(by.items()):
        n = days_in_month(ym)
        daily = [0.0] * n
        income = fixed = 0.0
        n_income = 0
        acc_n = defaultdict(int)
        for o in lst:
            k, a = o["kind"], o["amount"]
            if k in ("variable", "fixed"):          # comptes de dépenses : ceux qui portent une part significative des dépenses
                acc_n[o["account"]] += 1
            day = int(o["date"][8:10]) - 1
            if k == "variable":
                daily[day] += -a
            elif k == "refund":
                daily[day] -= a                      # remboursement : traité explicitement, déduit des dépenses
            elif k == "fixed":
                fixed += -a
            elif k == "income" or (k == "income_maybe" and bank["include_maybe_income"]):
                income += a
                n_income += 1
        tot = sum(acc_n.values())
        accounts = {a for a, c in acc_n.items() if tot and c / tot >= bank.get("account_min_share", 0.10)}
        reserve = float(bank.get("reserve_per_month") or 0.0)
        margin = income - fixed - reserve
        complete = _month_complete(ym, bank_cov)
        if not complete:
            status = "incomplet"
        elif n_income == 0:
            status = "inconnue"
        elif margin <= 0:
            status = "nulle"
        else:
            status = "ok"
        months[ym] = {"ym": ym, "days": n, "complete": complete, "accounts": frozenset(accounts),
                      "income": income, "fixed": fixed, "margin": margin, "status": status,
                      "n_income": n_income, "daily": daily}
    return months


STATUS_TEXT = {
    "ok": "marge connue",
    "incomplet": "mois incomplet : marge inconnue",
    "inconnue": "aucun revenu détecté : marge inconnue",
    "nulle": "aucune marge disponible",
}


def status_text(status):
    return tr(STATUS_TEXT[status], {
        "ok": "known margin", "incomplet": "incomplete month: margin unknown",
        "inconnue": "no income detected: margin unknown", "nulle": "no available margin",
    }[status])


def cum_ratios(m):
    """Cumul des dépenses variables / marge, jour par jour (None si marge inconnue ou non positive)."""
    if m["status"] != "ok":
        return None
    out, tot = [], 0.0
    for v in m["daily"]:
        tot += v
        out.append(tot / m["margin"])
    return out


def reference_months(months, target_ym, day):
    """(mois retenus, [(mois, raison d'exclusion)]) pour comparer au même jour calendaire."""
    tgt = months[target_ym]
    kept, excluded = [], []
    for ym, m in months.items():
        if ym >= target_ym:
            continue
        if day > m["days"]:
            excluded.append((ym, tr("ce jour n'existe pas dans ce mois", "this day does not exist in this month")))
        elif not m["complete"]:
            excluded.append((ym, tr("mois incomplet", "incomplete month")))
        elif m["status"] != "ok":
            excluded.append((ym, status_text(m["status"])))
        elif not m["accounts"] >= tgt["accounts"]:
            excluded.append((ym, tr("périmètre de comptes différent (comptes de dépenses manquants)", "different account scope (spending accounts missing)")))
        else:
            kept.append(ym)
    return kept, excluded


def position(months, date):
    """Position dans le mois à la date `date` : courbes (moi / médiane) et résumé du jour."""
    ym, day = date[:7], int(date[8:10])
    m = months.get(ym)
    if m is None:
        return {"status": "sans_donnees", "text": tr("aucune opération bancaire ce mois-là", "no banking transaction that month")}
    mine = cum_ratios(m)
    res = {"ym": ym, "status": m["status"], "text": status_text(m["status"]), "days": m["days"],
           "day": day, "mine": mine, "median": [], "n_refs": [], "refs": [], "excluded": []}
    # courbe médiane : pour chaque jour calendaire d, médiane des ratios cumulés des mois retenus
    all_refs, excl = set(), {}
    for d in range(1, m["days"] + 1):
        kept, ex = reference_months(months, ym, d)
        vals = [cum_ratios(months[k])[d - 1] for k in kept]
        res["median"].append(statistics.median(vals) if vals else None)
        res["n_refs"].append(len(vals))
        if d == day:
            res["refs"] = kept
            res["excluded"] = [{"ym": a, "reason": b} for a, b in ex]
    res["mine_day"] = mine[day - 1] if mine else None
    res["median_day"] = res["median"][day - 1]
    res["n_day"] = res["n_refs"][day - 1]
    return res


# ------------------------------------------------------------------ une dépense
def share_stats(ops, months, min_n=3):
    """Pour chaque dépense variable : part de la marge de son mois, et médiane des parts des
    opérations de même sous-catégorie (tous mois à marge connue). → {(key, occ): dict}"""
    shares = defaultdict(list)
    for o in ops:
        m = months.get(o["date"][:7])
        if o["kind"] == "variable" and m and m["status"] == "ok":
            o["share"] = -o["amount"] / m["margin"]
            shares[(o["category"], o["subcategory"])].append(o["share"])
        else:
            o["share"] = None
    out = {}
    for o in ops:
        lst = shares.get((o["category"], o["subcategory"]), [])
        med = statistics.median(lst) if len(lst) >= min_n else None
        out[(o["key"], o["occ"])] = {"share": o["share"], "median_share": med, "n_median": len(lst)}
    return out
