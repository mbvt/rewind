"""Serveur web local : 127.0.0.1 uniquement, aucune ressource externe. Une seule requête sortante possible, sur un clic
explicite : le téléchargement du classement public Netflix (bouton de la vue Top 10), qui n'envoie aucune donnée."""
from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .model import Model
from .i18n import language, localize, tr

WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
_lock = threading.Lock()
_state = {"models": {}, "stamp": None}
MAX_VUES = 4                       # un modèle par « Vue de » (Moi, une autre personne, le foyer…), environ 1 s chacun


def get_model(cfg, vue=None):
    db = Path(cfg["_root"]) / cfg.get("db", "data/rewind.db")
    from .top10 import alias_stamp
    from . import personnes
    # un réimport, un alias Top 10 ou une attribution modifiés rechargent tout
    stamp = (db.stat().st_mtime if db.exists() else None, alias_stamp(cfg), personnes.stamp(cfg))
    vue = vue or personnes.MOI
    key = (vue, language.get())
    with _lock:
        if _state["stamp"] != stamp:
            _state["models"], _state["stamp"] = {}, stamp
        ms = _state["models"]
        if key not in ms:
            if len(ms) >= MAX_VUES:
                ms.pop(next((k for k in ms if k[0] != personnes.MOI), next(iter(ms))))
            ms[key] = Model(cfg, vue)
        return ms[key]


def route(model, path, q):
    lang = "en" if q.get("lang") == ["en"] else "fr"
    with localize(lang):
        return _route(model, path, q, lang)


def _route(model, path, q, lang):
    if path == "/api/meta":
        cfg = getattr(model, "cfg", {})
        return {**model.meta(), "demo": bool(cfg.get("demo")), "demo_dispo": demo_disponible(cfg)}
    if path == "/api/frise":
        return model.frise()
    if path == "/api/day":
        return model.day(q["date"][0], lang=lang)
    if path == "/api/home":
        return model.home(lang=lang)
    if path == "/api/providers":
        from . import depot
        return depot.catalogue(model)
    if path == "/api/usage":
        src = (q.get("src") or [None])[0]
        return model.usage.detail(src) if src else model.usage.overview()
    if path == "/api/top10":
        return model.top10.overview()
    if path == "/api/abonnements":
        return model.abonnements().overview()
    if path == "/api/recap":
        return model.recap(int(q["year"][0]), lang=lang)
    if path == "/api/top":
        return model.top(int(q["year"][0]), lang=lang)
    if path == "/api/random":
        return model.rich_random((q.get("date") or [None])[0])
    if path == "/api/personnes":
        return model.qui_regarde()
    if path == "/api/recherche":
        return model.recherche().search((q.get("q") or [""])[0][:200])
    if path == "/api/fiche":
        return model.recherche().fiche(q["id"][0])
    if path == "/api/jump":
        return model.jump(q["date"][0], q["mode"][0], (q.get("key") or [None])[0], (q.get("dir") or ["next"])[0])
    return None


def abonnement_post(cfg, action, body):
    """Écritures locales de la vue Abonnements (fichier abonnements.json). Aucune requête sortante."""
    from . import abonnements as ab
    if not isinstance(body, dict):
        raise ValueError(tr("corps JSON attendu", "JSON body expected"))
    model = get_model(cfg)
    if action == "apercu":
        return model.abonnements().apercu(body)
    if action == "chercher":
        return model.abonnements().chercher(body)
    if action == "enregistrer":
        return ab.enregistrer(cfg, body)
    if action == "supprimer":
        return ab.supprimer(cfg, body.get("id"))
    if action == "decision":
        return ab.decider(cfg, model, body)
    if action == "reglage":
        return ab.regler_affichage(cfg, body)
    raise KeyError(tr("action inconnue", "unknown action"))


def personnes_post(cfg, action, body):
    """Écritures de l'écran « Qui regarde ? » et du bouton « Ce n'est pas moi » (fichier personnes.json)."""
    from . import personnes
    model = get_model(cfg, personnes.FOYER)
    if action == "apercu":
        return model.apercu_regle((body or {}).get("regle") or {})
    return personnes.modifier(cfg, action, body, {e["uid"] for e in model.partage})


def top10_post(cfg, body):
    """Bouton « Télécharger le classement » : même travail que `rewind top10 --telecharger`. Ne renvoie que des nombres."""
    from . import top10
    if not isinstance(body, dict):
        raise ValueError(tr("corps JSON attendu", "JSON body expected"))
    pays = top10.pays_choisis(cfg, str(body.get("pays") or "")[:60])
    if not all(re.fullmatch(r"[A-Z]{2}", p) for p in pays):
        raise ValueError(tr("pays attendus sous la forme FR ou FR,ES", "countries expected as FR or FR,ES"))
    r = top10.mettre_a_jour(cfg, pays, telecharger=True)
    t = get_model(cfg).top10.overview()["totals"]
    return {"pays": pays, "semaines": (r["import"] or {}).get("semaines"), "pct": t["pct"], "verifiables": t["verifiables"]}


# ---------------------------------------------------------------------------------------------
# Bouton « Essayer avec des données fictives » : la démo tourne dans un second processus, avec sa propre configuration
# (demo/config.json) et sa propre base. Rien n'est partagé avec le Rewind de la personne, pas même la mémoire.
DEMO_CFG = "demo/config.json"
_demo = {"proc": None, "url": None}
_demo_lock = threading.Lock()


def demo_disponible(cfg):
    """La démo est livrée avec le code (dossier demo/). On ne la propose pas depuis la démo elle-même."""
    root = cfg.get("_root")
    return bool(root) and not cfg.get("demo") and (Path(root) / DEMO_CFG).is_file() and (Path(root) / "demo" / "generer.py").is_file()


def lancer_demo(cfg, port_actuel, run=subprocess.run, popen=subprocess.Popen, occupe=None, pret=None, attente=30.0):
    """Génère et importe la démo la première fois, puis la sert sur un autre port. → {"url": …}. Un second clic
    retrouve la démo déjà lancée. Les commandes sont fixes : rien de ce qu'envoie la page n'y entre."""
    occupe, pret = occupe or _occupe, pret or _est_rewind
    if not demo_disponible(cfg):
        raise ValueError(tr("démo indisponible", "demo unavailable"))
    root = Path(cfg["_root"])
    py = sys.executable
    with _demo_lock:
        p = _demo["proc"]
        if p is not None and p.poll() is None:
            return {"url": _demo["url"]}
        dcfg = json.loads((root / DEMO_CFG).read_text(encoding="utf-8"))
        db = root / dcfg.get("db", "demo/rewind-demo.db")
        etapes = [("génération des exports fictifs", ["demo/generer.py"]),
                  ("import", ["-m", "rewind", "import", "--config", DEMO_CFG]),
                  ("Top 10", ["-m", "rewind", "top10", dcfg.get("data_root", "demo/exports") + "/top10/all-weeks-countries.tsv",
                              "--pays", "FR,ES", "--config", DEMO_CFG])]
        if not db.exists():
            for nom, args in etapes:
                try:
                    r = run([py, *args], cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, timeout=600)
                    ok = r.returncode == 0
                except (OSError, subprocess.SubprocessError):
                    ok = False
                if not ok:
                    if db.exists():          # base de démo incomplète : elle sera refaite au prochain essai
                        db.unlink()
                    raise RuntimeError(tr(f"La démo n'a pas pu être préparée (étape : {nom}).", f"The demo could not be prepared (step: {nom})."))
        port = next((x for x in range(PORT + 1, PORT + 40) if x != port_actuel and not occupe(x)), None)
        if port is None:
            raise RuntimeError(tr("Aucun port libre pour lancer la démo.", "No free port to start the demo."))
        try:
            proc = popen([py, "-m", "rewind", "serve", "--config", DEMO_CFG, "--port", str(port), "--sans-navigateur"],
                         cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            raise RuntimeError(tr("La démo n'a pas pu démarrer.", "The demo could not start.")) from None
        fin = time.monotonic() + attente
        while not pret(port):
            if proc.poll() is not None or time.monotonic() > fin:
                proc.terminate()
                raise RuntimeError(tr("La démo n'a pas pu démarrer.", "The demo could not start."))
            time.sleep(0.2)
        _demo.update(proc=proc, url=f"http://127.0.0.1:{port}")
        return {"url": _demo["url"]}


def arreter_demo():
    """La démo s'arrête avec Rewind (fenêtre fermée, Ctrl+C)."""
    p = _demo["proc"]
    if p is not None and p.poll() is None:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
    _demo.update(proc=None, url=None)


def make_handler(cfg):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _local(self):
            """Écritures réservées à la page locale : hôte 127.0.0.1/localhost, même origine, en-tête propre à l'appli
            (un site tiers ne peut ni l'ajouter sans pré-requête CORS, ni se faire passer pour l'hôte local)."""
            origin = self.headers.get("Origin")
            ok_origin = origin is None or urlparse(origin).hostname in LOCAL_HOSTS
            return self._host_local() and ok_origin and self.headers.get("X-Rewind") == "1"

        def _host_local(self):
            """L'en-tête Host désigne cette machine. Sans ce contrôle sur les lectures, une page web tierce dont le nom
            de domaine est re-pointé vers 127.0.0.1 (« DNS rebinding ») lirait l'API comme si elle était de même origine."""
            try:
                return urlparse("//" + (self.headers.get("Host") or "")).hostname in LOCAL_HOSTS
            except ValueError:
                return False

        def do_POST(self):
            q = parse_qs(urlparse(self.path).query)
            with localize((q.get("lang") or ["fr"])[0]):
                return self._do_POST()

        def _do_POST(self):
            from . import depot
            u = urlparse(self.path)
            q = parse_qs(u.query)
            js = lambda code, d: self._send(code, json.dumps(d, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
            if not self._local():
                return js(403, {"error": tr("refusé", "denied")})
            if cfg.get("demo") and u.path in ("/api/upload", "/api/import"):
                return js(403, {"error": tr("C'est la démo : ajoute tes exports dans ton Rewind, pas ici.", "This is the demo: add exports in your own Rewind, not here.")})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if u.path == "/api/demo":
                    self.rfile.read(min(n, 1 << 12))
                    try:
                        return js(200, lancer_demo(cfg, self.server.server_address[1]))
                    except RuntimeError as e:
                        return js(500, {"error": str(e)})
                if u.path == "/api/upload":
                    if n > depot.MAX_BYTES:
                        return js(413, {"file": q.get("name", ["?"])[0], "status": "refusé", "message": "Fichier trop volumineux (4 Gio au plus)."})
                    return js(200, depot.stage(cfg, q["lot"][0], q["name"][0], self.rfile, n, (q.get("provider") or [None])[0]))
                if u.path == "/api/import":
                    self.rfile.read(min(n, 1 << 16))
                    return js(200, depot.ingest(cfg, q["lot"][0]))
                if u.path.startswith("/api/abonnements/"):
                    if n > 1 << 16:
                        return js(413, {"error": tr("requête trop volumineuse", "request too large")})
                    body = json.loads(self.rfile.read(n) or b"{}")
                    return js(200, abonnement_post(cfg, u.path.rsplit("/", 1)[1], body))
                if u.path == "/api/top10/telecharger":
                    body = json.loads(self.rfile.read(min(n, 1 << 12)) or b"{}")
                    return js(200, top10_post(cfg, body))
                if u.path.startswith("/api/personnes/"):
                    if n > 1 << 18:
                        return js(413, {"error": tr("requête trop volumineuse", "request too large")})
                    body = json.loads(self.rfile.read(n) or b"{}")
                    return js(200, personnes_post(cfg, u.path.rsplit("/", 1)[1], body))
                return js(404, {"error": tr("inconnu", "unknown")})
            except (KeyError, ValueError, TypeError) as e:
                return js(400, {"error": str(e)})
            except (urllib.error.URLError, OSError) as e:   # pas de réseau, site injoignable
                return js(502, {"error": tr(f"téléchargement impossible ({getattr(e, 'reason', None) or type(e).__name__}). Vérifie la connexion à Internet, puis réessaie.", f"Download failed ({getattr(e, 'reason', None) or type(e).__name__}). Check your internet connection and try again.")})
            except Exception as e:      # un export illisible ne doit pas faire tomber le serveur
                return js(500, {"error": tr(f"import impossible : {type(e).__name__}", f"Import failed: {type(e).__name__}")})

        def do_GET(self):
            q = parse_qs(urlparse(self.path).query)
            with localize((q.get("lang") or ["fr"])[0]):
                return self._do_GET()

        def _do_GET(self):
            u = urlparse(self.path)
            if not self._host_local():
                return self._send(403, tr("Rewind ne répond que sur http://127.0.0.1 ou http://localhost.", "Rewind only responds at http://127.0.0.1 or http://localhost.").encode("utf-8"), "text/plain; charset=utf-8")
            try:
                if u.path.startswith("/api/"):
                    q = parse_qs(u.query)
                    data = route(get_model(cfg, (q.get("vue") or [None])[0]), u.path, q)
                    if data is None:
                        return self._send(404, json.dumps({'error': tr('inconnu', 'unknown')}).encode(), "application/json")
                    return self._send(200, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                name = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
                f = (WEB / name).resolve()
                if WEB.resolve() not in f.parents or not f.is_file() or f.suffix not in TYPES:
                    return self._send(404, tr("introuvable", "not found").encode(), "text/plain; charset=utf-8")
                return self._send(200, f.read_bytes(), TYPES[f.suffix])
            except (KeyError, ValueError) as e:
                return self._send(400, json.dumps({"error": str(e)}).encode(), "application/json")

    return H


PORT = 8765


def _occupe(port):
    """Un programme écoute déjà sur ce port (test par connexion : fiable aussi sous Windows, où bind peut réussir)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _est_rewind(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=3) as r:
            return json.loads(r.read()).get("app") == "rewind"
    except (OSError, ValueError):
        return False


def choisir_port(port=None, occupe=_occupe, est_rewind=_est_rewind):
    """→ (port, déjà_lancé, message). Port donné (--port) : on s'y tient. Port par défaut pris : si c'est un Rewind,
    on le réutilise ; sinon on prend le premier port libre qui suit."""
    if port is not None:
        if occupe(port):
            raise SystemExit(f"Le port {port} est déjà pris. Choisis-en un autre (--port {port + 1}) "
                             "ou arrête le programme qui l'utilise.")
        return port, False, None
    if not occupe(PORT):
        return PORT, False, None
    if est_rewind(PORT):
        return PORT, True, "Rewind tourne déjà : ouvre simplement la page ci-dessous."
    for p in range(PORT + 1, PORT + 20):
        if not occupe(p):
            return p, False, f"Le port {PORT} est pris par un autre programme : Rewind utilise le {p}."
    raise SystemExit(f"Les ports {PORT} à {PORT + 19} sont tous pris. Relance avec --port suivi d'un autre numéro.")


def _peut_ouvrir_navigateur():
    """Pas d'ouverture sur un serveur (session SSH) ni sur un Linux sans écran, où le module webbrowser lancerait un
    navigateur en mode texte dans le terminal."""
    if os.environ.get("SSH_CONNECTION"):
        return False
    return sys.platform in ("win32", "darwin") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _interrompre(*_):
    raise KeyboardInterrupt


def serve(cfg, port=None, navigateur=True):
    port, deja, msg = choisir_port(port)
    url = f"http://127.0.0.1:{port}"
    if msg:
        print(msg, flush=True)
    ouvrir = navigateur and _peut_ouvrir_navigateur()
    if deja:
        print(f"Rewind : {url}")
        if ouvrir:
            webbrowser.open(url)
        return
    get_model(cfg)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(cfg))
    print(f"Rewind : {url}  (laisse cette fenêtre ouverte ; Ctrl+C pour arrêter)", flush=True)
    if ouvrir:
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    for nom in ("SIGTERM", "SIGHUP"):       # fenêtre fermée, `kill` : on passe aussi par l'arrêt de la démo
        if hasattr(signal, nom):
            signal.signal(getattr(signal, nom), _interrompre)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        arreter_demo()


# ---------------------------------------------------------------------------------------------
FORBIDDEN_KEYS = re.compile(r"amount|montant|price|prix|solde|balance|eur|euro|€", re.I)
NUMERIC_OK = {"v", "s", "per_week", "before", "now", "peak", "spark", "hours", "weekdays", "from", "to", "minutes", "km", "count", "n_median", "n_refs", "n_day", "n_ops", "rows", "n_accounts", "day", "days",
              "n_income_ops", "n_fixed_ops", "n_transfers", "n_external", "transfers_unpaired", "bank_ops_deduplicated",
              "part", "variation", "effet_tarif", "effet_conso", "contenus_avant", "contenus_apres", "pct"}


MONEY_TXT = re.compile(r"\d[\d\s.,]*\s?(€|EUR\b)|(€|\bEUR)\s?\d", re.I)


def _walk(x, key, amounts, out, where, allow=None, inside=False):
    """allow : clés sous lesquelles un montant est permis (vue Abonnements, réglage actif) ; tout le reste est contrôlé."""
    if inside:
        return
    if isinstance(x, dict):
        for k, v in x.items():
            ok = allow is not None and str(k) in allow
            if FORBIDDEN_KEYS.search(str(k)) and not ok:
                out.append(f"{where}: clé interdite « {k} »")
            _walk(v, str(k), amounts, out, where, allow, ok)
    elif isinstance(x, list):
        for v in x:
            _walk(v, key, amounts, out, where, allow)
    elif isinstance(x, float) and key not in NUMERIC_OK and round(abs(x), 2) in amounts and x not in (0, 1) and round(abs(x), 2) == abs(x):
        out.append(f"{where}: valeur égale à un montant sous la clé « {key} »")
    elif isinstance(x, str) and MONEY_TXT.search(x):
        out.append(f"{where}: texte contenant un montant")


ABO_MONEY_OK = {"montant", "attendu", "prix_actuel", "avant", "apres", "estime", "confirme", "cout", "paye", "total",
                "par_contenu", "par_visionnage", "par_heure", "lisse_contenu", "lisse_visionnage", "paye_vides",
                "paye_avec_visionnage", "montant_saisi", "_paye", "_cout", "hausses", "grille_hausses", "candidats", "par_mois",
                "par_an", "totaux", "devises", "vides", "rentables", "chers", "mois", "catalogue", "notes", "libelle", "tendance"}


def check_abonnements(ab, amounts, out) -> bool:
    """La réponse sans montants est toujours contrôlée. Si le réglage est actif, la réponse complète l'est aussi, en
    autorisant les montants seulement sous les clés d'argent de cette vue (toute autre clé reste contrôlée)."""
    on = ab.afficher
    ab.afficher = False
    try:
        _walk(ab.overview(), "abonnements", amounts, out, "abonnements (sans montants)")
        for a in ab.decl:
            _walk(ab.apercu(a), "abonnements", amounts, out, "aperçu (sans montants)")
    finally:
        ab.afficher = on
    if on:
        _walk(ab.overview(), "abonnements", amounts, out, "abonnements", allow=ABO_MONEY_OK)
    return on


def privacy_check(cfg) -> int:
    """Parcourt TOUTES les réponses de l'API et vérifie qu'aucun montant n'en sort (vue « Moi », puis « Tout le foyer »
    si d'autres personnes ou profils existent)."""
    from . import personnes
    m = Model(cfg)
    code = _privacy(cfg, m, "")
    if len(m.attrib.personnes()) > 1 or m.hidden_profiles:
        code |= _privacy(cfg, Model(cfg, personnes.FOYER), " (vue Tout le foyer)")
    return code


def _privacy(cfg, m, label) -> int:
    amounts = {round(abs(o["amount"]), 2) for o in m.ops}
    amounts |= {round(abs(e["_amount"]), 2) for lst in m.events.values() for e in lst if e.get("_amount")}   # prix Uber, Amazon
    out = []
    _walk(m.meta(), "meta", amounts, out, "meta")
    _walk(m.home(), "home", amounts, out, "home")
    for y in sorted({d[:4] for d in m.stats_day}):
        _walk(m.top(y), "top", amounts, out, f"top {y}")
        _walk(m.recap(y), "recap", amounts, out, f"recap {y}")
    _walk(m.usage.overview(), "usage", amounts, out, "usage")
    _walk(m.top10.overview(), "top10", amounts, out, "top10")
    # Abonnements : les montants d'abonnement sont testés partout ailleurs ; ils ne sont permis QUE dans les réponses
    # de la vue Abonnements, et seulement si le réglage abonnements.afficher_montants est actif.
    ab = m.abonnements()
    amounts |= ab.montants_connus()
    autorise = check_abonnements(ab, amounts, out)
    from . import depot
    _walk(depot.catalogue(m), "providers", amounts, out, "providers")
    _walk(m.qui_regarde(), "personnes", amounts, out, "personnes")
    for src in ("spotify", "netflix", "prime", "tiktok", "youtube"):
        if m.usage.series(src):                      # source sans aucun export : rien à contrôler
            _walk(m.usage.detail(src), "usage", amounts, out, f"usage {src}")
    # recherche : sans requête, sur le début de chaque titre très présent, et la fiche de chacun
    rec = m.recherche()
    hl = rec.highlights()
    _walk(hl, "recherche", amounts, out, "recherche")
    for g in hl["groups"]:
        for it in g["items"]:
            _walk(rec.search(it["label"][:4]), "recherche", amounts, out, f"recherche « {it['label'][:4]} »")
            _walk(rec.fiche(it["id"]), "fiche", amounts, out, f"fiche {it['type']}")
    days = set(m.ops_by_date) | set(list(m.events)[:400])
    for d in sorted(days):
        _walk(m.day(d), "day", amounts, out, f"day {d}")
    out = sorted(set(out))
    print(f"contrôle confidentialité{label} : {len(days)} journées + méta, {len(amounts)} montants distincts testés → {len(out)} anomalie(s)")
    print("  · abonnements : " + ("montants autorisés dans la vue Abonnements (réglage abonnements.afficher_montants actif) ;"
                                  " version sans montants contrôlée aussi" if autorise else
                                  "réglage abonnements.afficher_montants inactif : aucun montant permis"))
    for line in out[:20]:
        print("  ·", line)
    return 1 if out else 0
