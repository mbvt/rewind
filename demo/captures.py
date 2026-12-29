"""Refait les captures du README (docs/captures/) à partir de la démo, donc de données entièrement fictives.

    python3 demo/generer.py
    python3 -m rewind import --config demo/config.json
    python3 -m rewind top10 demo/exports/top10/all-weeks-countries.tsv --pays FR,ES --config demo/config.json
    uv run --no-project --with playwright python demo/captures.py            # ou : … captures.py jour fiche

Playwright n'est pas une dépendance de Rewind : seul ce script en a besoin. S'il réclame un navigateur absent,
`uv run --no-project --with playwright playwright install chromium`, ou une version de Playwright qui correspond au
Chromium déjà installé (`--with playwright==1.66.0`, par exemple). Le script lance son propre serveur de
démo sur un port libre et l'arrête à la fin. Il ouvre des formulaires sans jamais les valider : la démo n'est pas
modifiée. L'accueil (« Un 29 décembre, les autres années ») dépend du jour où le script tourne.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "captures"
W = 1280


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_up(base, proc):
    for _ in range(100):
        if proc.poll() is not None:
            sys.exit("le serveur de démo s'est arrêté : la démo est-elle générée et importée ? (voir l'en-tête du script)")
        try:
            urllib.request.urlopen(base + "/api/meta", timeout=1)
            return
        except OSError:
            time.sleep(0.2)
    sys.exit("le serveur de démo ne répond pas")


def go(pg, base, hash_, wait="#view h1"):
    pg.mouse.move(W - 5, 300)                             # hors de tout élément survolable
    pg.goto("about:blank")                                # rechargement complet : pas de reste de la page précédente
    pg.goto(f"{base}/#{hash_}")
    pg.wait_for_selector(wait)
    pg.wait_for_timeout(400)


def shot(pg, name, height=760, full=False, clip=None):
    pg.set_viewport_size({"width": W, "height": height})
    pg.wait_for_timeout(150)
    pg.screenshot(path=str(OUT / f"{name}.png"), full_page=full, clip=clip)
    print("  ·", name)


def scroll_to(pg, selector, offset=70):
    pg.evaluate("([s, o]) => { const e = document.querySelector(s); window.scrollTo(0, e.getBoundingClientRect().top + scrollY - o); }", [selector, offset])
    pg.wait_for_timeout(200)


# ------------------------------------------------------------------ une fonction par capture
def accueil(pg, base):
    go(pg, base, "/")
    shot(pg, "accueil")


def parcourir(pg, base):
    go(pg, base, "/parcourir/2024")
    shot(pg, "parcourir")


def usages(pg, base):
    go(pg, base, "/usages", ".us-svg")
    shot(pg, "usages")                                    # fixe la taille avant de viser la semaine survolée
    box = pg.locator(".us-svg").first.bounding_box()
    pg.mouse.move(box["x"] + box["width"] * 0.495, box["y"] + box["height"] * 0.6)
    pg.wait_for_timeout(250)
    shot(pg, "usages")


def jour(pg, base):
    go(pg, base, "/jour/2024-12-21", ".ev")
    shot(pg, "jour")


def recherche(pg, base):
    go(pg, base, "/", "h1")
    pg.click("#q")
    pg.keyboard.type("la", delay=40)                     # deux lettres : des séries, des morceaux, des vidéos, des articles
    pg.wait_for_selector(".hit")
    pg.wait_for_timeout(500)
    shot(pg, "recherche", height=1000)


def fiche(pg, base):
    go(pg, base, "/recherche/ombres du port", ".hit")
    pg.click(".hit")
    pg.wait_for_selector(".fd")
    pg.wait_for_timeout(300)
    pg.locator(".fseasons summary").first.click()
    shot(pg, "fiche", height=1000)


def top10(pg, base):
    go(pg, base, "/top10", "h1")
    shot(pg, "top10", height=1000, full=True)


def top10_jour(pg, base):
    go(pg, base, "/jour/2024-10-13", ".badge.t10")
    shot(pg, "top10-jour", height=1000)                   # taille d'abord, défilement ensuite
    scroll_to(pg, ".tl-head, .ev", 260)
    shot(pg, "top10-jour", height=1000)


def top10_calendrier(pg, base):
    go(pg, base, "/parcourir/2024", ".t10m")
    shot(pg, "top10-calendrier", height=1000)
    pg.evaluate("() => { const m = [...document.querySelectorAll('.t10m')][8]; window.scrollTo(0, m.getBoundingClientRect().top + scrollY - 90); }")
    pg.wait_for_timeout(200)
    shot(pg, "top10-calendrier", height=1000)


def abonnements(pg, base):
    go(pg, base, "/abonnements", ".abo-tile")
    shot(pg, "abonnements", height=900)


def abonnements_formulaire(pg, base):
    go(pg, base, "/abonnements", ".abo-tile")
    pg.locator(".abo-tile", has_text="YouTube Premium").click()
    pg.wait_for_timeout(400)
    form = pg.locator("#abo-form select").first
    form.select_option(label=next(o for o in form.locator("option").all_inner_texts() if o.startswith("Famille")))
    since = pg.locator("label", has_text="Abonné depuis le").locator("input[type=date]")
    since.fill("2021-03-10")
    since.dispatch_event("change")
    pg.wait_for_timeout(500)
    shot(pg, "abonnements-formulaire", height=900)
    scroll_to(pg, ".abo-tiles", 230)
    pg.locator("#abo-form .abo-frise rect[rx]").nth(1).hover()   # la période du milieu : prix, échéances, source
    pg.wait_for_timeout(300)
    shot(pg, "abonnements-formulaire", height=900)


def personnes(pg, base):
    go(pg, base, "/personnes", ".qr-row")
    shot(pg, "personnes", height=900)


def personnes_jour(pg, base):
    go(pg, base, "/jour/2024-01-21", ".ev")
    card = pg.locator(".ev", has_text="Dessin animé Démo").first
    card.locator(".who-btn").click()
    pg.wait_for_timeout(300)
    who = card.locator(".who")
    pick = who.locator("select").first
    if pick.count():
        pick.select_option(label="Enfants")
    radio = who.locator("label", has_text="Toute la série")
    if radio.count():
        radio.first.click()
    pg.wait_for_timeout(400)
    shot(pg, "personnes-jour", height=1000)
    card.scroll_into_view_if_needed()
    scroll_to(pg, ".ev:has(.who)", 160)
    b = card.bounding_box()
    shot(pg, "personnes-jour", height=1000, clip={"x": b["x"] - 20, "y": max(0, b["y"] - 90), "width": 600, "height": b["height"] + 180})


SHOTS = [accueil, parcourir, usages, jour, recherche, fiche, top10, top10_jour, top10_calendrier,
         abonnements, abonnements_formulaire, personnes, personnes_jour]


def main(only):
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen([sys.executable, "-m", "rewind", "serve", "--config", "demo/config.json", "--port", str(port)],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_up(base, proc)
        with sync_playwright() as p:
            b = p.chromium.launch(env={**os.environ, "LANG": "fr_FR.UTF-8", "LANGUAGE": "fr"})   # dates au format français
            ctx = b.new_context(viewport={"width": W, "height": 760}, locale="fr-FR", timezone_id="Europe/Paris")
            # le bandeau « Démo » est masqué : le README dit déjà que toutes les captures sont fictives
            ctx.add_init_script("document.addEventListener('DOMContentLoaded', () => document.head.append("
                                "Object.assign(document.createElement('style'), {textContent: '.demo-b{display:none}'})))")
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            for f in SHOTS:
                if not only or f.__name__ in only or f.__name__.replace("_", "-") in only:
                    f(pg, base)
            b.close()
        if errors:
            sys.exit("erreurs JavaScript : " + " | ".join(errors))
    finally:
        proc.terminate()
        proc.wait(5)


if __name__ == "__main__":
    main(set(sys.argv[1:]))
