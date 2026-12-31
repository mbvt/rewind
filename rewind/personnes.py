"""Profils et personnes : qui a vraiment regardé ou écouté.

Un compte partagé mélange plusieurs personnes. L'export dit le profil (Netflix) ou l'appareil (Spotify, Prime Video) ;
l'utilisateur dit à qui ils correspondent, dans un fichier personnel jamais versionné (`personnes.json` par défaut,
modèle : `personnes.exemple.json`) :

  {"personnes":  [{"id": "moi", "nom": "Moi"}, {"id": "p-3f9a1c", "nom": "Partenaire"}],
   "profils":    {"netflix": {"Nom du profil": "p-3f9a1c"}},
   "regles":     [{"id": "r-…", "personne": "p-3f9a1c", "source": "spotify", "appareil": "Partenaire · sonos",
                   "serie": null, "titre": null, "du": null, "au": null, "heures": [7, 9]}],
   "exceptions": {"<uid d'un événement>": "p-3f9a1c"}}

Priorité : exception, puis règle (la plus précise, à égalité la plus récente), puis profil, puis « Moi ».
Rien n'est attribué automatiquement : tout vient d'une décision enregistrée ici. Tout est recalculé au chargement,
sans réimport. « netflix_profiles » (config.json) reste compris : un profil qui n'y figure pas et qui n'est attribué
à personne ici va dans « Autres profils », masqué par défaut comme avant.
"""
from __future__ import annotations

from .i18n import tr, is_en

import copy
import json
import re
import secrets
import threading
import unicodedata
from pathlib import Path

MOI = "moi"
AUTRES = "autres-profils"
FOYER = "foyer"
SOURCES = ("netflix", "spotify", "prime")          # sources où plusieurs personnes peuvent partager un compte
CRITERES = ("profil", "appareil", "serie", "titre", "du", "au", "heures")
_lock = threading.Lock()
_annuler: list = []                                 # états précédents du fichier (annulation, 20 au plus)


def _norm(s) -> str:
    return unicodedata.normalize("NFC", str(s or "")).casefold().strip()


def chemin(cfg) -> Path:
    f = (cfg.get("personnes") or {}).get("fichier") or "personnes.json"
    p = Path(f)
    return p if p.is_absolute() else Path(cfg["_root"]) / p


def vide() -> dict:
    return {"personnes": [{"id": MOI, "nom": "Moi"}], "profils": {}, "regles": [], "exceptions": {}}


def charger(cfg) -> dict:
    p = chemin(cfg)
    if not p.exists():
        return vide()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(tr(f"{p.name} illisible : corrige-le ou supprime-le", f"{p.name} unreadable: correct or delete it"))
    return valider(raw)


def stamp(cfg):
    p = chemin(cfg)
    return p.stat().st_mtime_ns if p.exists() else None


def _texte(v, quoi, n=80):
    if v is None or v == "":
        return None
    if not isinstance(v, str) or len(v) > n or any(ord(c) < 32 for c in v):
        raise ValueError(tr(f"{quoi} : texte de {n} caractères au plus", f"{quoi}: text of at most {n} characters"))
    return v.strip() or None


def _date(v, quoi):
    v = _texte(v, quoi, 10)
    if v is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        raise ValueError(tr(f"{quoi} : date AAAA-MM-JJ attendue", f"{quoi}: expected date YYYY-MM-DD"))
    return v


def valider_regle(r: dict, ids: set) -> dict:
    if not isinstance(r, dict):
        raise ValueError(tr("règle : objet attendu", "rule: object expected"))
    out = {"id": _texte(r.get("id"), tr("règle : id", "rule: ID"), 40) or "r-" + secrets.token_hex(4),
           "personne": r.get("personne"), "source": r.get("source")}
    if out["personne"] not in ids:
        raise ValueError(tr("règle : personne inconnue", "rule: unknown person"))
    if out["source"] not in SOURCES:
        raise ValueError(tr("règle : source netflix, spotify ou prime", "rule: source netflix, spotify or prime"))
    for k in ("profil", "appareil", "serie", "titre"):
        v = _texte(r.get(k), tr(f"règle : {k}", f"rule: {k}"), 300)
        if v:
            out[k] = v
    for k in ("du", "au"):
        v = _date(r.get(k), tr(f"règle : {k}", f"rule: {k}"))
        if v:
            out[k] = v
    if out.get("du") and out.get("au") and out["au"] < out["du"]:
        raise ValueError(tr("règle : la fin précède le début", "rule: end precedes start"))
    h = r.get("heures")
    if h not in (None, [], ""):
        if not (isinstance(h, list) and len(h) == 2 and all(isinstance(x, int) and 0 <= x <= 24 for x in h) and h[0] != h[1]):
            raise ValueError(tr("règle : créneau [heure de début, heure de fin] entre 0 et 24", "rule: time slot [start hour, end hour] between 0 and 24"))
        out["heures"] = h
    if not any(k in out for k in CRITERES):
        raise ValueError(tr("règle : au moins un critère (profil, appareil, série, titre, période ou créneau)", "rule: at least one criterion (profile, device, series, title, period or time slot)"))
    if not re.fullmatch(r"[\w-]+", out["id"]):
        raise ValueError(tr("règle : identifiant invalide", "rule: invalid identifier"))
    if r.get("note"):
        out["note"] = _texte(r.get("note"), tr("règle : note", "rule: note"), 120)
    return out


def valider(raw) -> dict:
    if not isinstance(raw, dict):
        raise ValueError(tr("personnes.json : objet attendu", "personnes.json: object expected"))
    pers, ids = [], set()
    for p in raw.get("personnes") or []:
        pid = _texte(p.get("id"), "personne : id", 40)
        nom = _texte(p.get("nom"), "personne : nom", 40)
        if not pid or not nom or not re.fullmatch(r"[\w-]+", pid) or pid in ids or pid in (AUTRES, FOYER):
            raise ValueError(tr("personne : id et nom requis, id unique", "person: ID and name required, unique ID"))
        ids.add(pid)
        pers.append({"id": pid, "nom": nom})
    if MOI not in ids:
        pers.insert(0, {"id": MOI, "nom": "Moi"})
        ids.add(MOI)
    profils = {}
    for src, m in (raw.get("profils") or {}).items():
        if src not in SOURCES or not isinstance(m, dict):
            raise ValueError(tr("profils : { source : { profil : personne } }", "profiles: { source: { profile: person } }"))
        profils[src] = {}
        for prof, pid in m.items():
            if pid not in ids | {AUTRES}:
                raise ValueError(tr(f"profil « {prof} » : personne inconnue", f"profile “{prof}”: unknown person"))
            profils[src][_texte(prof, "profil", 120) or ""] = pid
    regles = [valider_regle(r, ids) for r in raw.get("regles") or []]
    exc = {}
    for u, pid in (raw.get("exceptions") or {}).items():
        if pid not in ids or not re.fullmatch(r"[0-9a-f]{8,64}", str(u)):
            raise ValueError(tr("exceptions : { uid : personne }", "exceptions: { uid: person }"))
        exc[u] = pid
    return {"personnes": pers, "profils": profils, "regles": regles, "exceptions": exc}


def enregistrer(cfg, data: dict) -> dict:
    data = valider(data)
    p = chemin(cfg)
    with _lock:
        avant = charger(cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(p)
        _annuler.append(avant)
        del _annuler[:-20]
    return data


def annuler(cfg) -> dict:
    with _lock:
        if not _annuler:
            raise ValueError(tr("rien à annuler", "nothing to undo"))
        prec = _annuler.pop()
    p = chemin(cfg)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(prec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)
    return prec


# ------------------------------------------------------------------ correspondance
def serie(e) -> str:
    """Ce qu'on désigne d'un mot : la série d'un épisode (« Série: Saison 1: Épisode » → « Série »), le film entier,
    l'artiste ou l'émission d'une écoute Spotify."""
    if e["source"] == "spotify":
        return e.get("subtitle") or e.get("title") or ""
    t = e.get("title") or ""
    parts = t.split(": ")
    return parts[0] if len(parts) >= 3 else t


def heure(e):
    s = e.get("start")
    return int(s[11:13]) if s and len(s) >= 13 else None


def correspond(r: dict, e: dict) -> bool:
    if r["source"] != e["source"]:
        return False
    m = e.get("meta") or {}
    if "profil" in r and _norm(r["profil"]) != _norm(m.get("profile")):
        return False
    if "appareil" in r and _norm(r["appareil"]) != _norm(m.get("device")):
        return False
    if "serie" in r and _norm(r["serie"]) != _norm(serie(e)):
        return False
    if "titre" in r and _norm(r["titre"]) != _norm(e.get("title")):
        return False
    if "du" in r and e["date"] < r["du"]:
        return False
    if "au" in r and e["date"] > r["au"]:
        return False
    if "heures" in r:
        h = heure(e)
        a, b = r["heures"]
        if h is None or not (a <= h < b if a < b else (h >= a or h < b)):      # créneau qui passe minuit : [22, 2]
            return False
    return True


class Attribution:
    """Décide à qui revient chaque événement. Construite une fois par chargement du modèle."""

    def __init__(self, cfg, doc=None):
        self.doc = doc if doc is not None else charger(cfg)
        self.noms = {p["id"]: p["nom"] for p in self.doc["personnes"]}
        mine = [_norm(p) for p in cfg.get("netflix_profiles") or []]
        self.mine = set(mine)
        self.profils = {src: {_norm(k): v for k, v in m.items()} for src, m in self.doc["profils"].items()}
        # la plus précise d'abord ; à égalité, la plus récente (dernière du fichier)
        order = sorted(enumerate(self.doc["regles"]), key=lambda x: (-sum(k in x[1] for k in CRITERES), -x[0]))
        self.regles = [r for _, r in order]
        self.exc = self.doc["exceptions"]
        self.autres_utilise = False

    def qui(self, e) -> str:
        if e["source"] not in SOURCES:
            return MOI
        pid = self.exc.get(e["uid"])
        if pid:
            return pid
        for r in self.regles:
            if correspond(r, e):
                return r["personne"]
        prof = (e.get("meta") or {}).get("profile")
        if prof is not None:
            pid = self.profils.get(e["source"], {}).get(_norm(prof))
            if pid:
                return pid
            if e["source"] == "netflix" and self.mine and _norm(prof) not in self.mine:
                self.autres_utilise = True
                return AUTRES
        return MOI

    def personnes(self):
        out = list(self.doc["personnes"])
        if self.autres_utilise or any(v == AUTRES for m in self.doc["profils"].values() for v in m.values()):
            out.append({"id": AUTRES, "nom": "Autres profils", "implicite": True})
        return out

    def nom(self, pid):
        return "Autres profils" if pid == AUTRES else self.noms.get(pid, pid)


def vue_ids(vue, attribution) -> set | None:
    """« moi » (défaut), un identifiant de personne, ou « foyer » (tout le monde, y compris les autres profils)."""
    if vue in (None, "", MOI):
        return {MOI}
    if vue == FOYER:
        return None
    if vue == AUTRES or vue in attribution.noms:
        return {vue}
    raise ValueError(tr("vue inconnue", "unknown view"))


# ------------------------------------------------------------------ écritures (API locale)
def _nouvel_id(doc):
    while True:
        pid = "p-" + secrets.token_hex(3)
        if pid not in {p["id"] for p in doc["personnes"]}:
            return pid


def modifier(cfg, action: str, body: dict, evenements=None) -> dict:
    """Actions de l'écran « Qui regarde ? » et du bouton « Ce n'est pas moi ». evenements : uid → événement (pour
    vérifier qu'une exception porte sur un vrai visionnage)."""
    if not isinstance(body, dict):
        raise ValueError(tr("corps JSON attendu", "JSON body expected"))
    doc = copy.deepcopy(charger(cfg))
    ids = {p["id"] for p in doc["personnes"]}
    if action == "personne":                                  # créer ou renommer
        nom = _texte(body.get("nom"), "nom", 40)
        if not nom:
            raise ValueError(tr("nom requis", "name required"))
        pid = body.get("id")
        if pid:
            if pid not in ids:
                raise ValueError(tr("personne inconnue", "unknown person"))
            next(p for p in doc["personnes"] if p["id"] == pid)["nom"] = nom
        else:
            pid = _nouvel_id(doc)
            doc["personnes"].append({"id": pid, "nom": nom})
        enregistrer(cfg, doc)
        return {"id": pid, "nom": nom}
    if action == "supprimer_personne":
        pid = body.get("id")
        if pid == MOI or pid not in ids:
            raise ValueError(tr("« Moi » ne se supprime pas", "“Me” cannot be deleted"))
        doc["personnes"] = [p for p in doc["personnes"] if p["id"] != pid]
        doc["profils"] = {s: {k: v for k, v in m.items() if v != pid} for s, m in doc["profils"].items()}
        doc["regles"] = [r for r in doc["regles"] if r["personne"] != pid]
        doc["exceptions"] = {u: v for u, v in doc["exceptions"].items() if v != pid}
        enregistrer(cfg, doc)
        return {"ok": True}
    if action == "profil":                                    # attribuer un profil entier
        src, prof, pid = body.get("source"), _texte(body.get("profil"), "profil", 120), body.get("personne")
        if src not in SOURCES or prof is None or pid not in ids | {AUTRES}:
            raise ValueError(tr("source, profil et personne requis", "source, profile and person required"))
        doc["profils"].setdefault(src, {})[prof] = pid
        enregistrer(cfg, doc)
        return {"ok": True}
    if action == "regle":
        r = valider_regle(body.get("regle") or {}, ids)
        doc["regles"] = [x for x in doc["regles"] if x["id"] != r["id"]] + [r]
        enregistrer(cfg, doc)
        return {"ok": True, "id": r["id"]}
    if action == "supprimer_regle":
        doc["regles"] = [x for x in doc["regles"] if x["id"] != body.get("id")]
        enregistrer(cfg, doc)
        return {"ok": True}
    if action == "exception":                                 # un visionnage, ou toute une session d'écoute
        uids, pid = body.get("uids") or [], body.get("personne")
        if pid not in ids or not isinstance(uids, list) or not uids or len(uids) > 2000:
            raise ValueError(tr("personne et visionnages requis", "person and viewings required"))
        for u in uids:
            if not isinstance(u, str) or not re.fullmatch(r"[0-9a-f]{8,64}", u) or (evenements is not None and u not in evenements):
                raise ValueError(tr("visionnage inconnu", "unknown viewing"))
            doc["exceptions"][u] = pid
        enregistrer(cfg, doc)
        return {"ok": True, "n": len(uids)}
    if action == "annuler":
        annuler(cfg)
        return {"ok": True}
    raise KeyError(tr("action inconnue", "unknown action"))
