"""Génère un jeu d'exports 100 % fictifs (formats réels, contenus inventés) pour essayer Rewind
et produire les captures du README, sans aucune donnée personnelle.

    python3 demo/generer.py                                   # écrit demo/exports/
    python3 -m rewind import --config demo/config.json
    python3 -m rewind serve  --config demo/config.json --port 8766

Scénario (pour que la vue Usages raconte quelque chose, voir les points-clés plus bas) :
TikTok s'installe au printemps 2024, culmine aux fêtes, fait une « détox » de 7 semaines puis s'essouffle ;
Netflix alterne séries d'hiver et pause d'été ; après la hausse de tarif d'avril 2025, un « binge » en mai-juin,
puis plus rien dès fin août alors que l'abonnement court jusqu'en octobre ; Spotify grimpe en 2025.
Abonnements fictifs (demo/abonnements.json) : Netflix par prélèvement, Spotify via « PAYPAL » (sans le nom du service),
Disney+ via l'App Store ; une hausse appliquée un mois plus tard que la grille (montant corrigé à la main) et un mois
où deux paiements PayPal du même montant rendent le rapprochement ambigu.
"""
from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
import datetime as dt
import io
import json
import math
import random
import shutil
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent / "exports"
START, END = dt.date(2024, 1, 1), dt.date(2025, 11, 30)
R = random.Random(42)
R2 = random.Random(2026)                 # tirages des ajouts « personnes » : ne décale pas ceux de R (captures stables)

ARTISTS = {
    "Les Lampadaires": ["Néon bleu", "Quai numéro 9", "Lundi lent", "Pluie d'été"],
    "Orchestre Mistral": ["Ouverture fictive", "Valse en carton", "Final imaginaire"],
    "Kaori & les Ondes": ["Signal", "Fréquence", "Bruit blanc", "Écho"],
    "Duo Papier": ["Origami", "Brouillon", "Marque-page"],
    "MC Tartine": ["Beurre salé", "Petit-déj", "Croûte"],
}
PODCAST = ("Le Podcast Inventé", ["Épisode 12 : les données", "Épisode 13 : le temps", "Épisode 14 : les habitudes"])
ES_STAY = (dt.date(2024, 9, 1), dt.date(2025, 1, 31))     # séjour fictif en Espagne : Top 10 espagnol sur cette période
SERIES = ["Les Ombres du Port", "Brigade Céleste", "Jardin Secret", "Atlas"]
# Une série dont l'export donne le titre de chaque épisode, comme le fait Netflix pour la plupart ; les autres n'ont qu'un numéro
EP_TITLES = {"Les Ombres du Port": ["La marée basse", "Le quai désert", "Un phare éteint", "La cale", "Brouillard", "Le passeur",
                                    "Contre-courant", "L'ancre", "Retour au port", "La vigie", "Écume", "Les filets",
                                    "Grand large", "Le naufrage", "Accalmie", "Dernière escale"]}
FILMS = ["Le Dernier Phare", "Neige Rouge", "Opération Pivoine"]
VIDEOS = ["Recette de pâtes en 10 minutes", "Tuto : réparer un vélo", "Les volcans expliqués",
          "Vlog : une journée à la mer", "Le jeu de société idéal", "Pourquoi le ciel est bleu"]
RESTOS = ["Pizzeria Démo", "Sushi Exemple", "Burger Test"]
SHOPS = [("Alimentation & Restau.", "Supermarché / Epicerie", "SUPERMARCHE DEMO"),
         ("Alimentation & Restau.", "Restaurants", "RESTAURANT EXEMPLE"),
         ("Loisirs & Sorties", "Sorties / Bars / Clubs", "BAR FICTIF"),
         ("Achats & Shopping", "Vêtements/Chaussures", "BOUTIQUE TEST"),
         ("Auto & Transports", "Transports en commun", "TRANSPORT DEMO")]


def days():
    d = START
    while d <= END:
        yield d
        d += dt.timedelta(days=1)


def D(s):
    return dt.date.fromisoformat(s)


def curve(points):
    """Niveau moyen par jour, interpolé en douceur (cosinus) entre des points-clés (date, valeur)."""
    pts = [(D(a), v) for a, v in points]

    def f(d):
        if d <= pts[0][0]:
            return pts[0][1] if d == pts[0][0] else 0.0
        for (a, va), (b, vb) in zip(pts, pts[1:]):
            if a <= d <= b:
                t = (d - a).days / max(1, (b - a).days)
                return va + (vb - va) * (1 - math.cos(math.pi * t)) / 2
        return pts[-1][1]
    return f


def wobble(sd=0.22, keep=0.65):
    """Humeur de la semaine : un multiplicateur qui dérive lentement, pour éviter un bruit trop régulier."""
    x, out, w = 0.0, {}, START - dt.timedelta(days=START.weekday())
    while w <= END:
        x = keep * x + R.gauss(0, sd)
        out[w] = math.exp(x)
        w += dt.timedelta(days=7)
    return lambda d: out[d - dt.timedelta(days=d.weekday())]


def poisson(lam):
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, round(R.gauss(lam, math.sqrt(lam))))
    k, p, l = 0, 1.0, math.exp(-lam)
    while True:
        p *= R.random()
        if p <= l:
            return k
        k += 1


def utc(d, h, m):
    return dt.datetime(d.year, d.month, d.day, h, m) - dt.timedelta(hours=1)  # approximation Paris → UTC


# Scénario. Spotify : stable, creux des vacances, puis hausse en 2025 (trajets d'un nouveau travail, podcasts).
SPOTIFY = curve([("2024-01-01", 16), ("2024-03-15", 18), ("2024-07-20", 15), ("2024-08-05", 5), ("2024-08-25", 6),
                 ("2024-09-10", 16), ("2024-12-20", 14), ("2025-01-06", 16), ("2025-02-10", 34), ("2025-05-01", 38),
                 ("2025-07-25", 32), ("2025-08-10", 14), ("2025-08-28", 18), ("2025-09-15", 44), ("2025-11-30", 48)])
# Netflix : séries d'hiver, pause l'été 2024, grosse reprise à l'automne, lassitude, arrêt fin août 2025.
NETFLIX = curve([("2024-01-01", 1.3), ("2024-03-01", 1.1), ("2024-04-15", 0.55), ("2024-06-05", 0.35), ("2024-06-09", 0),
                 ("2024-08-04", 0), ("2024-08-06", 0.2), ("2024-09-20", 0.35), ("2024-10-20", 1.5), ("2024-12-31", 1.7),
                 ("2025-02-15", 1.0), ("2025-04-15", 0.35), ("2025-05-08", 0.5), ("2025-05-25", 1.9), ("2025-06-28", 1.7),
                 ("2025-07-20", 0.35), ("2025-08-22", 0.2), ("2025-08-24", 0), ("2025-11-30", 0)])
# TikTok : installation début avril 2024, adoption progressive, pic des fêtes, « détox » de 7 semaines,
# rechute au printemps, puis désintérêt.
TIKTOK = curve([("2024-04-03", 1), ("2024-04-20", 4), ("2024-05-20", 14), ("2024-07-01", 38), ("2024-08-15", 52),
                ("2024-09-10", 44), ("2024-11-01", 62), ("2024-12-24", 95), ("2025-01-20", 82), ("2025-02-08", 70),
                ("2025-02-09", 0), ("2025-03-30", 0), ("2025-03-31", 8), ("2025-05-01", 38), ("2025-06-15", 34),
                ("2025-08-01", 20), ("2025-09-15", 8), ("2025-11-30", 4)])
YOUTUBE = curve([("2024-01-01", 1.2), ("2024-06-01", 0.4), ("2024-11-15", 1.4), ("2025-06-01", 0.5), ("2025-11-30", 1.0)])


def spotify():
    rows, wob = [], wobble()
    for d in days():
        n = poisson(SPOTIFY(d) * wob(d) * (1.4 if d.weekday() >= 5 else 1.0))
        podcast_share = 0.05 if d < D("2025-01-06") else 0.18   # les trajets 2025 font une place aux podcasts
        t = dt.datetime(d.year, d.month, d.day, R.choice([8, 8, 12, 18]), R.randint(0, 59))
        for _ in range(n):
            if R.random() < podcast_share:
                show, eps = PODCAST
                ms = R.randint(900, 2400) * 1000
                x = {"episode_name": R.choice(eps), "episode_show_name": show, "spotify_episode_uri": f"spotify:episode:demo{R.randint(1, 99)}"}
            else:
                a = R.choice(list(ARTISTS))
                ms = R.randint(60, 240) * 1000
                x = {"master_metadata_track_name": R.choice(ARTISTS[a]), "master_metadata_album_artist_name": a,
                     "spotify_track_uri": f"spotify:track:demo{R.randint(1, 999)}"}
            t += dt.timedelta(milliseconds=ms + R.randint(0, 20000))
            if R.random() < 0.04:
                t += dt.timedelta(hours=R.randint(2, 6))           # une autre écoute plus tard dans la journée
            if t.date() != d or d == END and t.hour >= 23:
                break                                              # on ne déborde pas sur le lendemain
            x |= {"ts": (t - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), "ms_played": ms, "skipped": R.random() < 0.1,
                  "platform": "OS X 14.5 [arm 2]" if t.hour == 12 else "Android OS 14 API 34 (Démo, Téléphone)"}
            rows.append(x)
        if d.weekday() == 5 and R2.random() < 0.5:                  # samedi matin, l'enceinte du salon : les comptines des enfants
            t2 = dt.datetime(d.year, d.month, d.day, 9, R2.randint(0, 30))
            for _ in range(R2.randint(3, 7)):
                ms = R2.randint(90, 180) * 1000
                t2 += dt.timedelta(milliseconds=ms + 3000)
                rows.append({"ts": (t2 - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), "ms_played": ms, "skipped": False,
                             "master_metadata_track_name": R2.choice(["La Comptine du Lundi", "Petit Nuage", "Le Train des Couleurs"]),
                             "master_metadata_album_artist_name": "Comptines Démo", "spotify_track_uri": f"spotify:track:kids{R2.randint(1, 9)}",
                             "platform": "Partner sonos_s1 Sonos;One"})
    p = OUT / "01_Video-et-musique/Spotify/2025-12-01_historique-etendu"
    p.mkdir(parents=True)
    (p / "Streaming_History_Audio_2024-2025_0.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")


def netflix():
    rows = [["Profile Name", "Start Time", "Duration", "Attributes", "Title", "Supplemental Video Type", "Device Type", "Bookmark", "Latest Bookmark", "Country"]]
    wob, ep, serie = wobble(0.3), {s: 1 for s in SERIES}, SERIES[0]
    views = []

    def watch(profile, d, title, dur, h, m):
        start = utc(d, h, m)
        country = "ES (Spain)" if ES_STAY[0] <= d <= ES_STAY[1] else "FR (France)"   # séjour fictif en Espagne
        device = "Téléphone Démo" if profile == "Démo" and R2.random() < 0.15 else "TV Salon Démo"
        rows.append([profile, start.strftime("%Y-%m-%d %H:%M:%S"), f"{dur // 60:02d}:{dur % 60:02d}:00", "", title, "", device, "", "", country])
        if profile == "Démo" and not title.startswith("Dessin animé"):
            views.append((d, title, country[:2]))

    for d in days():
        n = poisson(NETFLIX(d) * wob(d) * (1.6 if d.weekday() >= 4 else 1.0))
        h, m = R.choice([20, 21]), R.randint(0, 50)
        for _ in range(n):
            if R.random() < 0.12:
                title, dur = R.choice(FILMS), R.randint(85, 130)
            else:                                       # on enchaîne les épisodes de la série en cours
                k = ep[serie] - 1
                name = EP_TITLES[serie][k] if serie in EP_TITLES else f"Épisode {k % 8 + 1}"
                title, dur = f"{serie}: Saison {1 + k // 8}: {name}", R.randint(38, 55)
                ep[serie] += 1
                if ep[serie] > 16:
                    ep[serie], serie = 1, R.choice([s for s in SERIES if s != serie])
            watch("Démo", d, title, dur, h, m)
            m += dur + R.randint(2, 10)
            h, m = (h + m // 60) % 24, m % 60
        if R.random() < 0.08:                           # un autre profil du compte : celui du colocataire (voir personnes.json)
            watch("Invité", d, R.choice(FILMS), R.randint(85, 130), 15, R.randint(0, 50))
        if d.weekday() == 6 and R2.random() < 0.3:      # dimanche matin, sur mon profil : un dessin animé (« ce n'est pas moi »)
            k = R2.randint(1, 8)
            watch("Démo", d, f"Dessin animé Démo: Saison 1: Épisode {k}", R2.randint(11, 13), 9, R2.randint(0, 40))
    p = OUT / "01_Video-et-musique/Netflix/2025-12-01_export-complet/CONTENT_INTERACTION"
    p.mkdir(parents=True)
    with open(p / "ViewingActivity.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    return views


def tiktok():
    lst, wob = [], wobble(0.25)
    for d in days():
        n = poisson(TIKTOK(d) * wob(d) * (1.3 if d.weekday() >= 5 else 1.0))
        if not n:
            continue
        sessions = 1 if n < 25 else R.choice([2, 2, 3])
        for k in range(sessions):
            t = utc(d, R.choice([[12, 13], [18, 19], [22, 23]][k % 3]), R.randint(0, 40))
            for _ in range(n // sessions):
                t += dt.timedelta(seconds=R.randint(8, 45))
                lst.append({"Date": t.strftime("%Y-%m-%d %H:%M:%S"), "Link": ""})
    p = OUT / "01_Video-et-musique/TikTok/2025-12-01_export"
    p.mkdir(parents=True)
    (p / "user_data_tiktok.json").write_text(json.dumps({"Activity": {"Video Browsing History": {"VideoList": lst[::-1]}}}), encoding="utf-8")


def youtube():
    lst, wob = [], wobble()
    for d in days():
        if R.random() < 0.35:                              # historique clairsemé, comme les vrais
            for _ in range(poisson(YOUTUBE(d) * wob(d) * 2)):
                t = utc(d, R.randint(9, 23), R.randint(0, 59))
                lst.append({"title": f"Vous avez regardé {R.choice(VIDEOS)}", "time": t.strftime("%Y-%m-%dT%H:%M:%S.000Z")})
    p = OUT / "02_Google/2025-12-01_takeout-youtube/YouTube and YouTube Music/history"
    p.mkdir(parents=True)
    (p / "watch-history.json").write_text(json.dumps(lst[::-1], ensure_ascii=False), encoding="utf-8")


def uber():
    trips = [["city_name", "product_type_name", "status", "request_timestamp_utc", "request_timestamp_local",
              "begintrip_timestamp_local", "dropoff_timestamp_local", "trip_distance_miles", "original_fare_local"]]
    eats = [["City_Name", "Restaurant_Name", "Request_Time_Local", "Order_Status", "Order_UUID", "Order_Price", "Item_Name"]]
    bank = []
    for d in days():
        if d.weekday() >= 4 and R.random() < 0.12:
            s = dt.datetime(d.year, d.month, d.day, R.choice([1, 2, 23]), R.randint(0, 59))
            e = s + dt.timedelta(minutes=R.randint(10, 30))
            fare = round(R.uniform(9, 25), 2)
            trips.append(["Ville Démo", "UberX", "completed", (s - dt.timedelta(hours=1)).isoformat(), s.isoformat(" "),
                          s.isoformat(" "), e.isoformat(" "), round(R.uniform(2, 8), 2), fare])
            bank.append((d, "UBER TRIP", -fare, "Auto & Transports", "Taxis"))
        if R.random() < 0.05:
            s = dt.datetime(d.year, d.month, d.day, R.choice([19, 20, 21]), R.randint(0, 59))
            price = round(R.uniform(15, 35), 2)
            eats.append(["Ville Démo", R.choice(RESTOS), s.isoformat(" "), "completed", f"demo-{d}-{s.hour}", price, "Plat"])
            bank.append((d, "UBER EATS", -price, "Alimentation & Restau.", "Fast foods"))
    p = OUT / "04_Uber"
    p.mkdir(parents=True)
    with zipfile.ZipFile(p / "2025-12-01_uber-data.zip", "w") as z:
        for name, rows in (("Uber Data/Rider/rider_lifetime_trips-0.csv", trips), ("Uber Data/Eats/eats_order_details-0.csv", eats)):
            buf = io.StringIO()
            csv.writer(buf).writerows(rows)
            z.writestr(name, buf.getvalue())
    return bank


PV_HEAD = ("Playback Start Datetime (UTC),Playback End Datetime (UTC),Title,Seconds Viewed,Content Quality Delivered,Content Quality Entitled,"
           "Device Manufacturer Name,Device Model Name,Material Type Description,Stream Type,Profile Type,Is Deleted").split(",")
PV_SERIES = ["Les Gardiens du Canal", "Station Boréale", "Demi-pension"]
PV_FILMS = ["Le Grand Détour", "Minuit à Trois-Rivières"]
PRIME = curve([("2024-01-01", 0.25), ("2024-06-01", 0.15), ("2024-11-01", 0.45), ("2025-02-01", 0.3), ("2025-09-01", 0.55), ("2025-11-30", 0.6)])
ARTICLES = ["Lot de 6 carnets à spirale (fictif)", "Câble de recharge tressé 2 m (fictif)", "Roman « La Marée basse » (fictif)",
            "Ampoules LED E27, lot de 4 (fictif)", "Gourde isotherme 75 cl (fictif)", "Jeu de société Les Colons du Jardin (fictif)",
            "Housse de couette 240 x 220 (fictif)", "Clavier sans fil compact (fictif)"]
AMZ_HEAD = ["ASIN", "Billing Address", "Carrier Name & Tracking Number", "Currency", "Gift Message", "Gift Recipient Contact", "Gift Sender Name",
            "Item Serial Number", "Order Date", "Order ID", "Order Status", "Original Quantity", "Payment Method Type", "Product Condition",
            "Product Name", "Purchase Order Number", "Ship Date", "Shipment Item Subtotal", "Shipment Item Subtotal Tax", "Shipment Status",
            "Shipping Address", "Shipping Charge", "Shipping Option", "Total Amount", "Total Discounts", "Unit Price", "Unit Price Tax", "Website"]
AMZ_DIR = "06_Amazon/2025-12-01_export"


def prime_video():
    """Historique Prime Video au format de l'export Amazon : textes entre guillemets doublés, « Not available » pour les vides."""
    q = lambda s: f'"{s}"'                                # l'export entoure ses textes d'une paire de guillemets en trop
    rows, wob, ep, serie = [PV_HEAD], wobble(0.3), {s: 1 for s in PV_SERIES}, PV_SERIES[0]
    for d in days():
        n = poisson(PRIME(d) * wob(d) * (1.8 if d.weekday() >= 5 else 1.0))
        h, m = R.choice([21, 22]), R.randint(0, 40)
        for _ in range(n):
            if R.random() < 0.2:
                title, secs = R.choice(PV_FILMS), R.randint(85, 125) * 60
            else:
                title, secs = f"Épisode {(ep[serie] - 1) % 8 + 1}-{serie} - Saison {1 + (ep[serie] - 1) // 8}", R.randint(40, 58) * 60
                ep[serie] += 1
                if ep[serie] > 16:
                    ep[serie], serie = 1, R.choice([s for s in PV_SERIES if s != serie])
            start = utc(d, h, m)
            rows.append([start.strftime("%Y-%m-%d %H:%M:%S"), "Not available", q(title), f"{secs + R.random():.5f}", q("HD"), q("HD"),
                         q("Marque Démo"), q("TV Démo"), q("Full"), q("VOD"), q("ADULT"), q("No")])
            m += secs // 60 + R.randint(2, 8)
            h, m = (h + m // 60) % 24, m % 60
        if n and R.random() < 0.3:                          # bande-annonce lancée toute seule : écartée à l'import
            rows.append([utc(d, 20, 55).strftime("%Y-%m-%d %H:%M:%S"), "Not available", q(R.choice(PV_FILMS)), "45.00000", q("HD"), q("HD"),
                         q("Marque Démo"), q("TV Démo"), q("Trailer"), q("VOD"), q("ADULT"), q("No")])
    p = OUT / AMZ_DIR / "PrimeVideo.ViewingHistory"
    p.mkdir(parents=True)
    with open(p / "PrimeVideo.ViewingHistory.csv", "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)


def amazon():
    """Commandes Amazon (présentation récente de l'export) : une ligne par article. Renvoie les paiements pour la banque."""
    rows, bank, k = [], [], 0
    na, addr = "Not Available", "Client Démo, 1 rue de l'Exemple, 00000 Ville Démo"
    for d in days():
        if R.random() > 0.045:
            continue
        k += 1
        oid, t = f"000-{1000000 + k * 7919}-{2000000 + k * 104729}", utc(d, R.randint(8, 22), R.randint(0, 59))
        status = "Cancelled" if R.random() < 0.06 else "Closed"
        total = 0.0
        for name in R.sample(ARTICLES, R.choice([1, 1, 1, 2, 3])):
            qty, ht = R.choice([1, 1, 1, 2]), round(R.uniform(5, 45), 2)
            tva = round(ht * 0.2, 2)
            line = round(qty * (ht + tva), 2)
            total += line
            rows.append([f"DEMO{k:06d}", addr, na, "EUR", na, na, na, na, t.strftime("%Y-%m-%dT%H:%M:%SZ"), oid, status, qty, "Carte Démo - 0000",
                         "New", name, "Not Applicable", na if status == "Cancelled" else (t + dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                         na, na, na if status == "Cancelled" else "Shipped", addr, 0, "standard", f"{line:g}", 0, f"{ht:g}", f"{tva:g}", "Amazon.fr"])
        if status == "Closed" and d + dt.timedelta(days=1) <= END:
            bank.append((d + dt.timedelta(days=1), "AMAZON PAYMENTS", -round(total, 2), "Achats & Shopping", "Achats & Shopping - Autres"))
    p = OUT / AMZ_DIR / "Your Amazon Orders"
    p.mkdir(parents=True)
    with open(p / "Order History.csv", "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f, lineterminator="\n").writerows([AMZ_HEAD] + rows)
    return bank


# Abonnements fictifs. Les montants suivent la grille publique (rewind/tarifs_abonnements.json), sauf exception voulue.
ABOS = [
    {"id": "netflix-demo", "service": "netflix", "formule": "Standard", "options": [], "pays": "FR", "debut": "2019-03-14",
     "fin": "2025-10-20", "jour": 14, "moyen": "carte", "periodes": [], "qui_paie": "foyer",
     "partage": ["moi", "p-coloc"]},                                                                 # partagé avec le colocataire
    {"id": "spotify-demo", "service": "spotify", "formule": "Premium Personnel", "options": [], "pays": "FR", "debut": "2022-06-03",
     "jour": 3, "moyen": "paypal",
     # la hausse de mai 2024 n'est arrivée qu'en juillet sur ce compte : montant corrigé à la main pour juin
     "periodes": [{"du": "2024-06-01", "au": "2024-06-30", "montant": 10.99, "source": "saisie"}]},
    {"id": "disney-demo", "service": "disney_plus", "formule": "Standard avec pub", "options": [], "pays": "FR", "debut": "2025-01-08",
     "jour": 8, "moyen": "autre", "periodes": [], "qui_paie": "p-coloc"},                          # payé par le colocataire
    {"id": "uberone-demo", "service": "uber_one", "formule": "Mensuel", "options": [], "pays": "FR", "debut": "2023-02-10",
     "jour": 10, "moyen": "carte", "periodes": []},
    {"id": "prime-demo", "service": "prime_video", "formule": "Amazon Prime (annuel)", "options": [], "pays": "FR", "debut": "2022-11-20",
     "jour": 20, "moyen": "carte", "periodes": []},
]


def prix_netflix(d):
    return 14.99 if d >= dt.date(2025, 5, 14) else 13.49


def prix_spotify(d):
    return 12.14 if d >= dt.date(2025, 7, 3) else 11.12 if d >= dt.date(2024, 7, 3) else 10.99


def prix_disney(d):
    return 6.99 if d >= dt.date(2025, 10, 8) else 5.99


def bank_key(d, desc, amount):
    """Même clé que l'import Bankin' (rewind.util.uid) : sert à pré-confirmer quelques prélèvements dans la démo."""
    return hashlib.sha1("|".join([d.isoformat(), desc, "Compte démo", f"{amount:.2f}"]).encode("utf-8")).hexdigest()[:20] + "#1"


def abonnements_ops():
    ops, confirmes = [], []
    for d in days():
        if d.day == 14 and d <= dt.date(2025, 10, 14):
            p = d + dt.timedelta(days=1)
            ops.append((p, "PRLV SEPA NETFLIX.COM", -prix_netflix(d), "Abonnements", "Abonnements - Autres"))
            if d.year == 2024 and d.month <= 6:          # quelques prélèvements déjà confirmés dans l'interface
                confirmes.append({"abonnement": "netflix-demo", "echeance": d.isoformat(), "operation": bank_key(p, "PRLV SEPA NETFLIX.COM", -prix_netflix(d)),
                                  "decision": "confirme", "montant": prix_netflix(d), "date": p.isoformat()})
        if d.day == 3:
            p = d + dt.timedelta(days=1)
            ops.append((p, "PAYPAL EUROPE S.A.R.L. ET CIE", -prix_spotify(d), "Abonnements", "Abonnements - Autres"))
            if d == dt.date(2025, 3, 3):                  # un autre achat PayPal du même montant : rapprochement ambigu
                ops.append((d + dt.timedelta(days=2), "PAYPAL EUROPE S.A.R.L. ET CIE", -prix_spotify(d), "Achats & Shopping", "Vêtements/Chaussures"))
        if (d.month, d.day) == (11, 20):                # Amazon Prime : un seul prélèvement par an
            ops.append((d, "AMAZON PRIME FR", -69.90, "Abonnements", "Abonnements - Autres"))
        if d.day == 8 and d >= dt.date(2025, 1, 8):
            ops.append((d, "APPLE.COM/BILL", -prix_disney(d), "Abonnements", "Abonnements - Autres"))
    return ops, confirmes


def bankin(extra):
    ops = list(extra)
    for d in days():
        if d.day == 1:
            ops += [(d, "SALAIRE SOCIETE EXEMPLE", 2400.0, "Entrées d'argent", "Salaires"),
                    (d, "LOYER DEMO", -750.0, "Logement", "Loyer")]
        for _ in range(R.choice([0, 0, 1, 1, 2])):
            cat, sub, desc = R.choice(SHOPS)
            ops.append((d, desc, -round(R.uniform(4, 70), 2), cat, sub))
    ops.sort(key=lambda o: o[0], reverse=True)
    p = OUT / "05_Banque/2025-12-01_export_2024-01-01_a_2025-11-30"
    p.mkdir(parents=True)
    with open(p / "export_banks_2024-01-01_2025-11-30.csv", "w", encoding="utf-8-sig", newline="") as f:
        f.write("Date;Description;Compte;Montant;Catégorie;Sous-Catégorie;Note;Pointée\n")
        for d, desc, amt, cat, sub in ops:
            f.write(f'"{d:%d/%m/%Y}";"{desc}";"Compte démo";"{amt:.2f}";"{cat}";"{sub}";"";"Non"\n')


def top10(views):
    """Classement public fictif au format réel (all-weeks-countries.tsv), France et Espagne, semaines closes le dimanche.
    Il est calé sur les visionnages de la démo pour raconter quelque chose : certains titres sont regardés pendant
    qu'ils sont classés, d'autres quelques semaines AVANT leur entrée, d'autres jamais classés.
    « Jardin Secret » y figure sous son titre « original » (alias dans demo/top10_alias.json) ; « Atlas » n'y est pas
    (titre à vérifier) ; la semaine du 16 mars 2025 manque et la dernière semaine n'est pas encore « publiée »."""
    r = random.Random(7)
    archive = {"Les Ombres du Port": "Les Ombres du Port", "Brigade Céleste": "Brigade Céleste", "Jardin Secret": "Secret Garden"}
    sunday = lambda d: d + dt.timedelta(days=6 - d.weekday())
    seen = defaultdict(list)                        # titre/saison → [(semaine, pays)]
    for d, title, c in views:
        parts = title.split(": ")
        if len(parts) == 3 and parts[0] in archive:
            key = ("TV", archive[parts[0]], f"{archive[parts[0]]}: Season {parts[1].split()[-1]}")
        elif title in FILMS[:2]:
            key = ("Films", title, "N/A")
        else:
            continue
        seen[key].append((sunday(d), c))
    runs = []                                        # (pays, catégorie, titre, saison, entrée, durée, pic)
    for key, lst in sorted(seen.items()):
        lst.sort()
        starts = [lst[0]] + [b for a, b in zip(lst, lst[1:]) if (b[0] - a[0]).days > 56]   # chaque reprise après 8 semaines
        for w, here in starts:
            for country in ("FR", "ES"):
                mood = r.random()
                if mood < (0.1 if country == here else 0.6):
                    continue                         # pas classé dans ce pays à ce moment-là
                off = r.choice([-3, -2, -1, 0]) if mood < 0.65 else r.choice([1, 2, 3, 5])   # déjà classé, ou entré après
                runs.append((country, *key, w + dt.timedelta(weeks=off), r.randint(3, 8), r.randint(1, 4)))
    fillers = {"TV": [f"Série Témoin {i}" for i in range(1, 40)], "Films": [f"Film Témoin {i}" for i in range(1, 40)]}
    rows, cum = [], Counter()
    names = {"FR": "France", "ES": "Spain"}
    for country in ("FR", "ES"):
        week = sunday(START)
        while week <= END - dt.timedelta(days=7):    # la dernière semaine n'est pas encore publiée
            if week != dt.date(2025, 3, 16):         # une semaine absente de l'archive
                for cat in ("TV", "Films"):
                    want = []
                    for c, k, show, season, start, n, peak in runs:
                        i = (week - start).days // 7
                        if c == country and k == cat and 0 <= i < n:
                            want.append((min(10, peak + abs(i - n // 3) * 2 + r.randint(0, 1)), show, season))
                    free, placed = list(range(1, 11)), []
                    for rank, show, season in sorted(want):
                        got = min((x for x in free if x >= rank), default=max(free))
                        free.remove(got)
                        placed.append((got, show, season))
                    pool = [t for t in fillers[cat] if t not in {x[1] for x in placed}]
                    r.shuffle(pool)
                    for got, t in zip(free, pool):
                        placed.append((got, t, f"{t}: Season 1" if cat == "TV" else "N/A"))
                    for rank, show, season in sorted(placed):
                        cum[(country, cat, show, season)] += 1
                        rows.append([names[country], country, week.isoformat(), cat, rank, show, season,
                                     cum[(country, cat, show, season)]])
            week += dt.timedelta(days=7)
    p = OUT / "top10"
    p.mkdir(parents=True)
    with open(p / "all-weeks-countries.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["country_name", "country_iso2", "week", "category", "weekly_rank", "show_title", "season_title",
                    "cumulative_weeks_in_top_10"])
        w.writerows(rows)


if __name__ == "__main__":
    if OUT.exists():
        shutil.rmtree(OUT)
    spotify(); views = netflix(); tiktok(); youtube(); prime_video()
    abo_ops, confirmes = abonnements_ops()
    bankin(uber() + amazon() + abo_ops)
    (OUT.parent / "abonnements.json").write_text(json.dumps({"_doc": "Abonnements 100 % fictifs de la démo (régénérés par demo/generer.py).",
                                                            "afficher_montants": True, "abonnements": ABOS, "rapprochements": confirmes},
                                                           ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    top10(views)
    # personnes fictives : le profil « Invité » est au colocataire, l'enceinte du salon aux enfants
    (OUT.parent / "personnes.json").write_text(json.dumps({
        "_doc": "Personnes 100 % fictives de la démo (régénérées par demo/generer.py).",
        "personnes": [{"id": "moi", "nom": "Moi"}, {"id": "p-coloc", "nom": "Coloc"}, {"id": "p-enfants", "nom": "Enfants"}],
        "profils": {"netflix": {"Invité": "p-coloc"}},
        "regles": [{"id": "r-enceinte", "personne": "p-enfants", "source": "spotify", "appareil": "Partenaire · sonos"}],
        "exceptions": {}}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Exports fictifs écrits dans {OUT}")
