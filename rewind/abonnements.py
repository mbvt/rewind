"""Couche « Abonnements » : périodes de facturation, tarifs indicatifs, rapprochement bancaire proposé, coût par contenu.

Principes
- **Utilisable sans banque.** Une déclaration (service, formule, pays, date de début, jour de prélèvement) suffit :
  les échéances mensuelles sont générées depuis la grille datée `tarifs_abonnements.json`, hausses comprises.
  Bankin' n'est qu'un bonus : il PROPOSE des opérations, il ne valide jamais rien tout seul.
- **Priorités d'un montant**, pour une échéance : opération bancaire confirmée > montant saisi > grille (estimé).
- **Pays de facturation.** Chaque abonnement (et au besoin chaque période saisie) a son pays : la grille utilisée est
  celle de ce pays, jamais une autre. Sans tarif pour ce pays, le montant reste inconnu et on le dit.
- **Devise.** Gardée avec chaque échéance ; des devises différentes ne sont jamais additionnées.
- **Hausse et abonnés existants.** Une hausse s'applique au premier prélèvement à partir de sa date d'effet. Si la
  source donne une date plus tardive pour les abonnés déjà en place (« existants »), c'est celle-ci qui compte pour un
  abonnement commencé avant la hausse.
- **Confidentialité.** Les montants ne sortent que par cette couche, et seulement si le réglage
  `abonnements.afficher_montants` est actif (voir `server.privacy_check`). Sinon, seuls des ratios, des pourcentages et
  des nombres sortent.

Fichier personnel `abonnements.json` (à la racine, jamais versionné) :
{
  "abonnements": [{"id", "service", "nom"?, "formule", "options": [], "pays": "FR", "debut": "AAAA-MM-JJ", "fin"?,
                   "jour"?, "moyen": "carte|paypal|autre", "montant"?, "devise"?,
                   "periodes": [{"du", "au"?, "montant"?, "formule"?, "options"?, "pays"?, "devise"?, "pause"?,
                                 "jour_de_facturation"?, "moyen"?, "source": "saisie"}]}],
  "rapprochements": [{"abonnement", "echeance", "operation": "clé#occ", "decision": "confirme|rejete", "montant"?, "date"?}]
}
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import secrets
import threading
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

from .top10 import PAYS, norm, parse_view
from .usage import compare
from .util import days_in_month
from .i18n import tr, is_en

GRILLE = Path(__file__).resolve().parent / "tarifs_abonnements.json"
MOYENS = {"carte": "Carte ou prélèvement", "paypal": "PayPal", "autre": "Autre intermédiaire"}
SOURCES = {"grille": "estimé (grille)", "saisie": "saisi", "banque": "confirmé (banque)"}
INTERMEDIAIRES = ["PAYPAL", "APPLE.COM", "ITUNES", "GOOGLE PLAY"]
EXCLUS = {"transfer_internal", "refund", "income", "income_maybe", "excluded"}   # classement d'engine.py
SEUIL_TENDANCE = 0.05            # un prix bouge peu : 5 % entre deux fenêtres suffit pour parler de hausse
_lock = threading.Lock()

_EN_MOYENS = {"carte": "Card or direct debit", "paypal": "PayPal", "autre": "Other intermediary"}
_EN_COUNTRIES = {"ES": "Spain", "BE": "Belgium", "CH": "Switzerland", "IT": "Italy", "DE": "Germany",
                 "GB": "United Kingdom", "IE": "Ireland", "NL": "Netherlands", "US": "United States",
                 "MA": "Morocco", "MX": "Mexico", "AR": "Argentina", "BR": "Brazil", "JP": "Japan"}
_EN_OPTIONS = {"membre_supplementaire": "Extra member (ad-free)",
               "membre_supplementaire_avec_pub": "Extra member (with ads)", "sans_publicite": "Ad-free"}
_EN_PLANS = {"Famille": "Family", "Étudiant": "Student", "Étudiants": "Student", "Individuel": "Individual",
             "Premium Personnel": "Premium Individual", "Argent": "Silver", "Or": "Gold",
             "Argent (offert avec Amazon Prime)": "Silver (included with Amazon Prime)",
             "Standard avec pub": "Standard with ads", "Essentiel": "Basic", "Annuel": "Annual", "Mensuel": "Monthly",
             "Amazon Prime (annuel)": "Amazon Prime (annual)", "Amazon Prime (mensuel)": "Amazon Prime (monthly)"}
_EN_FIELDS = {"nom": "name", "formule": "plan", "pays": "country", "montant": "amount", "devise": "currency",
              "échéance": "billing date"}
# These are checked reference-price notes, not notes or labels entered by the user.
_EN_TARIFF_NOTES = {
    "Ancien prix, remplacé le 01/02/2021 ; date de début inconnue : non utilisé pour générer des périodes.": "Previous price replaced on 1 February 2021; start date unknown: not used to generate periods.",
    "Attesté le 11/06/2025 ; date du passage de 6,99 à 7,99 € inconnue (probablement août 2023, non confirmé).": "Verified on 11 June 2025; the date of the increase from €6.99 to €7.99 is unknown (probably August 2023, unconfirmed).",
    "Deliveroo Plus Argent est offert aux membres Amazon Prime (attesté le 11/06/2024 ; offre annoncée pour 12 mois : https://corporate.deliveroo.co.uk/media/deliveroo-plus-partners-amazon-prime-france). Ensuite, passer à la formule Argent.": "Deliveroo Plus Silver is included for Amazon Prime members (verified on 11 June 2024; offer announced for 12 months: https://corporate.deliveroo.co.uk/media/deliveroo-plus-partners-amazon-prime-france). Then switch to the Silver plan.",
    "Déjà à 5,99 € avant cette date (début réel inconnu) ; toujours affiché au relevé.": "Already €5.99 before this date (actual start unknown); still displayed when recorded.",
    "En vigueur au moins depuis cette date (date réelle de début, antérieure, inconnue).": "In effect since at least this date (actual earlier start unknown).",
    "En vigueur au moins depuis cette date (début réel inconnu).": "In effect since at least this date (actual start unknown).",
    "En vigueur au moins depuis cette date (début réel, antérieur, inconnu).": "In effect since at least this date (actual earlier start unknown).",
    "Facturé une fois par an. Prix affiché au relevé ; date de lancement de la formule annuelle inconnue (date = date du relevé) : saisir le montant pour les années précédentes.": "Billed yearly. Price observed when recorded; annual-plan launch date unknown (date = recording date): enter the amount for earlier years.",
    "Nouveaux abonnés : date de l'article (jour exact non précisé). Les abonnés existants gardent leur tarif « pendant 1 an » : date « existants » approximative.": "New subscribers: article date (exact day unspecified). Existing subscribers keep their price for one year; existing-subscriber date is approximate.",
    "Prix affiché au relevé ; date de lancement de l'offre étudiante inconnue (date = date du relevé).": "Price observed when recorded; student-plan launch date unknown (date = recording date).",
    "Prix attesté le 11/06/2024 par Deliveroo (« l'abonnement reste au même prix ») ; date de lancement inconnue. Un autre prix circule fin 2026 sans source officielle : à vérifier sur deliveroo.fr/plus.": "Price confirmed by Deliveroo on 11 June 2024 (the subscription price remained the same); launch date unknown. A different price appeared in late 2026 without an official source: check deliveroo.fr/plus.",
    "Prix attesté le 11/06/2024 par Deliveroo ; date de lancement de la formule inconnue. Souvent offerte (Amazon Prime, cartes bancaires) : saisir alors un montant de 0.": "Price confirmed by Deliveroo on 11 June 2024; plan launch date unknown. Often included at no cost (Amazon Prime, bank cards): enter zero in that case.",
    "Prix de lancement déduit de l'article de 2015 (« passe de 8,99 à 9,99 ») ; l'article du lancement cite 9,99 € pour l'offre 2 écrans HD. Les sources se contredisent.": "Launch price inferred from the 2015 article (increase from €8.99 to €9.99); the launch article quotes €9.99 for the two-screen HD plan. Sources conflict.",
    "Prix officiel au relevé (sans pub). Date du passage de 5,99 à 6,99 € inconnue : attesté au plus tard le 18/04/2025.": "Official price when recorded (ad-free). Date of the rise from €5.99 to €6.99 unknown: verified no later than 18 April 2025.",
    "Prix officiel au relevé ; ni prix ni date de lancement trouvés : la date est celle du relevé.": "Official price when recorded; launch price and date not found: date is the recording date.",
    "Variante avec pub, prix officiel au relevé ; date d'apparition inconnue (attestée au plus tard le 18/04/2025).": "Ad-supported variant, official price when recorded; introduction date unknown (verified no later than 18 April 2025).",
}


def _field(champ):
    return _EN_FIELDS.get(champ, champ) if is_en() else champ


def _plan_label(grille, service, pays, formule):
    # A configured non-catalogue plan is user data; leave it verbatim.
    return _EN_PLANS.get(formule, formule) if is_en() and (service, pays, formule) in grille.by else formule


def _moyens():
    return _EN_MOYENS if is_en() else MOYENS



# ------------------------------------------------------------------ réglages et fichier personnel
def reglages(cfg) -> dict:
    a = dict(cfg.get("abonnements") or {})
    t = cfg.get("top10") or {}
    a.setdefault("fichier", "abonnements.json")
    a.setdefault("pays_par_defaut", (t.get("pays_par_defaut") or "FR").upper())
    a.setdefault("intermediaires", INTERMEDIAIRES)
    a.setdefault("tolerance", 0.02)
    a.setdefault("fenetre_jours", 3)
    return a


def _root_path(cfg, p):
    p = Path(p)
    return p if p.is_absolute() else Path(cfg["_root"]) / p


def user_path(cfg) -> Path:
    return _root_path(cfg, reglages(cfg)["fichier"])


def stamp(cfg):
    p = user_path(cfg)
    return p.stat().st_mtime_ns if p.exists() else None


def load_user(cfg) -> dict:
    p = user_path(cfg)
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data.setdefault("abonnements", [])
    data.setdefault("rapprochements", [])
    return data


def save_user(cfg, data):
    p = user_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def afficher_montants(cfg, user=None) -> bool:
    """config.json fait foi s'il le précise ; sinon le choix fait dans l'interface (abonnements.json) ; sinon non."""
    r = cfg.get("abonnements") or {}
    if "afficher_montants" in r:
        return bool(r["afficher_montants"])
    return bool((user if user is not None else load_user(cfg)).get("afficher_montants", False))


def pays_nom(code, grille=None):
    name = grille.pays[code].get("nom", code) if grille and code in grille.pays else PAYS.get(code, code)
    return _EN_COUNTRIES.get(code, name) if is_en() and name == PAYS.get(code, code) else name


def D(s):
    return dt.date.fromisoformat(s) if isinstance(s, str) else s


# ------------------------------------------------------------------ grille de tarifs
class Grille:
    def __init__(self, data):
        self.data = data
        self.releve = data.get("releve")
        self.pays = data.get("pays", {})
        self.services = data.get("services", {})
        self.options_noms = data.get("options_noms", {})
        self.fins = {(f["service"], f["pays"], f["formule"]): f for f in data.get("formules", [])}
        self.tarifs = data.get("tarifs", [])
        self.by = defaultdict(list)            # (service, pays, formule) → tarifs datés, triés
        self.opts = defaultdict(list)          # (service, pays, option) → tarifs datés, triés
        for t in self.tarifs:
            if "prix_annuel" in t:             # formule facturée une fois par an : le prix de l'échéance est le prix annuel
                t["prix_mensuel"], t["periodicite"] = t["prix_annuel"], "annuel"
            if not t.get("du"):
                continue                       # prix connu sans date de début : jamais utilisé pour générer
            if t.get("type") == "option":
                for o in t.get("options", []):
                    self.opts[(t["service"], t["pays"], o)].append(t)
            else:
                self.by[(t["service"], t["pays"], t["formule"])].append(t)
        for lst in list(self.by.values()) + list(self.opts.values()):
            lst.sort(key=lambda t: t["du"])

    @classmethod
    def charger(cls, path=None):
        return cls(json.loads(Path(path or GRILLE).read_text(encoding="utf-8")))

    def nom(self, service):
        return (self.services.get(service) or {}).get("nom", service)

    def devise(self, pays):
        return (self.pays.get(pays) or {}).get("devise")

    def pays_de(self, service):
        return sorted({p for (s, p, _) in self.by if s == service})

    def formules(self, service, pays):
        return sorted({f for (s, p, f) in self.by if s == service and p == pays},
                      key=lambda f: self.by[(service, pays, f)][0]["du"])

    def options(self, service, pays):
        return sorted({o for (s, p, o) in self.opts if s == service and p == pays})

    @staticmethod
    def effet(t, debut=None):
        """Date à partir de laquelle ce tarif s'applique à CET abonnement (abonnés existants : date plus tardive si connue)."""
        if debut and debut < t["du"] and t.get("existants"):
            return t["existants"]
        return t["du"]

    def tarif(self, service, pays, formule, options, date, debut=None) -> dict:
        """Prix d'une échéance. → {"montant", "devise", "a_verifier", "notes", "du"} ou {"montant": None, "raison"}."""
        date = date.isoformat() if isinstance(date, dt.date) else date
        if not any(s == service and p == pays for (s, p, _) in self.by):
            return {"montant": None, "raison": tr(f"pas de tarif indicatif pour le pays « {pays_nom(pays, self)} » ({self.nom(service)}) : "
                                               "saisis le montant à la main",
                                               f"no reference price for {pays_nom(pays, self)} ({self.nom(service)}): enter the amount manually")}
        lst = self.by.get((service, pays, formule))
        if not lst:
            return {"montant": None, "raison": tr(f"pas de tarif indicatif pour la formule « {formule} » ({pays_nom(pays, self)}) : "
                                               "saisis le montant à la main",
                                               f"no reference price for plan “{formule}” ({pays_nom(pays, self)}): enter the amount manually")}
        ok = [t for t in lst if self.effet(t, debut) <= date]
        if not ok:
            return {"montant": None, "raison": tr(f"pas de tarif indicatif avant le {lst[0]['du']} pour « {formule} » : "
                                               "saisis le montant à la main",
                                               f"no reference price before {lst[0]['du']} for “{_plan_label(self, service, pays, formule)}”: enter the amount manually")}
        t = max(ok, key=lambda t: (self.effet(t, debut), t["du"]))
        montant, verif, notes = t["prix_mensuel"], t.get("statut") == "a_verifier", []
        if verif:
            note = t.get("note")
            notes.append((_EN_TARIFF_NOTES.get(note, note) if is_en() else note) or tr("tarif à vérifier", "price needs verification"))
        for o in options or []:
            ol = [x for x in self.opts.get((service, pays, o), []) if self.effet(x, debut) <= date]
            if not ol:
                return {"montant": None, "raison": tr(f"option « {self.options_noms.get(o, o)} » : pas de tarif indicatif à cette date", f"option “{_EN_OPTIONS.get(o, self.options_noms.get(o, o))}”: no reference price on this date")}
            x = max(ol, key=lambda x: (self.effet(x, debut), x["du"]))
            montant += x["prix_mensuel"]
            verif = verif or x.get("statut") == "a_verifier"
        fin = self.fins.get((service, pays, formule))
        if fin and fin["fin"] <= date:
            verif = True
            notes.append(tr(f"formule retirée (au plus tard le {fin['fin']}) : dernier tarif relevé, à vérifier", f"plan discontinued (by {fin['fin']} at the latest): last observed price, needs verification"))
        return {"montant": round(montant, 2), "devise": t.get("devise") or self.devise(pays), "a_verifier": verif,
                "notes": notes, "du": t["du"]}

    def rythme(self, service, pays, formule):
        """« annuel » si la formule est facturée une fois par an dans la grille, sinon « mensuel »."""
        lst = self.by.get((service, pays, formule)) or []
        return "annuel" if lst and lst[-1].get("periodicite") == "annuel" else "mensuel"

    def hausses(self, service, pays, formule, debut=None):
        """Changements de prix de la grille pour une formule : [{"date", "du", "avant", "apres"}]."""
        lst, out = self.by.get((service, pays, formule), []), []
        for a, b in zip(lst, lst[1:]):
            out.append({"date": self.effet(b, debut), "du": b["du"], "avant": a["prix_mensuel"], "apres": b["prix_mensuel"],
                        "a_verifier": b.get("statut") == "a_verifier"})
        return out


# ------------------------------------------------------------------ validation d'une déclaration
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _date(x, champ, obligatoire=False):
    if x in (None, ""):
        if obligatoire:
            raise ValueError(tr(f"{champ} : date obligatoire", f"{_field(champ)}: date is required"))
        return None
    if not isinstance(x, str) or not ISO.match(x):
        raise ValueError(tr(f"{champ} : date AAAA-MM-JJ attendue", f"{_field(champ)}: expected date YYYY-MM-DD"))
    try:
        dt.date.fromisoformat(x)
    except ValueError:
        raise ValueError(tr(f"{champ} : date inexistante", f"{_field(champ)}: invalid calendar date")) from None
    return x


def _montant(x, champ):
    if x in (None, ""):
        return None
    try:
        v = round(float(str(x).replace(",", ".")), 2)
    except ValueError:
        raise ValueError(tr(f"{champ} : nombre attendu", f"{_field(champ)}: number expected")) from None
    if not 0 <= v < 10000:
        raise ValueError(tr(f"{champ} : montant hors limites", f"{_field(champ)}: amount out of range"))
    return v


def _code(x, n, champ):
    if x in (None, ""):
        return None
    x = str(x).strip().upper()
    if not re.fullmatch(rf"[A-Z]{{{n}}}", x):
        raise ValueError(tr(f"{champ} : code de {n} lettres attendu", f"{_field(champ)}: expected a {n}-letter code"))
    return x


def _texte(x, champ, n=80):
    if x in (None, ""):
        return None
    x = " ".join(str(x).split())
    if len(x) > n or any(not c.isprintable() for c in x):
        raise ValueError(tr(f"{champ} : texte trop long ou invalide", f"{_field(champ)}: text is too long or invalid"))
    return x


def valider(raw: dict, grille: Grille, defaut_pays="FR") -> dict:
    """Nettoie une déclaration reçue du formulaire (ou lue dans le fichier). Lève ValueError avec un message clair."""
    if not isinstance(raw, dict):
        raise ValueError(tr('déclaration invalide', 'invalid declaration'))
    service = _texte(raw.get("service"), "service", 40)
    if not service or not re.fullmatch(r"[a-z0-9_]+", service):
        raise ValueError(tr('service : identifiant attendu (ex. netflix)', 'service: identifier expected (e.g. netflix)'))
    if service not in grille.services and service != "autre":
        raise ValueError(tr('service inconnu', 'unknown service'))
    a = {"id": _texte(raw.get("id"), "id", 40) or f"{service}-{secrets.token_hex(3)}",
         "service": service,
         "nom": _texte(raw.get("nom"), "nom"),
         "formule": _texte(raw.get("formule"), "formule"),
         "options": [o for o in (_texte(x, "option", 60) for x in raw.get("options") or []) if o],
         "pays": _code(raw.get("pays"), 2, "pays") or defaut_pays,
         "debut": _date(raw.get("debut"), tr('date de début', 'start date'), True),
         "fin": _date(raw.get("fin"), tr('date de fin', 'end date')),
         "jour": None, "moyen": raw.get("moyen") or "carte",
         "montant": _montant(raw.get("montant"), "montant"),
         "devise": _code(raw.get("devise"), 3, "devise"),
         "rythme": raw.get("rythme") or None,
         "periodes": []}
    if a["rythme"] not in (None, "mensuel", "annuel"):
        raise ValueError(tr('rythme de facturation : mensuel ou annuel', 'billing frequency: monthly or yearly'))
    if not re.fullmatch(r"[\w-]+", a["id"]):
        raise ValueError(tr('id invalide', 'invalid ID'))
    if raw.get("jour") not in (None, ""):
        try:
            a["jour"] = int(raw["jour"])
        except ValueError:
            raise ValueError(tr('jour de prélèvement : nombre attendu', 'billing day: number expected')) from None
        if not 1 <= a["jour"] <= 31:
            raise ValueError(tr('jour de prélèvement : entre 1 et 31', 'billing day: between 1 and 31'))
    a["moyen"] = {"banque": "carte"}.get(a["moyen"], a["moyen"])
    if a["moyen"] not in MOYENS:
        raise ValueError(tr('moyen de paiement : carte, paypal ou autre', 'payment method: carte, paypal or autre'))
    if a["fin"] and a["fin"] < a["debut"]:
        raise ValueError(tr('la date de fin précède la date de début', 'end date comes before start date'))
    for p in raw.get("periodes") or []:
        q = {"du": _date(p.get("du"), tr('période : du', 'period: from'), True), "au": _date(p.get("au"), tr('période : au', 'period: to')),
             "montant": _montant(p.get("montant"), tr('période : montant', 'period: amount')), "formule": _texte(p.get("formule"), tr('période : formule', 'period: plan')),
             "pays": _code(p.get("pays"), 2, tr('période : pays', 'period: country')), "devise": _code(p.get("devise"), 3, tr('période : devise', 'period: currency')),
             "pause": bool(p.get("pause")), "motif": _texte(p.get("motif"), tr('période : motif', 'period: reason'), 60), "source": "saisie"}
        if "options" in p:
            q["options"] = [o for o in (_texte(x, "option", 60) for x in p.get("options") or []) if o]
        if p.get("jour_de_facturation") not in (None, ""):
            q["jour_de_facturation"] = int(p["jour_de_facturation"])
        if p.get("moyen"):
            q["moyen"] = {"banque": "carte"}.get(p["moyen"], p["moyen"])
            if q["moyen"] not in MOYENS:
                raise ValueError(tr('période : moyen de paiement inconnu', 'period: unknown payment method'))
        if q["au"] and q["au"] < q["du"]:
            raise ValueError(tr('période : « au » précède « du »', 'period: end date comes before start date'))
        if not (q["pause"] or q["montant"] is not None or q["formule"] or "options" in q or q["pays"]):
            raise ValueError(tr('période : indiquer un montant, une formule, un pays ou une pause', 'period: specify an amount, plan, country or pause'))
        a["periodes"].append({k: v for k, v in q.items() if (v is not None and v is not False) or k in ("du",)})   # 0 € (offert) est gardé
    # qui paie (« qui_paie ») : une personne (identifiant de personnes.json, « moi » par défaut) ou le foyer, réparti à parts égales
    # entre les personnes de « partage » (toutes si la liste est vide)
    pay = raw.get("qui_paie") or None
    if pay is not None:
        if not isinstance(pay, str) or not re.fullmatch(r"[\w-]{1,40}", pay):
            raise ValueError(tr('qui paie : une personne ou « foyer »', 'payer: a person or the household (foyer)'))
        a["qui_paie"] = pay
        part = [x for x in raw.get("partage") or [] if isinstance(x, str) and re.fullmatch(r"[\w-]{1,40}", x)]
        if pay == "foyer" and part:
            a["partage"] = sorted(set(part))
    return {k: v for k, v in a.items() if v not in (None, "") or k in ("id", "service", "debut", "pays", "options", "periodes", "moyen")}


# ------------------------------------------------------------------ échéances et périodes
def rythme_de(a, grille):
    """Rythme de facturation d'une déclaration : celui qu'elle déclare, sinon celui de sa formule dans la grille."""
    return a.get("rythme") or (grille.rythme(a["service"], a.get("pays"), a.get("formule")) if a.get("formule") else "mensuel")


def _plus_mois(y, m, n):
    k = y * 12 + (m - 1) + n
    return k // 12, k % 12 + 1


def echeances(debut, fin, jour, jusqu_au, jour_de=None, pas=1):
    """Dates de prélèvement : la date de début, puis chaque mois au jour de prélèvement (ramené au dernier jour d'un
    mois court), ou chaque année à la date anniversaire (pas = 12). Une résiliation (`fin`) arrête tout prélèvement
    à partir de cette date.
    jour_de(ym) : jour propre à une période saisie (« jour_de_facturation »), sinon le jour de l'abonnement."""
    d0 = D(debut)
    stop = D(jusqu_au)
    out = [d0] if d0 <= stop else []
    y, m = d0.year, d0.month
    jour = jour or d0.day
    while True:
        y, m = _plus_mois(y, m, pas)
        j = (jour_de(f"{y}-{m:02d}") if jour_de else None) or jour
        b = dt.date(y, m, min(j, days_in_month(f"{y}-{m:02d}")))
        if (fin and b >= D(fin)) or b > stop:
            break
        out.append(b)
    return out


def _periode_saisie(a, b):
    """Dernière période saisie qui couvre la date b (la plus récente dans la liste l'emporte)."""
    hit = None
    for p in a.get("periodes") or []:
        if p["du"] <= b and (not p.get("au") or b <= p["au"]):
            hit = p
    return hit


def calculer(a: dict, grille: Grille, confirmes=None, today=None) -> dict:
    """Échéances, périodes fusionnées, hausses et messages pour UNE déclaration.
    confirmes : {date d'échéance: {"montant", "date", "operation"}} (rapprochements bancaires confirmés)."""
    today = D(today or dt.date.today())
    confirmes = confirmes or {}
    jusqu = min(today, D(a["fin"]) - dt.timedelta(days=1)) if a.get("fin") else today
    jour = a.get("jour")
    jour_de = lambda ym: (_periode_saisie(a, ym + "-01") or {}).get("jour_de_facturation")
    rythme = rythme_de(a, grille)
    pas = 12 if rythme == "annuel" else 1
    dates = echeances(a["debut"], a.get("fin"), jour, max(jusqu, D(a["debut"])), jour_de, pas)
    cycles, messages = [], []
    for i, b in enumerate(dates):
        bs = b.isoformat()
        nxt = dates[i + 1] if i + 1 < len(dates) else None
        if nxt is None:                     # dernière échéance : jusqu'à la veille de la suivante théorique, ou la fin
            y, m = _plus_mois(b.year, b.month, pas)
            nxt = dt.date(y, m, min(jour or D(a["debut"]).day, days_in_month(f"{y}-{m:02d}")))
        au = nxt - dt.timedelta(days=1)
        if a.get("fin"):
            au = min(au, D(a["fin"]) - dt.timedelta(days=1)) if D(a["fin"]) > b else b
        seg = _periode_saisie(a, bs) or {}
        if seg.get("pause"):
            continue                        # pas de prélèvement pendant une pause
        pays = seg.get("pays") or a.get("pays")
        formule = seg.get("formule") or a.get("formule")
        options = seg["options"] if "options" in seg else a.get("options") or []
        c = {"echeance": bs, "du": bs, "au": au.isoformat(), "pays": pays, "formule": formule, "options": options,
             "montant": None, "devise": seg.get("devise") or a.get("devise") or grille.devise(pays),
             "source": None, "statut": "inconnu", "a_verifier": False, "notes": []}
        if bs in confirmes:
            k = confirmes[bs]
            c.update(montant=k["montant"], source="banque", statut="confirme", operation=k.get("operation"),
                     date_operation=k.get("date"))
        elif seg.get("montant") is not None:
            c.update(montant=seg["montant"], source="saisie", statut="confirme")
            if seg.get("motif"):
                c["notes"] = [seg["motif"]]
        elif a.get("montant") is not None and not seg.get("formule"):
            c.update(montant=a["montant"], source="saisie", statut="confirme")
        elif a["service"] in grille.services and formule:
            t = grille.tarif(a["service"], pays, formule, options, bs, a["debut"])
            if t["montant"] is None:
                c["notes"].append(t["raison"])
                if t["raison"] not in messages:
                    messages.append(t["raison"])
            else:
                c.update(montant=t["montant"], devise=t["devise"] or c["devise"], source="grille", statut="estime",
                         a_verifier=t["a_verifier"], notes=t["notes"])
        else:
            msg = tr('aucun tarif indicatif pour ce service : saisis le montant à la main', 'no reference price for this service: enter the amount manually')
            c["notes"].append(msg)
            if msg not in messages:
                messages.append(msg)
        cycles.append(c)
    # périodes : échéances consécutives au même montant, même origine, même formule et même pays
    periodes = []
    for c in cycles:
        key = (c["montant"], c["devise"], c["source"], c["pays"], c["formule"], tuple(c["options"]), c["a_verifier"], tuple(c["notes"]) if c["source"] == "saisie" else ())
        if periodes and periodes[-1]["_k"] == key:
            p = periodes[-1]
            p["au"], p["n"] = c["au"], p["n"] + 1
        else:
            periodes.append({"_k": key, "du": c["du"], "au": c["au"], "n": 1, "montant": c["montant"], "devise": c["devise"],
                             "source": c["source"], "statut": c["statut"], "pays": c["pays"], "formule": c["formule"],
                             "options": c["options"], "a_verifier": c["a_verifier"], "notes": c["notes"]})
    for p in periodes:
        p.pop("_k")
    hausses = []
    for p, q in zip(periodes, periodes[1:]):
        if p["montant"] is not None and q["montant"] is not None and q["montant"] != p["montant"] and p["devise"] == q["devise"]:
            hausses.append({"date": q["du"], "avant": p["montant"], "apres": q["montant"], "devise": q["devise"],
                            "source": q["source"], "pct": round(100 * (q["montant"] - p["montant"]) / p["montant"]) if p["montant"] else None})
    pauses = [{"du": p["du"], "au": p.get("au")} for p in a.get("periodes") or [] if p.get("pause")]
    return {"cycles": cycles, "periodes": periodes, "hausses": hausses, "messages": messages, "pauses": pauses, "rythme": rythme}


def totaux(cycles):
    """Totaux par devise, jamais mélangés : {devise: {"estime", "confirme", "inconnu" (nombre d'échéances)}}."""
    out = defaultdict(lambda: {"estime": 0.0, "confirme": 0.0, "inconnu": 0})
    for c in cycles:
        t = out[c["devise"] or "?"]
        if c["montant"] is None:
            t["inconnu"] += 1
        else:
            t["estime" if c["statut"] == "estime" else "confirme"] += c["montant"]
    return {d: {k: round(v, 2) if isinstance(v, float) else v for k, v in t.items()} for d, t in out.items()}


# ------------------------------------------------------------------ rapprochement bancaire (suggestions seulement)
def candidats(a, cycles, ops, grille, regl, decisions):
    """Opérations Bankin' qui POURRAIENT être le prélèvement de chaque échéance. Jamais validées automatiquement.
    Critères : sortie d'argent hors virements internes/remboursements (classement d'engine.py) ; libellé contenant le
    service ou un intermédiaire (PayPal…) ; montant égal à l'attendu (± tolérance) ; date à ± N jours de l'échéance
    si le jour de prélèvement est connu, sinon n'importe quand pendant la période. Un libellé au nom du service à la
    bonne date mais d'un autre montant est aussi proposé (hausse non connue de la grille ?)."""
    tol, win = float(regl["tolerance"]), int(regl["fenetre_jours"])
    keys = [norm(k) for k in (grille.services.get(a["service"]) or {}).get("libelles", [])]
    if a["service"] == "autre" and a.get("nom"):
        keys.append(norm(a["nom"]))
    inter = [norm(k) for k in regl["intermediaires"]]
    rejet = {(d["abonnement"], d["operation"]) for d in decisions if d["decision"] == "rejete"}
    pris = {d["operation"] for d in decisions if d["decision"] == "confirme"}
    by_date = defaultdict(list)
    for o in ops:
        if o["amount"] < 0 and o["kind"] not in EXCLUS:
            by_date[o["date"]].append(o)
    out = []
    for c in cycles:
        if c["source"] == "banque":
            continue
        b = D(c["echeance"])
        if a.get("jour") or (_periode_saisie(a, c["echeance"]) or {}).get("jour_de_facturation"):
            days = [b + dt.timedelta(days=k) for k in range(-win, win + 1)]
        else:
            days = [b + dt.timedelta(days=k) for k in range((D(c["au"]) - b).days + 1)]
        found = []
        for d in days:
            for o in by_date.get(d.isoformat(), []):
                oid = f"{o['key']}#{o['occ']}"
                if oid in pris or (a["id"], oid) in rejet:
                    continue
                lib = norm(o["description"])
                svc = any(k and k in lib for k in keys)
                via = next((k for k in inter if k and k in lib), None)
                same = c["montant"] is not None and abs(-o["amount"] - c["montant"]) <= tol
                raisons = []
                if svc:
                    raisons.append(tr('libellé au nom du service', 'transaction description names the service'))
                if via:
                    raisons.append(tr("passe par un intermédiaire (" + via.upper() + ")", "paid via an intermediary (" + via.upper() + ")"))
                if same:
                    raisons.append(tr('montant attendu', 'expected amount'))
                if (same and (svc or via)) or (svc and not same):
                    if svc and not same and c["montant"] is not None:
                        raisons.append(tr("montant différent de l'attendu : hausse ou formule à corriger ?", 'amount differs from expected: price increase or plan change?'))
                    found.append({"operation": oid, "date": o["date"], "libelle": o["description"], "montant": round(-o["amount"], 2),
                                  "raisons": raisons, "ecart_jours": (d - b).days, "montant_attendu": same})
        for f in found:
            f["ambigu"] = len(found) > 1
            out.append({"abonnement": a["id"], "echeance": c["echeance"], "attendu": c["montant"], "devise": c["devise"], **f})
    return out


# ------------------------------------------------------------------ coût par contenu, par visionnage, par heure
def contenu(title):
    """Unité « contenu » : un film, ou une saison d'une série (« Série · Saison 2 »). → (clé, libellé, genre)."""
    p = parse_view(title)
    if p["kind"] == "episode":
        return f"s|{norm(p['series'])}|{p['season']}", f"{p['series']} · {p['season_label']}", "serie"
    parts = p["parts"] or [title or "?"]
    if len(parts) == 1:
        return f"f|{norm(parts[0])}", parts[0], "film"
    return f"s|{norm(parts[0])}|", parts[0], "serie"         # épisode d'une série sans saison


def _ym_add(ym, k):
    y, m = int(ym[:4]), int(ym[5:7]) + k
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y}-{m:02d}"


def tendance(mois, seuil=SEUIL_TENDANCE):
    """Tendance du coût par contenu, et sa décomposition prix / consommation.

    mois : [{"ym", "paye", "contenus"}] pour les mois À COÛT CONNU AVEC au moins un contenu (les mois payés sans
    visionnage et les mois à coût inconnu n'y sont pas). Fenêtres : les 12 derniers mois contre les 12 précédents ;
    à défaut, deux moitiés égales d'au moins 3 mois.

    Décomposition log-additive : coût par contenu = (payé par mois) ÷ (contenus par mois), donc
        ln(variation totale) = ln(variation du prix mensuel) − ln(variation du nombre de contenus par mois).
    Chaque effet reçoit une part de la variation totale proportionnelle à son logarithme : les deux parts s'additionnent
    exactement à la variation totale (en points de pourcentage)."""
    if not mois:
        return None
    by = {m["ym"]: m for m in mois}
    last = max(by)
    B = [by[y] for y in (_ym_add(last, -k) for k in range(11, -1, -1)) if y in by]
    A = [by[y] for y in (_ym_add(last, -k) for k in range(23, 11, -1)) if y in by]
    fenetre = tr('sur un an', 'over one year')
    if len(A) < 4 or len(B) < 4:
        lst = sorted(by.values(), key=lambda m: m["ym"])
        k = min(12, len(lst) // 2)
        if k < 3:
            return {"kind": "court", "text": tr('Historique trop court pour une tendance', 'History is too short to establish a trend')}
        A, B = lst[-2 * k:-k], lst[-k:]
        fenetre = tr(f"sur les {k} derniers mois (contre les {k} précédents)", f"over the last {k} months (vs the previous {k})")
    pa, pb = sum(m["paye"] for m in A) / len(A), sum(m["paye"] for m in B) / len(B)
    ca, cb = sum(m["contenus"] for m in A) / len(A), sum(m["contenus"] for m in B) / len(B)
    ya, yb = pa / ca, pb / cb
    t = compare(ya, yb, seuil)
    rp, rc = pb / pa, ca / cb                 # rc > 1 : moins de contenus regardés → coût par contenu plus élevé
    r = rp * rc
    tot = (r - 1) * 100
    if abs(math.log(r)) > 1e-9:
        prix = tot * math.log(rp) / math.log(r)
    else:
        prix = (rp - 1) * 100
    conso = tot - prix if abs(math.log(r)) > 1e-9 else (rc - 1) * 100
    tendance_txt = t["text"]
    if is_en() and t["ch"] is not None:
        tendance_txt = "Stable" if t["kind"] == "stable" else f"{'Up' if t['ch'] > 0 else 'Down'} {round(abs(t['ch']) * 100)} %"
    return {"kind": t["kind"], "text": f"{tendance_txt} {fenetre}", "fenetre": fenetre,
            "variation": round(tot, 1), "effet_tarif": round(prix, 1), "effet_conso": round(conso, 1),
            "contenus_avant": round(ca, 2), "contenus_apres": round(cb, 2),
            "periode_avant": [A[0]["ym"], A[-1]["ym"]], "periode_apres": [B[0]["ym"], B[-1]["ym"]],
            "_paye": [round(pa, 2), round(pb, 2)], "_cout": [round(ya, 4), round(yb, 4)]}


def consommation(cycles, views, couverture, niveau="contenu"):
    """Répartit le montant de chaque échéance sur ce qui a été regardé (ou écouté) pendant sa période.

    views : [{"date", "title", "duration_s"?}] ; couverture : [(début, fin)] où l'export prouve ce qui a été regardé.
    - échéance entièrement couverte, avec visionnages : son montant est réparti (par contenu, par visionnage, par heure) ;
    - entièrement couverte, sans rien : « payée sans visionnage », comptée à part (dans le total, pas dans la courbe) ;
    - montant inconnu, ou visionnage hors de toute échéance : « coût inconnu », jamais compté à 0 €.
    Un contenu (film ou saison) regardé pendant plusieurs périodes compte une fois dans chacune."""
    cyc = sorted((c for c in cycles), key=lambda c: c["du"])
    starts = [c["du"] for c in cyc]
    cov = sorted(couverture)

    def couvert(c):
        return any(s <= c["du"] and c["au"] <= e for s, e in cov)

    per = [{"c": c, "views": 0, "contenus": {}, "secs": 0, "n_dur": 0} for c in cyc]
    inconnu = Counter()
    for v in views:
        i = bisect_right(starts, v["date"]) - 1
        hit = [j for j in range(max(0, i - 2), i + 1) if cyc[j]["du"] <= v["date"] <= cyc[j]["au"]] if i >= 0 else []
        if not hit:
            inconnu[v["date"][:7]] += 1
            continue
        for j in hit:
            p = per[j]
            if p["c"]["montant"] is None:
                inconnu[v["date"][:7]] += 1
                continue
            k, lab, genre = contenu(v["title"])
            x = p["contenus"].setdefault(k, {"label": lab, "genre": genre, "views": 0, "secs": 0})
            x["views"] += 1
            p["views"] += 1
            if v.get("duration_s"):
                x["secs"] += v["duration_s"]
                p["secs"] += v["duration_s"]
                p["n_dur"] += 1
    devises = Counter(p["c"]["devise"] for p in per if p["c"]["montant"] is not None and couvert(p["c"]))
    dev = devises.most_common(1)[0][0] if devises else None
    titres = {}
    mois = defaultdict(lambda: {"paye": 0.0, "contenus": 0, "views": 0, "secs": 0, "n_dur": 0, "estime": False})
    vides, hors = [], 0
    total = 0.0
    premier = None
    for p in per:
        c = p["c"]
        if c["montant"] is None:
            continue
        if not couvert(c):
            hors += 1
            continue
        if c["devise"] != dev:
            continue
        total += c["montant"]
        premier = premier or c["du"]
        if not p["views"]:
            vides.append({"echeance": c["echeance"], "montant": c["montant"], "statut": c["statut"]})
            continue
        ym = c["du"][:7]
        mm = mois[ym]
        mm["paye"] += c["montant"]
        mm["contenus"] += len(p["contenus"])
        mm["views"] += p["views"]
        mm["secs"] += p["secs"]
        mm["n_dur"] += p["n_dur"]
        mm["estime"] = mm["estime"] or c["statut"] == "estime"
        part = c["montant"] / len(p["contenus"])
        for k, x in p["contenus"].items():
            t = titres.setdefault(k, {"label": x["label"], "genre": x["genre"], "cout": 0.0, "views": 0, "secs": 0,
                                      "mois": set(), "estime": False})
            t["cout"] += part
            t["views"] += x["views"]
            t["secs"] += x["secs"]
            t["mois"].add(ym)
            t["estime"] = t["estime"] or c["statut"] == "estime"
    n_views = sum(m["views"] for m in mois.values())
    n_dur = sum(m["n_dur"] for m in mois.values())
    secs = sum(m["secs"] for m in mois.values())
    serie = []
    yms = sorted(mois)
    for ym in yms:
        m = mois[ym]
        win = [mois[y] for y in (_ym_add(ym, -k) for k in range(3)) if y in mois]     # lissage 3 mois (rapport des sommes)
        sp, sc, sv = sum(x["paye"] for x in win), sum(x["contenus"] for x in win), sum(x["views"] for x in win)
        serie.append({"ym": ym, "paye": round(m["paye"], 2), "contenus": m["contenus"], "views": m["views"],
                      "par_contenu": round(m["paye"] / m["contenus"], 4), "par_visionnage": round(m["paye"] / m["views"], 4),
                      "lisse_contenu": round(sp / sc, 4), "lisse_visionnage": round(sp / sv, 4), "estime": m["estime"]})
    lst = [{"label": t["label"], "genre": t["genre"], "cout": round(t["cout"], 2), "views": t["views"],
            "par_visionnage": round(t["cout"] / t["views"], 4), "hours": round(t["secs"] / 3600, 1) if t["secs"] else None,
            "n_mois": len(t["mois"]), "estime": t["estime"]} for t in titres.values()]
    rentables = sorted((t for t in lst if t["views"] >= 2), key=lambda t: (t["par_visionnage"], -t["views"]))[:8]
    chers = sorted(lst, key=lambda t: (-t["par_visionnage"], t["label"]))[:8]
    paye_vu = sum(m["paye"] for m in mois.values())
    return {
        "niveau": niveau, "devise": dev, "devises_ignorees": sorted(d for d in devises if d != dev),
        "premier": premier, "total": round(total, 2), "paye_avec_visionnage": round(paye_vu, 2),
        "n_contenus": len(titres), "n_views": n_views, "hours": round(secs / 3600, 1) if secs else None,
        "durees_completes": bool(n_views) and n_dur >= 0.9 * n_views,
        "par_contenu": round(total / len(titres), 4) if titres else None,
        "par_visionnage": round(total / n_views, 4) if n_views else None,
        "par_heure": round(total / (secs / 3600), 4) if secs and n_dur >= 0.9 * n_views else None,
        "vides": vides, "n_vides": len(vides), "paye_vides": round(sum(v["montant"] for v in vides), 2),
        "hors_couverture": hors,
        "inconnu": [{"ym": ym, "views": n} for ym, n in sorted(inconnu.items())],
        "mois": serie, "tendance": tendance([{"ym": s["ym"], "paye": s["paye"], "contenus": s["contenus"] if niveau == "contenu" else s["views"]}
                                          for s in serie]),
        "rentables": rentables, "chers": chers,
        "estime": any(m["estime"] for m in mois.values()),
    }


# ------------------------------------------------------------------ assemblage
class Abonnements:
    """Construit les réponses de /api/abonnements à partir du fichier personnel, de la grille et du modèle (facultatif)."""

    def __init__(self, cfg, model=None, today=None, grille=None):
        self.cfg, self.m = cfg, model
        self.regl = reglages(cfg)
        self.user = load_user(cfg)
        self.grille = grille or Grille.charger(_root_path(cfg, self.regl["grille"]) if self.regl.get("grille") else None)
        self.afficher = afficher_montants(cfg, self.user)
        self.today = D(today) if today else dt.date.today()
        self.decl, self.erreurs = [], []
        for raw in self.user["abonnements"]:
            try:
                self.decl.append(valider(raw, self.grille, self.regl["pays_par_defaut"]))
            except (ValueError, TypeError) as e:
                self.erreurs.append(f"{raw.get('id') or raw.get('service') or '?'} : {e}")
        self.decisions = [d for d in self.user["rapprochements"] if isinstance(d, dict) and d.get("abonnement") and d.get("operation")]
        self._calc = None

    # --- calcul
    def confirmes(self, aid):
        return {d["echeance"]: d for d in self.decisions if d["abonnement"] == aid and d["decision"] == "confirme"
                and d.get("montant") is not None}

    def calcul(self):
        if self._calc is None:
            self._calc = {a["id"]: calculer(a, self.grille, self.confirmes(a["id"]), self.today) for a in self.decl}
        return self._calc

    def montants_connus(self):
        """Pour le contrôle de confidentialité : tous les montants que cette couche peut produire."""
        out = set()
        for r in self.calcul().values():
            out |= {round(c["montant"], 2) for c in r["cycles"] if c["montant"]}
        out |= {round(t["prix_mensuel"], 2) for t in self.grille.tarifs}
        return out

    def _ops(self):
        return self.m.ops if self.m is not None else []

    # --- qui paie
    def _personnes(self):
        at = getattr(self.m, "attrib", None)
        return [p for p in at.personnes() if not p.get("implicite")] if at else [{"id": "moi", "nom": tr("Moi", "Me")}]

    def part(self, a):
        """Part de cet abonnement portée par la vue affichée (« Moi », une personne, ou tout le foyer = 1)."""
        keep = getattr(self.m, "vue_keep", {"moi"}) if self.m is not None else {"moi"}
        if keep is None:
            return 1.0
        ids = {p["id"] for p in self._personnes()}
        pay = a.get("qui_paie") or "moi"
        if pay == "foyer":
            part = [x for x in (a.get("partage") or sorted(ids)) if x in ids] or ["moi"]
            return len(keep & set(part)) / len(part)
        return 1.0 if (pay if pay in ids else "moi") in keep else 0.0

    def qui_paie_txt(self, a):
        noms = {p["id"]: p["nom"] for p in self._personnes()}
        pay = a.get("qui_paie") or "moi"
        if pay == "foyer":
            part = [noms[x] for x in (a.get("partage") or list(noms)) if x in noms]
            return tr('le foyer, à parts égales', 'the household, split equally') + (f" ({', '.join(part)})" if len(part) > 1 else "")
        return noms.get(pay, tr("Moi", "Me"))

    def _couverture(self, source):
        """Couverture d'un export pour savoir si « rien regardé » est une information. Pour les historiques complets
        (Netflix, Spotify étendu), l'export prouve l'absence d'activité jusqu'à sa date d'export."""
        if self.m is None:
            return []
        from .model import IMPORT_TO_SOURCE
        out = []
        for i in self.m.imports:
            if IMPORT_TO_SOURCE.get(i["source"]) != source or not i["cov_start"]:
                continue
            end = i["cov_end"]
            if i["source"] in ("netflix_full", "netflix_simple", "spotify", "prime_video") and i.get("export_date"):
                end = max(end, i["export_date"])
            out.append((i["cov_start"], end))
        return out

    def _views(self, source):
        if self.m is None:
            return []
        out = []
        for lst in self.m.events.values():
            for e in lst:
                if e["source"] == source:
                    dur = e["meta"].get("duration_s") or (e["meta"].get("ms", 0) / 1000 if source == "spotify" else None)
                    out.append({"date": e["date"], "title": e["title"], "duration_s": dur})
        return out

    def part_charges(self, calc):
        """Part des abonnements dans les charges fixes de chaque mois bancaire complet (EUR seulement)."""
        if self.m is None or not self.m.months:
            return None
        par_mois = defaultdict(float)
        for r in calc.values():
            for c in r["cycles"]:
                if c["montant"] is not None and c["devise"] == "EUR":
                    par_mois[c["echeance"][:7]] += c["montant"]
        rows = []
        for ym, mo in sorted(self.m.months.items()):
            if mo["complete"] and mo["fixed"] > 0 and ym in par_mois:
                rows.append({"ym": ym, "part": round(par_mois[ym] / mo["fixed"], 4)})
        if not rows:
            return None
        return {"mois": rows, "part": round(sum(r["part"] for r in rows) / len(rows), 4), "n_mois": len(rows),
                "note": tr('Abonnements déclarés ÷ charges fixes du mois (loyer, abonnements, banque… selon les hypothèses), sur les mois bancaires complets. Un abonnement prélevé sur le compte fait déjà partie de ces charges.', 'Declared subscriptions ÷ fixed monthly expenses (rent, subscriptions, banking… according to the assumptions), for complete banking months. A subscription debited from the account is already part of those expenses.')}

    # --- API
    def catalogue(self):
        M = self.afficher
        services = []
        for key, s in self.grille.services.items():
            pays = {}
            for p in self.grille.pays_de(key):
                fl = []
                for f in self.grille.formules(key, p):
                    lst = self.grille.by[(key, p, f)]
                    fin = self.grille.fins.get((key, p, f))
                    x = {"nom": f, "depuis": lst[0]["du"], "retiree": fin["fin"] if fin else None, "rythme": self.grille.rythme(key, p, f),
                         "a_verifier": any(t.get("statut") == "a_verifier" for t in lst), "n_tarifs": len(lst)}
                    if is_en():
                        x["nom_label"] = _plan_label(self.grille, key, p, f)
                    if M:
                        x["prix_actuel"] = lst[-1]["prix_mensuel"]
                        x["hausses"] = self.grille.hausses(key, p, f)
                        x["sources"] = sorted({t["source"] for t in lst})
                    fl.append(x)
                pays[p] = {"formules": fl, "options": [{"key": o, "nom": _EN_OPTIONS.get(o, self.grille.options_noms.get(o, o)) if is_en() else self.grille.options_noms.get(o, o)} for o in self.grille.options(key, p)],
                           "devise": self.grille.devise(p)}
            services.append({"key": key, "nom": s.get("nom", key), "source": s.get("source"), "niveau": s.get("niveau"), "pays": pays})
        codes = sorted(set(self.grille.pays) | set(PAYS))
        return {"services": services, "releve": self.grille.releve,
                "pays": [{"code": c, "nom": pays_nom(c, self.grille), "grille": c in self.grille.pays,
                          "devise": self.grille.devise(c)} for c in codes],
                "pays_par_defaut": self.regl["pays_par_defaut"], "moyens": _moyens()}

    def _decl_out(self, a, r):
        M = self.afficher
        out = {k: a.get(k) for k in ("id", "service", "nom", "formule", "options", "pays", "debut", "fin", "jour", "moyen")}
        out["nom_service"] = a.get("nom") or self.grille.nom(a["service"])
        out["moyen_label"] = _moyens().get(a["moyen"], a["moyen"])
        if is_en():
            out["formule_label"] = _plan_label(self.grille, a["service"], a["pays"], a.get("formule"))
        out["qui_paie"], out["partage"] = a.get("qui_paie") or "moi", a.get("partage") or []
        out["qui_paie_txt"], out["part_vue"] = self.qui_paie_txt(a), round(self.part(a), 4)
        out["n_echeances"] = len(r["cycles"])
        out["rythme"] = r["rythme"]
        out["rythme_saisi"] = a.get("rythme")
        out["statuts"] = dict(Counter(c["statut"] for c in r["cycles"]))
        out["messages"] = r["messages"]
        out["a_verifier"] = any(c["a_verifier"] for c in r["cycles"])
        out["pauses"] = r["pauses"]
        keep = ("du", "au", "n", "devise", "source", "statut", "pays", "formule", "options", "a_verifier") + (("notes",) if M else ())
        out["periodes"] = [{k: p[k] for k in keep} | ({"montant": p["montant"]} if M else {}) for p in r["periodes"]]
        if is_en():
            for period in out["periodes"]:
                period["formule_label"] = _plan_label(self.grille, a["service"], period["pays"], period["formule"])
        out["periodes_saisies"] = [{k: v for k, v in p.items() if M or k != "montant"} for p in a.get("periodes") or []]
        if M:
            out["montant_saisi"] = a.get("montant")
            out["devise_saisie"] = a.get("devise")
            out["hausses"] = r["hausses"]
            out["totaux"] = totaux(r["cycles"])
            out["grille_hausses"] = self.grille.hausses(a["service"], a["pays"], a["formule"], a["debut"]) if a.get("formule") else []
        else:
            out["n_hausses"] = len(r["hausses"])
        return out

    def overview(self):
        M = self.afficher
        calc = self.calcul()
        ops = self._ops()
        cands = []
        for a in self.decl:
            cands += candidats(a, calc[a["id"]]["cycles"], ops, self.grille, self.regl, self.decisions)
        cands.sort(key=lambda x: (x["echeance"], x["abonnement"], x["date"]), reverse=True)
        # agrégats par mois et par an, par devise et par statut
        par_mois = defaultdict(lambda: defaultdict(lambda: {"estime": 0.0, "confirme": 0.0}))
        for r in calc.values():
            for c in r["cycles"]:
                if c["montant"] is not None:
                    par_mois[c["echeance"][:7]][c["devise"]]["estime" if c["statut"] == "estime" else "confirme"] += c["montant"]
        # coût par contenu : par service ayant une source de visionnages
        contenus = {}
        for key in sorted({a["service"] for a in self.decl}):
            s = self.grille.services.get(key) or {}
            src = s.get("source")
            if not src:
                continue
            # la part de la vue affichée : un abonnement payé par quelqu'un d'autre ne coûte rien à cette vue,
            # un abonnement du foyer lui coûte sa part ; les contenus comptés sont ceux de la vue
            decls = [a for a in self.decl if a["service"] == key]
            parts = {a["id"]: self.part(a) for a in decls}
            if not any(parts.values()):
                contenus[key] = {"service": key, "nom": s.get("nom", key), "source": src, "part": 0,
                                 "paye_par": tr(" et ", " and ").join(self.qui_paie_txt(a) for a in decls)}
                continue
            cycles = [dict(c, montant=c["montant"] * parts[a["id"]] if c["montant"] is not None else None)
                      for a in decls for c in calc[a["id"]]["cycles"]]
            cons = consommation(cycles, self._views(src), self._couverture(src), s.get("niveau"))
            cons["part"] = round(min(parts.values()), 4) if len(set(parts.values())) == 1 else None
            hikes = sorted({h["date"] for a in self.decl if a["service"] == key for h in calc[a["id"]]["hausses"]})
            cons["reperes"] = [{"date": h} for h in hikes]
            cons["service"], cons["nom"], cons["source"] = key, s.get("nom", key), src
            contenus[key] = cons if M else self._sans_montant_conso(cons)
        out = {
            "argent_visible": M,
            "reglage_config": "afficher_montants" in (self.cfg.get("abonnements") or {}),
            "tarifs_indicatifs": tr(f"Prix publics relevés le {_fr(self.grille.releve)} (presse et pages officielles) ; chaque prix a sa source. "
                                 "Les montants « estimés » viennent de cette grille tant que tu ne les as pas confirmés ou corrigés.",
                                 f"Public prices recorded on {_fr(self.grille.releve)} (press and official pages); each price has a source. "
                                 "Estimated amounts come from this reference list until you confirm or correct them."),
            "catalogue": self.catalogue(),
            "abonnements": [self._decl_out(a, calc[a["id"]]) for a in self.decl],
            "problemes": self.erreurs,
            "contenus": contenus,
            "part_charges": self.part_charges(calc),
            "banque": bool(self._ops()),
            "n_candidats": len(cands),
            # Bulles d'aide de la vue : une liste de phrases courtes par sujet.
            "methode": {
                "contenu": [tr("Un contenu = un film, ou une saison d'une série.", 'One title = one film or one season of a series.'),
                            tr('Chaque période de facturation est répartie à parts égales entre les contenus regardés pendant cette période.', 'Each billing period is divided equally between the titles watched during that period.'),
                            tr('Un contenu regardé sur plusieurs périodes reçoit une part dans chacune ; son coût est la somme de ses parts.', 'A title watched across several periods receives a share in each; its cost is the sum of those shares.'),
                            tr("Chiffre du haut : total payé ÷ contenus distincts. Courbe : part d'un contenu dans le mois.", 'Headline figure: total paid ÷ distinct titles. Chart: the share allocated to a title in the month.')],
                "visionnage": [tr('Une lecture = un épisode, un film ou un titre écouté.', 'One play = one episode, film or track listened to.'),
                               tr('Chaque période de facturation est répartie à parts égales entre ses lectures.', 'Each billing period is divided equally between its plays.')],
                "temps": [tr("Total payé ÷ temps passé, d'après les durées de l'export.", 'Total paid ÷ time spent, using durations from the export.'),
                          tr('Calculé seulement quand presque toutes les lectures ont une durée.', 'Calculated only when almost all plays have a recorded duration.')],
                "tendance": [tr("Deux fenêtres de 12 mois comparées (sinon deux moitiés égales d'au moins 3 mois).", 'Compare two 12-month windows (or two equal periods of at least three months).'),
                             tr('Effet des tarifs : variation de ce que tu paies par mois.', 'Pricing effect: change in what you pay each month.'),
                             tr('Effet de la consommation : variation du nombre de contenus ou de lectures par mois.', 'Usage effect: change in the number of titles or plays per month.'),
                             tr("Décomposition log-additive : les deux effets s'additionnent pour donner la variation totale.", 'Log-additive decomposition: the two effects add up to the total change.')],
                "hausse": [tr("Une hausse s'applique au premier prélèvement à partir de sa date d'effet.", 'A price increase applies to the first payment on or after its effective date.'),
                           tr("Quand la source donne une date « abonnés existants », c'est elle qui compte pour un abonnement déjà en cours.", 'When the source gives an effective date for existing subscribers, that date applies to subscriptions already in progress.')],
                "fiabilite": [tr('Estimé : tiré de la grille des tarifs publics.', 'Estimated: taken from the public reference price list.'),
                              tr('Confirmé : prélèvement retrouvé dans ta banque et validé par toi, ou saisi par toi.', 'Confirmed: bank payment matched and approved by you, or entered by you.'),
                              tr('Inconnu : aucun tarif indicatif. Jamais compté à zéro.', 'Unknown: no reference price. Never treated as zero.')],
                "banque": [tr("Rewind propose les opérations qui ressemblent à un prélèvement : libellé au nom du service ou d'un intermédiaire (PayPal…), somme attendue, date proche de l'échéance (± 3 jours).", 'Rewind suggests transactions that resemble a subscription payment: service or intermediary (PayPal, etc.), expected amount and date near the billing date (± 3 days).'),
                           tr("Rien n'est validé sans toi.", 'Nothing is confirmed without you.'),
                           tr('Deux opérations possibles pour une même échéance : marquées « ambigu ».', 'Two possible transactions for one payment are marked as ambiguous.'),
                           tr('Virements internes et remboursements ne sont jamais proposés.', 'Internal transfers and refunds are never suggested.')],
                "vides": [tr('Mois payé sans rien regarder : compté dans le total, pas dans la courbe.', 'Paid month without viewing: included in the total, not in the chart.'),
                          tr("Période payée en dehors de l'export : ni dans le total, ni « sans visionnage ».", 'Paid period outside export coverage: neither included in the total nor classified as no viewing.'),
                          tr("Lecture hors des périodes d'abonnement connues : coût inconnu, jamais compté à zéro.", 'Play outside known subscription periods: cost unknown, never treated as zero.')],
            },
        }
        if M:
            out["candidats"] = [c | {"libelle": _clean(c["libelle"])} for c in cands[:300]]
            out["par_mois"] = [{"ym": ym, "devises": {d: {k: round(v, 2) for k, v in x.items()} for d, x in sorted(dv.items())}}
                               for ym, dv in sorted(par_mois.items())]
            par_an = defaultdict(lambda: defaultdict(lambda: {"estime": 0.0, "confirme": 0.0, "n_mois": 0}))
            for ym, dv in par_mois.items():
                for d, x in dv.items():
                    y = par_an[ym[:4]][d]
                    y["estime"] += x["estime"]
                    y["confirme"] += x["confirme"]
                    y["n_mois"] += 1
            out["par_an"] = [{"annee": y, "devises": {d: {k: round(v, 2) for k, v in x.items()} for d, x in sorted(dv.items())}}
                             for y, dv in sorted(par_an.items())]
            out["total"] = totaux([c for r in calc.values() for c in r["cycles"]])
        return out

    @staticmethod
    def _sans_montant_conso(c):
        """Réglage désactivé : seulement des nombres de contenus, des pourcentages et des nombres de mois."""
        t = c["tendance"] or {}
        if "paye_par" in c:
            return c
        return {"service": c["service"], "nom": c["nom"], "source": c["source"], "premier": c["premier"], "part": c.get("part"),
                "n_contenus": c["n_contenus"], "n_views": c["n_views"], "n_vides": c["n_vides"],
                "inconnu": c["inconnu"], "hors_couverture": c["hors_couverture"],
                "tendance": {k: v for k, v in t.items() if not k.startswith("_")} if t else None}

    def chercher(self, raw):
        """Mode « je sais que j'ai payé ce mois-là ». Deux usages, jamais de validation automatique :
        - avec « date » : toutes les sorties d'argent à ± N jours de cette date, quel que soit leur libellé ;
        - avec « operation » (celle qu'on vient de reconnaître) : les opérations au même libellé, une par échéance
          non confirmée, au même décalage de jours. Elles sont proposées ; c'est la vue qui les fait confirmer."""
        if not self.afficher:
            raise ValueError(tr("affiche d'abord les montants dans la vue Abonnements", 'first enable amounts in the Subscriptions view'))
        a = next((x for x in self.decl if x["id"] == raw.get("abonnement")), None)
        if a is None:
            raise ValueError(tr('abonnement inconnu', 'unknown subscription'))
        cycles = self.calcul()[a["id"]]["cycles"]
        if not cycles:
            raise ValueError(tr('aucune échéance pour cet abonnement', 'no payments due for this subscription'))
        tol = float(self.regl["tolerance"])
        noms = {x["id"]: x.get("nom") or self.grille.nom(x["service"]) for x in self.decl}
        pris = {d["operation"]: d["abonnement"] for d in self.decisions if d["decision"] == "confirme"}
        rejet = {d["operation"] for d in self.decisions if d["decision"] == "rejete" and d["abonnement"] == a["id"]}
        sorties = [o for o in self._ops() if o["amount"] < 0 and o["kind"] not in EXCLUS]

        def oid(o):
            return f"{o['key']}#{o['occ']}"

        def cycle_de(d):
            for c in cycles:
                if c["echeance"] <= d <= c["au"]:
                    return c
            return min(cycles, key=lambda c: abs((D(c["echeance"]) - D(d)).days))

        def ligne(o, c, ref):
            out = {"operation": oid(o), "date": o["date"], "libelle": _clean(o["description"]), "montant": round(-o["amount"], 2),
                   "devise": c["devise"], "echeance": c["echeance"], "attendu": c["montant"],
                   "meme_montant": c["montant"] is not None and abs(-o["amount"] - c["montant"]) <= tol,
                   "ecart_jours": (D(o["date"]) - ref).days}
            if oid(o) in pris:
                out["confirme_pour"] = noms.get(pris[oid(o)], tr('un autre abonnement', 'another subscription'))
            return out

        op = raw.get("operation")
        if op is None:
            date = _date(raw.get("date"), "date", True)
            try:
                jours = max(1, min(31, int(raw.get("jours") or 7)))
            except (TypeError, ValueError):
                raise ValueError(tr('nombre de jours attendu', 'number of days expected'))
            ref = D(date)
            rows = [ligne(o, cycle_de(o["date"]), ref) for o in sorties if abs((D(o["date"]) - ref).days) <= jours]
            rows.sort(key=lambda x: (abs(x["ecart_jours"]), x["date"], x["libelle"]))
            return {"mode": "fenetre", "date": date, "jours": jours, "operations": rows[:200],
                    "mois_couvert": self.m is not None and date[:7] in self.m.months}
        if not isinstance(op, str) or not re.fullmatch(r"[0-9a-f]{6,64}#\d{1,4}", op):
            raise ValueError(tr('opération invalide', 'invalid transaction'))
        o0 = next((o for o in sorties if oid(o) == op), None)
        if o0 is None:
            raise ValueError(tr("opération introuvable dans les exports Bankin'", 'transaction not found in the Bankin’ exports'))

        def cle(o):       # libellé sans ses chiffres (date, numéro de carte, référence) : « CB NETFLIX 0412 » = « CB NETFLIX 0512 »
            return " ".join(re.sub(r"\d+", " ", norm(o["description"])).split())

        c0 = cycle_de(o0["date"])
        decalage = (D(o0["date"]) - D(c0["echeance"])).days
        memes = [o for o in sorties if cle(o) == cle(o0) and oid(o) != op and oid(o) not in pris and oid(o) not in rejet]
        rows, pris_ici, sans = [], set(), 0
        for c in cycles:
            if c["source"] == "banque" or c is c0:
                continue
            cible = D(c["echeance"]) + dt.timedelta(days=decalage)
            proches = sorted((o for o in memes if oid(o) not in pris_ici and abs((D(o["date"]) - cible).days) <= 5),
                             key=lambda o: (abs((D(o["date"]) - cible).days), o["date"]))
            if not proches:
                sans += 1
                continue
            pris_ici.add(oid(proches[0]))
            rows.append(ligne(proches[0], c, cible) | {"ambigu": len(proches) > 1})
        rows.sort(key=lambda x: x["date"], reverse=True)
        return {"mode": "similaires", "reference": ligne(o0, c0, D(o0["date"])), "operations": rows, "n_sans": sans}

    def apercu(self, raw):
        """Aperçu d'une déclaration non enregistrée (formulaire) : périodes générées, hausses, messages."""
        a = valider(raw, self.grille, self.regl["pays_par_defaut"])
        r = calculer(a, self.grille, self.confirmes(a["id"]), self.today)
        return self._decl_out(a, r)


_MONEY = re.compile(r"\d[\d\s.,]*\s?(€|EUR\b)|(€|\bEUR)\s?\d[\d.,]*", re.I)


def _fr(d):
    from .insights import fr_date
    return fr_date(D(d).isoformat(), lang="en" if is_en() else "fr") if d else "?"


def _clean(s):
    return _MONEY.sub("··€", s) if s else s


# ------------------------------------------------------------------ écritures (POST locaux)
def enregistrer(cfg, raw, grille=None):
    """Ajoute ou remplace une déclaration. Un champ absent de la requête (ex. montants, quand l'affichage des montants est
    désactivé et que le formulaire ne les montre pas) garde sa valeur enregistrée."""
    grille = grille or Grille.charger(_root_path(cfg, reglages(cfg)["grille"]) if reglages(cfg).get("grille") else None)
    with _lock:
        data = load_user(cfg)
        old = next((x for x in data["abonnements"] if raw.get("id") and x.get("id") == raw.get("id")), None)
        if old:
            raw = dict(raw)
            for k in ("periodes", "montant", "devise"):
                if k not in raw and k in old:
                    raw[k] = old[k]
        a = valider(raw, grille, reglages(cfg)["pays_par_defaut"])
        lst = [x for x in data["abonnements"] if x.get("id") != a["id"]]
        pos = next((i for i, x in enumerate(data["abonnements"]) if x.get("id") == a["id"]), len(lst))
        lst.insert(pos, a)
        data["abonnements"] = lst
        save_user(cfg, data)
    return {"ok": True, "id": a["id"]}


def supprimer(cfg, aid):
    with _lock:
        data = load_user(cfg)
        n = len(data["abonnements"])
        data["abonnements"] = [x for x in data["abonnements"] if x.get("id") != aid]
        data["rapprochements"] = [d for d in data["rapprochements"] if d.get("abonnement") != aid]
        if len(data["abonnements"]) == n:
            raise ValueError(tr('abonnement inconnu', 'unknown subscription'))
        save_user(cfg, data)
    return {"ok": True}


def decider(cfg, model, raw):
    """Confirme ou rejette une opération proposée. Rien n'est jamais confirmé sans cet appel."""
    aid, ech, op, dec = raw.get("abonnement"), raw.get("echeance"), raw.get("operation"), raw.get("decision")
    if dec not in ("confirme", "rejete", "annuler"):
        raise ValueError(tr('décision : confirme, rejete ou annuler', 'decision: confirme, rejete or annuler'))
    _date(ech, "échéance", True)
    if not isinstance(op, str) or not re.fullmatch(r"[0-9a-f]{6,64}#\d{1,4}", op):
        raise ValueError(tr('opération invalide', 'invalid transaction'))
    with _lock:
        data = load_user(cfg)
        if not any(x.get("id") == aid for x in data["abonnements"]):
            raise ValueError(tr('abonnement inconnu', 'unknown subscription'))
        data["rapprochements"] = [d for d in data["rapprochements"]
                                  if not (d.get("abonnement") == aid and (d.get("operation") == op or (dec == "confirme" and d.get("echeance") == ech and d.get("decision") == "confirme")))]
        if dec != "annuler":
            d = {"abonnement": aid, "echeance": ech, "operation": op, "decision": dec}
            if dec == "confirme":
                key, occ = op.split("#")
                o = next((o for o in (model.ops if model is not None else []) if o["key"] == key and o["occ"] == int(occ)), None)
                if o is None:
                    raise ValueError(tr("opération introuvable dans les exports Bankin'", 'transaction not found in the Bankin’ exports'))
                d["montant"], d["date"] = round(-o["amount"], 2), o["date"]
            data["rapprochements"].append(d)
        save_user(cfg, data)
    return {"ok": True}


def regler_affichage(cfg, raw):
    if "afficher_montants" in (cfg.get("abonnements") or {}):
        raise ValueError(tr('réglage fixé dans config.json (abonnements.afficher_montants)', 'setting is fixed in config.json (abonnements.afficher_montants)'))
    with _lock:
        data = load_user(cfg)
        data["afficher_montants"] = bool(raw.get("afficher_montants"))
        save_user(cfg, data)
    return {"ok": True}
