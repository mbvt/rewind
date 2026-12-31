"""Tests sur données entièrement fictives (aucun fichier personnel). Lancer : python3 -m unittest discover -s tests -v"""
import csv
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rewind import engine, store
from rewind.model import Model
from rewind.util import prev_month_same_day

HEAD = ["Date", "Description", "Compte", "Montant", "Catégorie", "Sous-Catégorie", "Note", "Pointée"]
A, B = "Compte A", "Compte B"
SAL = ("Entrées d'argent", "Salaires")
LOY = ("Logement", "Loyer")
RESTO = ("Loisirs & Sorties", "Sortie au restaurant")
COURSES = ("Alimentation & Restau.", "Supermarché / Epicerie")
VINT_IN = ("Entrées d'argent", "Virements internes")
VINT_OUT = ("Retraits, Chq. et Vir.", "Virements internes")
REMB = ("Entrées d'argent", "Remboursements")


def write_bank(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(";".join(HEAD) + "\n")                      # comme Bankin' : en-tête sans guillemets, valeurs entre guillemets
        w = csv.writer(f, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\n")
        for d, desc, acc, amt, (cat, sub) in rows:
            y, m, j = d.split("-")
            w.writerow([f"{j}/{m}/{y}", desc, acc, f"{amt:.2f}", cat, sub, "", "Non"])


def month_rows(ym, income=2000.0, rent=800.0, extra=()):
    r = [(f"{ym}-01", "Employeur", A, income, SAL), (f"{ym}-02", "Propriétaire", A, -rent, LOY),
         (f"{ym}-05", "Resto Chez Test", A, -30.0, RESTO), (f"{ym}-12", "Resto Chez Test", A, -30.0, RESTO),
         (f"{ym}-12", "Supermarché Test", B, -60.0, COURSES), (f"{ym}-20", "Supermarché Test", B, -60.0, COURSES),
         (f"{ym}-28", "Dépôt Test", A, 1.0, ("Entrées d'argent", "Dépôt d'argent"))]   # exclu du calcul ; sert de dernière opération
    return r + list(extra)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "in").mkdir()
        self.cfg = {"timezone": "Europe/Paris", "db": "data/t.db", "_root": str(self.dir), "bank": {}, "netflix_profiles": []}

    def tearDown(self):
        self.tmp.cleanup()

    def imp(self):
        return store.import_all(self.cfg, [self.dir / "in"], log=lambda *a: None)

    def bank(self, name, rows):
        write_bank(self.dir / "in" / name, rows)

    def model(self):
        return Model(self.cfg)


class TestImportEtDoublons(Base):
    def test_meme_fichier_deux_fois(self):
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01"))
        self.assertEqual(self.imp()[0]["status"], "importé")
        self.assertIn("déjà importé", self.imp()[0]["status"])
        self.assertEqual(len(self.model().ops), 7)

    def test_exports_qui_se_chevauchent_ne_doublent_pas(self):
        rows = month_rows("2023-01") + month_rows("2023-02")
        self.bank("export_banks_2023-01-01_2023-02-28.csv", rows)
        self.bank("export_banks_2023-02-01_2023-02-28.csv", month_rows("2023-02"))   # février est dans les deux
        self.imp()
        self.assertEqual(len(self.model().ops), 14)

    def test_deux_achats_identiques_le_meme_jour_restent_deux(self):
        rows = month_rows("2023-01") + [("2023-01-20", "Supermarché Test", B, -60.0, COURSES)]  # identique à l'existant
        self.bank("export_banks_2023-01-01_2023-01-31.csv", rows)
        self.imp()
        ops = [o for o in self.model().ops if o["date"] == "2023-01-20"]
        self.assertEqual(len(ops), 2)

    def test_un_export_plus_recent_et_plus_complet_ajoute_les_occurrences_manquantes(self):
        a = month_rows("2023-01")
        b = a + [("2023-01-20", "Supermarché Test", B, -60.0, COURSES)]
        self.bank("export_banks_2023-01-01_2023-01-31.csv", a)
        self.bank("export_banks_2023-01-01_2023-02-05.csv", b)       # exporté plus tard : fait foi
        self.imp()
        self.assertEqual(len([o for o in self.model().ops if o["date"] == "2023-01-20"]), 2)


class TestMiseAJourHistorique(Base):
    """Historique complet redonné après des exports partiels : on croise l'ancien et la mise à jour."""

    def test_compte_renomme_pas_de_double_comptage(self):
        old = month_rows("2023-01")
        new = [(d, desc, ("Compte A bis" if acc == A else acc), amt, cat) for d, desc, acc, amt, cat in old]
        self.bank("export_banks_2023-01-01_2023-01-31.csv", old)
        self.bank("export_banks_2022-01-01_2023-03-01.csv", new)     # historique complet, plus récent
        self.imp()
        mod = self.model()
        self.assertEqual(len([o for o in mod.ops if o["date"][:7] == "2023-01"]), len(old))
        rep = [r for r in mod.bank_report.values() if r.get("renamed")][0]
        self.assertEqual(rep["renamed_accounts"], 1)

    def test_operation_absente_de_la_mise_a_jour_est_ecartee(self):
        old = month_rows("2023-01", extra=[("2023-01-15", "Achat supprimé", A, -9.0, RESTO)])
        self.bank("export_banks_2023-01-01_2023-01-31.csv", old)
        self.bank("export_banks_2022-01-01_2023-03-01.csv", month_rows("2023-01"))
        self.imp()
        mod = self.model()
        self.assertFalse([o for o in mod.ops if o["description"] == "Achat supprimé"])
        self.assertEqual(sum(r.get("dropped", 0) for r in mod.bank_report.values()), 1)

    def test_compte_absent_de_la_mise_a_jour_est_conserve(self):
        old = month_rows("2023-01", extra=[("2023-01-15", "Achat livret", "Compte C", -9.0, RESTO)])
        self.bank("export_banks_2023-01-01_2023-01-31.csv", old)
        self.bank("export_banks_2022-01-01_2023-03-01.csv", month_rows("2023-01"))
        self.imp()
        self.assertTrue([o for o in self.model().ops if o["description"] == "Achat livret"])

    def test_ancien_export_complete_les_periodes_non_couvertes(self):
        self.bank("export_banks_2022-12-01_2022-12-31.csv", month_rows("2022-12"))
        self.bank("export_banks_2023-01-01_2023-03-01.csv", month_rows("2023-01"))
        self.imp()
        self.assertIn("2022-12", {o["date"][:7] for o in self.model().ops})

    def test_evenements_un_export_plus_recent_remplace_l_ancien_sur_sa_couverture(self):
        # même écoute, mais l'identifiant change d'un export à l'autre (format modifié) : pas de doublon
        def sp(name, rows):
            with open(self.dir / "in" / name, "w", encoding="utf-8") as f:
                json.dump([{"ts": ts, "ms_played": 120000, "master_metadata_track_name": "T",
                            "master_metadata_album_artist_name": "A", "spotify_track_uri": uri} for ts, uri in rows], f)
        (self.dir / "in" / "old").mkdir(); (self.dir / "in" / "new").mkdir()
        sp("old/Streaming_History_Audio_2022.json", [("2022-12-30T20:00:00Z", "u:1"), ("2023-01-10T20:00:00Z", "u:2")])
        sp("new/Streaming_History_Audio_2023.json", [("2023-01-05T20:00:00Z", "v:0"), ("2023-01-10T20:00:00Z", "v:2")])
        os.utime(self.dir / "in" / "old" / "Streaming_History_Audio_2022.json", (1672600000, 1672600000))
        self.imp()
        ev = [e for l in self.model().events.values() for e in l if e["source"] == "spotify"]
        self.assertEqual(sorted(e["date"] for e in ev), ["2022-12-30", "2023-01-05", "2023-01-10"])


class TestAjouter(Base):
    def test_zip_bankin_range_extrait_journalise_et_securise(self):
        import zipfile
        from rewind.ajouter import ajouter
        root = self.dir / "exports"
        root.mkdir()
        csvp = self.dir / "tmp.csv"
        write_bank(csvp, month_rows("2023-01"))
        z = root / "export_banks_2022-01-01_2023-02-01.zip"
        with zipfile.ZipFile(z, "w") as zz:
            zz.write(csvp, "export_banks_2022-01-01_2023-02-01/export_banks_2022-01-01_2023-02-01.csv")
            zz.writestr("../evil.txt", "x")
        cfg = dict(self.cfg, data_root=str(root), scan=["05_Banque"])
        done = ajouter(cfg, log=lambda *a: None)
        self.assertEqual(len(done), 1)
        dest = root / "05_Banque" / "2023-02-01_export_2022-01-01_a_2023-02-01"
        self.assertTrue((dest / "export_banks_2022-01-01_2023-02-01.csv").exists())
        self.assertFalse((self.dir / "evil.txt").exists() or (root / "evil.txt").exists())
        self.assertFalse(z.exists())
        self.assertTrue(list((root / "99_A-supprimer-doublons").glob("*.zip")))
        self.assertIn("EXTRACT", (root / "_journal" / "ajouts.tsv").read_text(encoding="utf-8"))
        store.import_all(cfg, log=lambda *a: None)
        self.assertEqual(len(Model(cfg).ops), len(month_rows("2023-01")))


class TestDepot(Base):
    """Dépôt depuis l'interface : reconnaissance, rangement, import, doublons, refus."""
    def setUp(self):
        super().setUp()
        (self.dir / "exports").mkdir()
        self.cfg = dict(self.cfg, data_root=str(self.dir / "exports"), scan=["05_Banque", "01_Video-et-musique"], inbox="A-importer")

    def put(self, name, data, lot="abcdef12", chosen=None):
        import io
        from rewind import depot
        return depot.stage(self.cfg, lot, name, io.BytesIO(data), len(data), chosen)

    def bank_zip(self):
        import io, zipfile
        csvp = self.dir / "tmp.csv"
        write_bank(csvp, month_rows("2023-01"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.write(csvp, "export_banks_2023-01-01_2023-01-31/export_banks_2023-01-01_2023-01-31.csv")
        return buf.getvalue()

    def test_zip_reconnu_range_importe_puis_refuse_en_double(self):
        from rewind import depot
        r = self.put("export_banks_2023-01-01_2023-01-31.zip", self.bank_zip(), chosen="spotify")
        self.assertEqual((r["status"], r["provider"]), ("prêt", "bankin"))
        self.assertIn("et non Spotify", r["message"])                      # mauvais service choisi : on le dit, on range au bon endroit
        out = depot.ingest(self.cfg, "abcdef12")["files"]
        self.assertEqual(out[0]["status"], "importé")
        self.assertTrue(out[0]["stored"].startswith("05_Banque"))
        self.assertEqual(len(self.model().ops), len(month_rows("2023-01")))
        self.assertFalse((self.dir / "data" / "depot" / "abcdef12").exists())   # zone de dépôt vidée
        again = self.put("export_banks_2023-01-01_2023-01-31.zip", self.bank_zip(), lot="abcdef13")
        self.assertEqual(again["status"], "déjà importé")
        self.assertEqual(len(list((self.dir / "exports" / "05_Banque").iterdir())), 1)   # pas de second dossier

    def test_fichiers_refuses_ou_non_reconnus_ne_laissent_rien(self):
        import io, zipfile
        self.assertEqual(self.put("notes.csv", b"a,b\n1,2\n")["status"], "non reconnu")
        self.assertEqual(self.put("programme.exe", b"x")["status"], "refusé")
        self.assertEqual(self.put("casse.zip", b"pas un zip")["status"], "refusé")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("Spotify Account Data/StreamingHistory_music_0.json", "[]")
        r = self.put("my_spotify_data.zip", buf.getvalue())
        self.assertEqual((r["status"], r["provider"]), ("non reconnu", "spotify"))
        self.assertIn("étendu", r["message"])                               # on explique quoi redemander
        r = self.put("../../evil.csv", b"a,b\n")                            # le nom ne sert jamais de chemin
        self.assertEqual(r["file"], "evil.csv")
        self.assertFalse((self.dir / "evil.csv").exists())
        self.assertFalse((self.dir / "data" / "depot").exists() and any((self.dir / "data" / "depot").rglob("*.*")))
        with self.assertRaises(ValueError):
            self.put("x.csv", b"a", lot="../ailleurs")

    def test_catalogue_sans_montant_et_etat_par_service(self):
        from rewind import depot
        from rewind.server import _walk
        self.put("export_banks_2023-01-01_2023-01-31.zip", self.bank_zip())
        depot.ingest(self.cfg, "abcdef12")
        m = self.model()
        cat = depot.catalogue(m)
        have = {p["key"]: p["have"] for p in cat["providers"]}
        self.assertEqual(have["bankin"]["n_files"], 1)
        self.assertEqual(have["spotify"]["n_files"], 0)
        out = []
        _walk(cat, "providers", {round(abs(o["amount"]), 2) for o in m.ops}, out, "providers")
        self.assertEqual(out, [])


class TestPremiereUtilisation(unittest.TestCase):
    def test_sans_config_les_reglages_par_defaut_suffisent(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = store.load_cfg(Path(d) / "absent.json")
            self.assertTrue(cfg["data_root"].endswith("exports"))
            cfg = dict(cfg, _root=d, data_root=str(Path(d) / "exports"))
            m = Model(cfg)                                                  # base vide : tout répond sans erreur
            self.assertEqual(m.home()["totals"]["days"], 0)
            self.assertEqual(m.frise(), {})
            self.assertEqual(m.usage.overview()["sources"], [])


class TestMarge(Base):
    def test_charge_fixe_exclue_des_variables_et_deduite_de_la_marge(self):
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01"))
        self.imp()
        m = self.model().months["2023-01"]
        self.assertEqual(m["status"], "ok")
        self.assertAlmostEqual(m["margin"], 1200.0)
        self.assertAlmostEqual(sum(m["daily"]), 180.0)        # loyer et salaire absents des dépenses variables
        self.assertAlmostEqual(engine.cum_ratios(m)[-1], 0.15)

    def test_virement_interne_exclu_et_apparie(self):
        extra = [("2023-01-10", "Vers livret", A, -500.0, VINT_OUT), ("2023-01-11", "De courant", B, 500.0, VINT_IN)]
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01", extra=extra))
        self.imp()
        mod = self.model()
        k = [o for o in mod.ops if "Vers livret" in o["description"] or "De courant" in o["description"]]
        self.assertTrue(all(o["kind"] == "transfer_internal" and o["paired"] for o in k))
        self.assertAlmostEqual(mod.months["2023-01"]["margin"], 1200.0)      # ni revenu ni dépense

    def test_virement_interne_non_apparie_signale(self):
        extra = [("2023-01-10", "Vers livret", A, -500.0, VINT_OUT)]
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01", extra=extra))
        self.imp()
        o = [o for o in self.model().ops if o["description"] == "Vers livret"][0]
        self.assertEqual((o["kind"], o["paired"]), ("transfer_internal", False))

    def test_un_achat_de_meme_montant_nest_pas_requalifie_en_virement(self):
        extra = [("2023-01-10", "Vers livret", A, -50.0, VINT_OUT), ("2023-01-11", "Achat cadeau", B, 50.0, ("Achats & Shopping", "Cadeaux"))]
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01", extra=extra))
        self.imp()
        achat = [o for o in self.model().ops if o["description"] == "Achat cadeau"][0]
        self.assertNotEqual(achat["kind"], "transfer_internal")

    def test_remboursement_deduit_explicitement(self):
        extra = [("2023-01-15", "Remb. ami", A, 20.0, REMB)]
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01", extra=extra))
        self.imp()
        m = self.model().months["2023-01"]
        self.assertAlmostEqual(sum(m["daily"]), 160.0)
        self.assertAlmostEqual(m["margin"], 1200.0)           # un remboursement n'est pas un revenu

    def test_marge_non_positive_aucune_marge_disponible(self):
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01", income=700.0, rent=800.0))
        self.imp()
        mod = self.model()
        self.assertEqual(mod.months["2023-01"]["status"], "nulle")
        self.assertIsNone(engine.cum_ratios(mod.months["2023-01"]))
        p = mod.day("2023-01-12")["position"]
        self.assertEqual(p["status"], "nulle")
        self.assertEqual(p["text"], "aucune marge disponible")

    def test_marge_inconnue_sans_revenu(self):
        rows = [r for r in month_rows("2023-01") if r[4] != SAL]
        self.bank("export_banks_2023-01-01_2023-01-31.csv", rows)
        self.imp()
        self.assertEqual(self.model().months["2023-01"]["status"], "inconnue")

    def test_consommation_peut_depasser_100_pour_cent(self):
        rows = month_rows("2023-01", extra=[("2023-01-25", "Gros achat", A, -2000.0, COURSES)])
        self.bank("export_banks_2023-01-01_2023-01-31.csv", rows)
        self.imp()
        self.assertGreater(engine.cum_ratios(self.model().months["2023-01"])[-1], 1.0)


class TestCouvertureBancaire(Base):
    def test_fin_d_export_annoncee_trop_loin_de_la_derniere_operation(self):
        # nom de fichier : jusqu'au 31/03, mais dernière opération le 28/01 → fin ramenée à 28/01 + 7 jours
        self.bank("export_banks_2023-01-01_2023-03-31.csv", month_rows("2023-01"))
        self.imp()
        mod = self.model()
        self.assertEqual(mod.months["2023-01"]["status"], "ok")
        self.assertNotIn("2023-02", mod.months)
        d = mod.day("2023-02-20")
        self.assertNotEqual(d.get("position", {}).get("status"), "ok")

    def test_comptes_marginaux_ne_changent_pas_le_perimetre(self):
        # un compte secondaire portant 1 opération de dépense sur ~15 (< 10 %) n'est pas dans le périmètre du mois
        extra = [(f"2023-02-{d:02d}", f"Achat Test {d}", A, -5.0, RESTO) for d in range(14, 24)]
        extra.append(("2023-02-15", "Achat Test C", "Compte C", -5.0, RESTO))
        self.bank("export_banks_2023-01-01_2023-02-28.csv", month_rows("2023-01") + month_rows("2023-02", extra=extra))
        self.imp()
        mod = self.model()
        self.assertNotIn("Compte C", mod.months["2023-02"]["accounts"])
        self.assertEqual(mod.months["2023-02"]["accounts"], mod.months["2023-01"]["accounts"])


class TestInsights(Base):
    def test_accueil_selectionne_des_journees_et_ne_montre_aucun_montant(self):
        self.bank("export_banks_2023-01-01_2023-02-28.csv", month_rows("2023-01") + month_rows("2023-02"))
        self.imp()
        mod = self.model()
        home = mod.home("2024-01-12")
        self.assertEqual(home["totals"]["days"], len(mod.stats_day))
        cards = [c for s in home["sections"] for c in s["cards"]]
        self.assertTrue(cards)
        for c in cards:
            self.assertIn(c["date"], mod.stats_day)          # chaque insight ouvre une journée qui existe
        blob = json.dumps([home, mod.top(2023)], ensure_ascii=False)
        for amount in ("2000", "800", "60.0", "30.0", "€"):
            self.assertNotIn(amount, blob)
        d = mod.day("2023-01-12")
        self.assertTrue(d["summary"])
        self.assertEqual(d["neighbors"]["prev"], "2023-01-05")

    def test_langue_ne_change_pas_les_donnees_ni_le_cache_francais(self):
        from rewind.server import route
        from rewind import insights
        self.bank("export_banks_2023-01-01_2023-02-28.csv", month_rows("2023-01") + month_rows("2023-02"))
        self.imp()
        mod = self.model()
        fr = mod.home("2024-01-12")
        en = mod.home("2024-01-12", lang="en")
        self.assertEqual(fr["totals"], en["totals"])
        self.assertEqual([[c["id"] for c in s["cards"]] for s in fr["sections"]],
                         [[c["id"] for c in s["cards"]] for s in en["sections"]])
        self.assertNotEqual(fr["sections"][0]["title"], en["sections"][0]["title"])
        self.assertEqual(mod.home("2024-01-12"), fr)
        date = "2023-01-12"
        fr_day = route(mod, "/api/day", {"date": [date]})
        en_day = route(mod, "/api/day", {"date": [date], "lang": ["en"]})
        self.assertEqual(
            [{k:v for k,v in e.items() if k != "bank_kind_label"} for e in fr_day["any_day"]],
            [{k:v for k,v in e.items() if k != "bank_kind_label"} for e in en_day["any_day"]])
        self.assertEqual(en_day["any_day"][0]["bank_kind_label"], "variable expense")
        self.assertEqual(fr_day["any_day"][0]["bank_kind_label"], "dépense variable")
        self.assertEqual(fr_day["coverage"], en_day["coverage"])
        self.assertIn("expense", en_day["summary"][0]["text"])
        self.assertIn("dépense", fr_day["summary"][0]["text"])
        self.assertEqual(route(mod, "/api/day", {"date": [date], "lang": ["xx"]}), fr_day)
        self.assertIn("January", insights.fr_date(date, lang="en"))
        blob = json.dumps([en, en_day, route(mod, "/api/top", {"year": ["2023"], "lang": ["en"]})], ensure_ascii=False)
        for amount in ("2000", "800", "60.0", "30.0", "€"):
            self.assertNotIn(amount, blob)


class TestLocaleIsolation(unittest.TestCase):
    def test_locale_nested_and_parallel(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from rewind.i18n import localize, tr, import_note
        barrier = Barrier(2)
        def request(lang):
            with localize(lang):
                barrier.wait(timeout=5)
                result = tr("Jour", "Day")
                with localize("invalid"):
                    self.assertEqual(tr("Jour", "Day"), "Jour")
                self.assertEqual(tr("Jour", "Day"), result)
            self.assertEqual(tr("Jour", "Day"), "Jour")
            return result
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(request, ["en", "fr"])), ["Day", "Jour"])
        with localize("en"):
            self.assertEqual(import_note("une ligne par article"), "one row per item")
            self.assertEqual(import_note("Mon fichier original.csv"), "Mon fichier original.csv")


class TestUsages(Base):
    def test_courbe_hebdo_pic_et_aucun_montant(self):
        # Spotify : écoute quotidienne en janvier, presque rien ensuite → une courbe hebdo avec un pic en janvier
        evs = []
        for d in range(1, 32):
            evs.append({"ts": f"2023-01-{d:02d}T20:00:00Z", "ms_played": 600000, "master_metadata_track_name": "T",
                        "master_metadata_album_artist_name": "Artiste", "spotify_track_uri": f"spotify:track:{d}"})
        evs.append({"ts": "2023-04-30T20:00:00Z", "ms_played": 1000, "master_metadata_track_name": "Fin",
                    "master_metadata_album_artist_name": "Artiste", "spotify_track_uri": "spotify:track:fin"})
        with open(self.dir / "in" / "Streaming_History_Audio_2023.json", "w", encoding="utf-8") as f:
            json.dump(evs, f)
        self.imp()
        mod = self.model()
        r = mod.usage.detail("spotify")
        self.assertTrue(r["weeks"])
        self.assertIn("pic", [e["kind"] for e in r["events"]])
        self.assertNotIn("amount", json.dumps(mod.usage.overview()))

    def test_pause_seulement_si_reprise(self):
        from rewind.usage import Usage
        u = Usage.__new__(Usage)
        mondays = [(dt.date(2024, 1, 1) + dt.timedelta(weeks=i)).isoformat() for i in range(30)]

        def r(tail):   # 10 semaines actives, 8 à zéro, puis la suite
            vals = [5.0] * 10 + [0.0] * 8 + tail
            weeks = [{"w": w, "v": v, "s": v, "best": w if v else None} for w, v in zip(mondays, vals)]
            return {"weeks": weeks, "first": mondays[0], "last": mondays[9], "last_cov": mondays[len(vals) - 1],
                    "uncertain": False, "unit": "n", "unit_label": "lectures"}
        kinds = lambda tail: [e["kind"] for e in u._events(r(tail), [])]
        self.assertIn("pause", kinds([4.0, 5.0]))            # reprise réelle → pause
        self.assertNotIn("pause", kinds([None, None, None]))  # suivie d'une zone non couverte → pas une pause


class TestComparaison(Base):
    def test_mois_incomplet_non_utilise_comme_reference(self):
        self.bank("export_banks_2023-01-01_2023-03-15.csv", month_rows("2023-01") + month_rows("2023-02") + month_rows("2023-03"))
        self.imp()
        mod = self.model()
        self.assertTrue(mod.months["2023-02"]["complete"])
        self.assertFalse(mod.months["2023-03"]["complete"])
        self.assertEqual(mod.months["2023-03"]["status"], "incomplet")
        self.assertIsNone(mod.day("2023-03-12")["position"]["mine"])           # base inconnue
        kept, _ = engine.reference_months(mod.months, "2023-03", 12)
        self.assertEqual(kept, ["2023-01", "2023-02"])
        kept, ex = engine.reference_months({**mod.months, "2023-04": dict(mod.months["2023-03"], ym="2023-04")}, "2023-04", 12)
        self.assertNotIn("2023-03", kept)

    def test_mediane_sur_mois_comparables_et_nombre_de_mois(self):
        self.bank("export_banks_2023-01-01_2023-04-30.csv",
                  month_rows("2023-01") + month_rows("2023-02") + month_rows("2023-03", income=3000.0) + month_rows("2023-04"))
        self.imp()
        p = self.model().day("2023-04-12")["position"]
        self.assertEqual(p["refs"], ["2023-01", "2023-02", "2023-03"])
        self.assertEqual(p["n_day"], 3)
        # au 12 : 120/1200 = 10 % (jan, fév) ; 120/2200 = 5,45 % (mars) → médiane 10 %
        self.assertAlmostEqual(p["median_day"], 0.10)

    def test_comparaison_au_31(self):
        # février n'a pas de 31 : exclu ; janvier et mars comparables au 31 avril? avril n'a pas de 31 non plus.
        self.bank("export_banks_2023-01-01_2023-03-31.csv", month_rows("2023-01") + month_rows("2023-02") + month_rows("2023-03"))
        self.imp()
        mod = self.model()
        kept, ex = engine.reference_months(mod.months, "2023-03", 31)
        self.assertEqual(kept, ["2023-01"])
        self.assertEqual([e for e in ex if e[0] == "2023-02"][0][1], "ce jour n'existe pas dans ce mois")
        p = mod.day("2023-03-31")["position"]
        self.assertEqual(p["refs"], ["2023-01"])
        self.assertEqual(prev_month_same_day("2023-03-31"), None)
        self.assertEqual(prev_month_same_day("2023-03-30"), None)
        self.assertEqual(prev_month_same_day("2023-03-28"), "2023-02-28")
        self.assertEqual(prev_month_same_day("2023-01-15"), "2022-12-15")

    def test_perimetre_de_comptes_different_exclu(self):
        feb = [r for r in month_rows("2023-02") if r[2] != B]          # février sans le compte B
        self.bank("export_banks_2023-01-01_2023-03-31.csv", month_rows("2023-01") + feb + month_rows("2023-03"))
        self.imp()
        kept, ex = engine.reference_months(self.model().months, "2023-03", 12)
        self.assertEqual(kept, ["2023-01"])
        self.assertIn("périmètre", [e for e in ex if e[0] == "2023-02"][0][1])


class TestEvenementsEtCouverture(Base):
    def netflix_simple(self, rows, name="NetflixViewingHistory.csv"):
        with open(self.dir / "in" / name, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f); w.writerow(["Title", "Date"]); w.writerows(rows)

    def test_evenement_sans_heure_reste_dans_la_journee(self):
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01"))
        self.netflix_simple([("Série fictive: Saison 1: Épisode 1", "01/12/23"), ("Autre titre", "01/20/23")])   # le 20 lève l'ambiguïté (M/J/AA)
        self.imp()
        d = self.model().day("2023-01-12")
        ev = [e for e in d["any_day"] if e["source"] == "netflix"]
        self.assertEqual(len(ev), 1)
        self.assertEqual((ev[0]["precision"], ev[0]["time"]), ("day", None))
        self.assertFalse([e for e in d["timed"] if e["source"] == "netflix"])

    def test_pas_d_activite_vs_non_couvert(self):
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01"))
        self.netflix_simple([("A", "01/12/23"), ("B", "01/20/23")])
        self.imp()
        mod = self.model()
        self.assertEqual(mod.state("netflix", "2023-01-12"), "activite")
        self.assertEqual(mod.state("netflix", "2023-01-15"), "aucune")          # couvert, rien ce jour-là
        self.assertEqual(mod.state("netflix", "2022-12-01"), "non_couvert")     # hors export
        self.assertEqual(mod.state("spotify", "2023-01-15"), "non_couvert")     # aucune source importée

    def test_date_netflix_ambigue_refusee(self):
        self.netflix_simple([("A", "01/02/23")])
        with self.assertRaises(ValueError):
            self.imp()

    def test_date_netflix_jour_mois(self):
        self.netflix_simple([("A", "25/01/23")])
        self.imp()
        self.assertEqual(list(self.model().events)[0], "2023-01-25")


class TestConfidentialite(Base):
    def test_aucun_montant_dans_les_reponses(self):
        rows = month_rows("2023-01", extra=[("2023-01-14", "Dîner", A, -123.45, RESTO), ("2023-01-15", "Dîner", A, -77.77, RESTO)])
        self.bank("export_banks_2023-01-01_2023-02-28.csv", rows + month_rows("2023-02"))
        self.imp()
        mod = self.model()
        blob = json.dumps([mod.meta(), mod.frise()] + [mod.day(d) for d in mod.ops_by_date], ensure_ascii=False)
        for forbidden in ("123.45", "77.77", "2000.0", "800.0", "1200.0", '"amount"', '"montant"', "€"):
            self.assertNotIn(forbidden, blob)
        for d in ("2023-01-14",):
            card = [e for e in mod.day(d)["any_day"] if e["title"] == "Dîner"][0]
            self.assertIn("share", card)
            self.assertLess(card["share"], 1)

    def test_mediane_par_operation_exige_trois_operations(self):
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01"))
        self.imp()
        mod = self.model()
        c = [e for e in mod.day("2023-01-12")["any_day"] if e["title"].startswith("Supermarché")][0]
        self.assertIsNone(c["median_share"])                                 # 2 opérations seulement
        self.assertEqual(c["n_median"], 2)

    def test_originaux_intacts(self):
        self.bank("export_banks_2023-01-01_2023-01-31.csv", month_rows("2023-01"))
        p = self.dir / "in" / "export_banks_2023-01-01_2023-01-31.csv"
        before = (p.read_bytes(), p.stat().st_mtime_ns)
        self.imp()
        self.assertEqual(before, (p.read_bytes(), p.stat().st_mtime_ns))


PV_B = ("﻿Playback Start Datetime (UTC),Playback End Datetime (UTC),Title,Seconds Viewed,Material Type Description,Stream Type\n"
        '2024-03-02 20:10:00,Not available,"""Pilote-Les Voisins - Saison 1""",2400.25200,"""Full""","""VOD"""\n'
        '2024-03-02 21:00:00.651,Not available,"""Le Rendez-vous-Les Voisins - Saison 1""",2500.00000,"""Feature""","""VOD"""\n'
        '2024-03-03 20:00:00,Not available,"""Un Film Test""",5400.00000,"""Full""","""VOD"""\n'
        '2024-03-03 19:58:00,Not available,"""Un Film Test""",90.00000,"""Trailer""","""VOD"""\n'
        '2024-03-04 20:00:00,Not available,"""Not available""",3000.00000,"""Full""","""VOD"""\n'
        '2024-03-05 20:00:00,Not available,"""Un Film Test""",12.00000,"""Full""","""VOD"""\n')
PV_C = ('"Playback Start Datetime (UTC)","Seconds Viewed","Stream Type",Title\n'
        '2026-06-19T04:13:36Z,3600,"""VOD""","""Finale-Les Voisins - Season 2"""\n')
PV_A = ("Playback Hour,Operating System,Video Type,Title\n"
        "01/13/2016 22:00:00,TV,Feature,Un Film Test\n01/13/2016 22:00:00,TV,Trailer,Un Film Test\n")
AMZ_OLD = ("Website,Order ID,Order Date,Currency,Unit Price,Total Owed,ASIN,Quantity,Order Status,Product Name\n"
           'Amazon.fr,111-1,2024-03-02T09:15:00Z,EUR,10,"43.21",A1,1,Closed,Carnet de test\n'
           "Amazon.fr,111-1,2024-03-02T09:15:00Z,EUR,5,6.79,A2,2,Closed,\"Stylo de test, lot de 2\"\n"
           "Amazon.fr,111-2,2024-03-09T09:15:00Z,EUR,99,99,A3,1,Cancelled,Article annulé\n")
AMZ_NEW = ('ASIN,Currency,"Order Date","Order ID","Order Status","Original Quantity","Product Name","Total Amount","Total Discounts",Website\n'
           "A9,EUR,2024-04-02T09:15:00Z,222-1,Closed,1,\"Lampe de test\",\"1,234.50\",'-89',Amazon.fr\n")


class TestAmazon(Base):
    """Export Amazon : Prime Video (trois générations de fichier) et commandes (deux présentations)."""
    def put(self, name, text):
        (self.dir / "in" / name).write_text(text, encoding="utf-8")

    def test_prime_video_guillemets_bandes_annonces_et_series(self):
        self.put("PrimeVideo.ViewingHistory.csv", PV_B)
        r = self.imp()[0]
        self.assertEqual((r["source"], r["lignes"]), ("prime_video", 3))      # bande-annonce, titre vide et < 1 min écartés
        m = self.model()
        ev = m.day("2024-03-02")["timed"]
        self.assertEqual([e["title"] for e in ev], ["Les Voisins: Saison 1: Pilote", "Les Voisins: Saison 1: Le Rendez-vous"])
        self.assertEqual((ev[0]["time"], ev[0]["minutes"]), ("21:10", 40))    # UTC → heure de Paris
        self.assertEqual(m.state("prime", "2024-03-05"), "aucune")            # couvert, mais rien de compté ce jour-là
        self.assertEqual(m.usage.series("prime")["active_days"], 2)

    def test_prime_video_autres_generations(self):
        self.put("Viewing History.csv", PV_C)
        self.put("Digital.PrimeVideo.Viewinghistory.csv", PV_A)
        self.assertEqual(sorted((r["source"], r["lignes"]) for r in self.imp()), [("prime_video", 1), ("prime_video", 1)])
        m = self.model()
        self.assertEqual(m.day("2026-06-19")["timed"][0]["title"], "Les Voisins: Saison 2: Finale")
        self.assertEqual(m.day("2016-01-13")["timed"][0]["time"], "23:00")    # ancien format : heure seule, sans durée

    def test_commandes_deux_presentations_sans_aucun_montant(self):
        from rewind.server import _walk
        self.put("Retail.OrderHistory.1.csv", AMZ_OLD)
        self.put("Order History.csv", AMZ_NEW)
        self.bank("export_banks_2024-03-01_2024-03-31.csv", month_rows("2024-03", extra=[("2024-03-03", "AMAZON PAYMENTS", A, -50.0, COURSES)]))
        self.assertEqual(sorted(r["lignes"] for r in self.imp() if r["source"] == "amazon_orders"), [1, 2])
        m = self.model()
        d = m.day("2024-03-02")
        ev = sorted((e for e in d["timed"] if e["source"] == "amazon"), key=lambda e: e["title"])
        self.assertEqual([e["title"] for e in ev], ["Carnet de test", "Stylo de test, lot de 2"])
        self.assertEqual(ev[0]["badges"], ["paiement déjà compté dans Bankin'"])       # 43,21 + 6,79 = le débit du lendemain
        self.assertIn("1 commande · 2 articles", [p["text"] for p in d["summary"]])
        self.assertEqual(m.day("2024-03-09")["timed"], [])                              # commande annulée
        lampe = m.day("2024-04-02")["timed"][0]
        self.assertEqual((lampe["title"], lampe["badges"]), ("Lampe de test", []))      # hors couverture bancaire : pas d'avis
        prix = {e["_amount"] for lst in m.events.values() for e in lst}
        self.assertEqual(prix, {43.21, 6.79, 1234.5})
        out = []
        for day in ("2024-03-02", "2024-04-02"):
            _walk(m.day(day), "day", prix | {50.0}, out, day)
        self.assertEqual(out, [])

    def test_zip_amazon_depose_range_et_importe(self):
        import io, zipfile
        from rewind import depot
        (self.dir / "exports").mkdir()
        self.cfg = dict(self.cfg, data_root=str(self.dir / "exports"), scan=["05_Banque"], inbox="A-importer")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("Your Amazon Orders/Order History.csv", AMZ_NEW)
            z.writestr("Your Prime Video Viewing Activity/Viewing History.csv", PV_C)
            z.writestr("Your Saved Addresses/Addresses.csv", "a,b\n")
        r = depot.stage(self.cfg, "abcdef12", "All Data Categories.zip", io.BytesIO(buf.getvalue()), len(buf.getvalue()))
        self.assertEqual((r["status"], r["provider"]), ("prêt", "amazon"))
        out = depot.ingest(self.cfg, "abcdef12")["files"][0]
        self.assertEqual((out["status"], out["rows"]), ("importé", 2))
        self.assertTrue(out["stored"].startswith("06_Amazon"))
        have = {p["key"]: p["have"] for p in depot.catalogue(self.model())["providers"]}["amazon"]
        self.assertEqual((have["n_files"], have["start"], have["end"]), (2, "2024-04-02", "2026-06-19"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("Kindle.Devices.ReadingSession/Kindle.Devices.ReadingSession.csv", "a,b\n")
        r = depot.stage(self.cfg, "abcdef13", "Kindle.zip", io.BytesIO(buf.getvalue()), len(buf.getvalue()))
        self.assertEqual((r["status"], r["provider"]), ("non reconnu", "amazon"))


if __name__ == "__main__":
    unittest.main()


# ------------------------------------------------------------------ Top 10 Netflix (classement et visionnages fictifs)
TOP10_HEAD = ["country_name", "country_iso2", "week", "category", "weekly_rank", "show_title", "season_title",
              "cumulative_weeks_in_top_10"]
# Semaines (dimanches) : 25/02, 03/03, 10/03, 24/03, 31/03/2024 ; le 17/03 est absent de l'archive.
TOP10_ROWS = [
    ("FR", "2024-02-25", "TV", 8, "Série Beta", "Série Beta: Season 1", 1),
    ("FR", "2024-02-25", "Films", 1, "Film Zêta", "N/A", 1),
    ("FR", "2024-03-03", "TV", 2, "Wednesday", "Wednesday: Season 1", 1),
    ("FR", "2024-03-03", "TV", 6, "The Gamma", "The Gamma: Limited Series", 1),
    ("FR", "2024-03-03", "Films", 4, "The Gamma", "N/A", 1),
    ("FR", "2024-03-10", "Films", 3, "Film Alpha", "N/A", 1),
    ("FR", "2024-03-10", "Films", 7, "Film Kappa: Volume 2", "N/A", 1),
    ("FR", "2024-03-10", "TV", 5, "Série Beta", "Série Beta: Season 2", 1),
    ("FR", "2024-03-24", "TV", 1, "Série Delta", "Série Delta: Season 1", 1),
    ("FR", "2024-03-24", "Films", 2, "Film Alpha", "N/A", 2),
    ("FR", "2024-03-31", "Films", 1, "Film Alpha", "N/A", 3),
    ("FR", "2024-03-31", "TV", 1, "Série Delta", "Série Delta: Season 1", 2),
    ("ES", "2024-03-10", "Films", 1, "Film Epsilon", "N/A", 1),
    ("ES", "2024-03-10", "TV", 1, "Serie Iota", "Serie Iota: Season 1", 1),
    ("IT", "2024-03-10", "Films", 1, "Film Italien", "N/A", 1),     # pays non demandé : ignoré
]


def write_top10(path, rows, head=TOP10_HEAD):
    names = {"FR": "France", "ES": "Spain", "IT": "Italy"}
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(head)
        for c, wk, cat, rank, show, season, cum in rows:
            w.writerow([names[c], c, wk, cat, rank, show, season, cum])


class TestTop10(Base):
    NF_HEAD = ["Profile Name", "Start Time", "Duration", "Attributes", "Title", "Supplemental Video Type",
               "Device Type", "Bookmark", "Latest Bookmark", "Country"]

    def setUp(self):
        super().setUp()
        self.cfg["top10"] = {"pays_par_defaut": "FR"}
        self.tsv = self.dir / "top10.tsv"
        write_top10(self.tsv, TOP10_ROWS)

    def netflix(self, views):
        """views : (date 'AAAA-MM-JJ', titre[, pays]) — heure fixe 12:00 UTC (même jour à Paris)."""
        with open(self.dir / "in" / "ViewingActivity.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(self.NF_HEAD)
            for i, v in enumerate(views):
                d, title, country = (v + ("FR (France)",))[:3]
                w.writerow(["Démo", f"{d} 12:{i % 60:02d}:00", "00:45:00", "", title, "", "TV", "", "", country])
        self.imp()

    def load_top10(self, path=None, pays=("FR", "ES")):
        from rewind import top10
        from rewind.db import connect
        con = connect(self.dir / "data" / "t.db")
        r = top10.import_tsv(con, path or self.tsv, pays)
        con.close()
        return r

    def views(self):
        mod = self.model()
        return mod, {m["title"] + "|" + m["date"]: m for m in mod.top10.views}

    # --- les cinq cas demandés
    def test_titre_classe_la_meme_semaine(self):
        self.netflix([("2024-03-06", "Film Alpha")])
        self.load_top10()
        mod, v = self.views()
        m = v["Film Alpha|2024-03-06"]
        self.assertEqual((m["state"], m["rank"], m["week"]), ("top", 3, "2024-03-10"))
        ev = [e for e in mod.day("2024-03-06")["timed"] if e["source"] == "netflix"][0]
        self.assertEqual(ev["top10"]["label"], "Nº 3 · Top 10 Netflix France cette semaine")

    def test_autre_saison_classee(self):
        self.netflix([("2024-03-06", "Série Beta: Saison 1: Épisode 2")])
        self.load_top10()
        m = self.views()[1]["Série Beta: Saison 1: Épisode 2|2024-03-06"]
        self.assertEqual(m["state"], "hors")                 # la saison 2 était classée, pas la 1
        self.assertIn("Season 2", m["note"])

    def test_titre_ambigu_jamais_valide(self):
        self.netflix([("2024-02-28", "The Gamma"),                         # film ET série portent ce nom
                      ("2024-03-06", "Série Beta: Un épisode sans saison"),  # série classée, saison inconnue
                      ("2024-03-06", "Titre Inconnu")])                    # introuvable : pas « hors » pour autant
        self.load_top10()
        v = self.views()[1]
        self.assertEqual(v["The Gamma|2024-02-28"]["state"], "a_verifier")
        self.assertIn("film ou série", v["The Gamma|2024-02-28"]["note"])
        self.assertEqual(v["Série Beta: Un épisode sans saison|2024-03-06"]["state"], "a_verifier")
        self.assertEqual(v["Titre Inconnu|2024-03-06"]["state"], "a_verifier")

    def test_semaine_absente_ou_pas_publiee(self):
        self.netflix([("2024-03-14", "Film Alpha"),      # semaine du 17/03 : absente de l'archive
                      ("2024-04-03", "Film Alpha"),      # semaine du 07/04 : pas encore publiée
                      ("2024-01-10", "Film Alpha")])     # avant le début de l'archive
        self.load_top10()
        mod, v = self.views()
        for k, why in (("Film Alpha|2024-03-14", "absente"), ("Film Alpha|2024-04-03", "pas encore publiée"),
                       ("Film Alpha|2024-01-10", "avant le début")):
            self.assertEqual(v[k]["state"], "non_couverte")
            self.assertIn(why, v[k]["note"])
        mo = mod.top10.months()["2024-03"]
        self.assertEqual((mo["hors"], mo["non_couverte"], mo["verifiables"], mo["pct"]), (0, 1, 0, None))

    def test_vu_avant_la_premiere_entree(self):
        self.netflix([("2024-03-05", "Série Delta: Saison 1: Épisode 1"),   # entre dans le Top 10 le 24/03
                      ("2024-03-06", "Série Delta: Saison 1: Épisode 2"),
                      ("2024-03-27", "Film Alpha"),                          # vu après son entrée (10/03)
                      ("2024-02-10", "Série Beta: Saison 1: Épisode 1")])    # avant l'archive : indécidable
        self.load_top10()
        mod, v = self.views()
        self.assertEqual(v["Série Delta: Saison 1: Épisode 1|2024-03-05"]["state"], "hors")
        b = mod.top10.before_entry()
        self.assertEqual(len(b["before"]), 1)
        d = b["before"][0]
        self.assertEqual((d["title"], d["season"], d["entry_week"], d["weeks_before"], d["best_rank"], d["n_views_before"]),
                         ("Série Delta", "saison 1", "2024-03-24", 2, 1, 2))
        self.assertEqual(b["after"], 1)
        self.assertTrue(any("antérieur au début de l'archive" in u["reason"] for u in b["undecided"]))

    # --- règles complémentaires
    def test_semaine_du_lundi_au_dimanche(self):
        self.netflix([("2024-03-10", "Film Alpha"), ("2024-03-11", "Film Alpha")])   # dimanche, puis lundi
        self.load_top10()
        v = self.views()[1]
        self.assertEqual((v["Film Alpha|2024-03-10"]["week"], v["Film Alpha|2024-03-10"]["state"]), ("2024-03-10", "top"))
        self.assertEqual(v["Film Alpha|2024-03-11"]["week"], "2024-03-17")

    def test_film_dont_le_titre_ressemble_a_une_saison(self):
        self.netflix([("2024-03-06", "Film Kappa : Volume 2")])
        self.load_top10()
        m = self.views()[1]["Film Kappa : Volume 2|2024-03-06"]
        self.assertEqual((m["state"], m["category"], m["rank"]), ("top", "films", 7))

    def test_alias_titre_francais_et_jamais_classe(self):
        (self.dir / "top10_alias.json").write_text(json.dumps({"Titre Inconnu": None}), encoding="utf-8")
        self.netflix([("2024-02-28", "Mercredi: Saison 1: Épisode 3"), ("2024-03-06", "Titre Inconnu")])
        self.load_top10()
        v = self.views()[1]
        self.assertEqual((v["Mercredi: Saison 1: Épisode 3|2024-02-28"]["state"], v["Mercredi: Saison 1: Épisode 3|2024-02-28"]["rank"]), ("top", 2))
        self.assertEqual(v["Titre Inconnu|2024-03-06"]["state"], "hors")

    def test_espagne_par_pays_du_visionnage_ou_par_periode(self):
        self.netflix([("2024-03-07", "Film Epsilon", "ES (Spain)"), ("2024-03-07", "Film Epsilon", "FR (France)"),
                      ("2024-03-08", "Film Italien", "IT (Italy)")])
        self.load_top10()
        mod, v = self.views()
        es = [m for m in mod.top10.views if m["country"] == "ES"][0]
        self.assertEqual((es["state"], es["rank"]), ("top", 1))
        self.assertEqual(mod.top10.badge(es["uid"])["label"], "Nº 1 · Top 10 Netflix Espagne cette semaine")
        fr = [m for m in mod.top10.views if m["country"] == "FR"][0]
        self.assertEqual(fr["state"], "hors")
        it = [m for m in mod.top10.views if m["country"] == "IT"][0]
        self.assertEqual(it["state"], "non_couverte")       # Italie non importée : pas « hors »
        # export sans pays (historique simple) : la période déclarée décide
        from rewind.top10 import Top10
        t = Top10({**self.cfg, "top10": {"periodes": [{"pays": "ES", "du": "2024-03-01", "au": "2024-03-31"}]}},
                  [], [], str)
        self.assertEqual(t.country_for({"date": "2024-03-07", "meta": {}}), "ES")
        self.assertEqual(t.country_for({"date": "2024-04-07", "meta": {}}), "FR")

    def test_part_mensuelle_compte_chaque_visionnage(self):
        self.netflix([("2024-03-06", "Film Alpha"), ("2024-03-07", "Film Alpha"), ("2024-03-06", "Série Beta: Saison 1: Épisode 2"),
                      ("2024-03-06", "Titre Inconnu"), ("2024-03-14", "Film Alpha")])
        self.load_top10()
        mo = self.model().top10.months()["2024-03"]
        self.assertEqual((mo["n"], mo["top"], mo["hors"], mo["a_verifier"], mo["non_couverte"], mo["verifiables"], mo["ecartes"], mo["pct"]),
                         (5, 2, 1, 1, 1, 3, 2, 67))

    def test_import_rejouable_sans_doublon(self):
        r1 = self.load_top10()
        self.assertEqual((r1["classements_nouveaux"], r1["pays"]), (12, "ES, FR"))
        self.assertNotIn("IT", r1["pays"])
        r2 = self.load_top10()
        self.assertEqual((r2["classements_nouveaux"], r2["classements_mis_a_jour"], r2["classements_inchangés"]), (0, 0, 12))
        revised = [r if r[4] != "Film Alpha" or r[1] != "2024-03-10" else r[:3] + (4,) + r[4:] for r in TOP10_ROWS]
        write_top10(self.dir / "rev.tsv", revised)
        r3 = self.load_top10(self.dir / "rev.tsv")
        self.assertEqual(r3["classements_mis_a_jour"], 1)
        from rewind.db import connect
        con = connect(self.dir / "data" / "t.db")
        self.assertEqual(con.execute("SELECT COUNT(*) FROM top10").fetchone()[0], 14)
        self.assertEqual(con.execute("SELECT rank FROM top10 WHERE show_title='Film Alpha' AND week='2024-03-10'").fetchone()[0], 4)
        con.close()

    def test_colonnes_verifiees(self):
        write_top10(self.dir / "bad.tsv", [], head=[c for c in TOP10_HEAD if c != "weekly_rank"])
        with self.assertRaises(ValueError) as e:
            self.load_top10(self.dir / "bad.tsv")
        self.assertIn("weekly_rank", str(e.exception))

    def test_telechargement_n_envoie_rien(self):
        from rewind import top10
        sent = []

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return self.data

        class FakeOpener:
            def open(self, req, timeout=None):
                sent.append(req)
                r = FakeResp()
                r.data = ("\t".join(TOP10_HEAD) + "\n").encode()
                return r
        out = top10.download(self.dir / "dl", opener=FakeOpener(), today=dt.date(2024, 4, 1))
        req = sent[0]
        self.assertEqual((req.get_method(), req.data, req.full_url), ("GET", None, top10.URL))
        self.assertFalse({k.lower() for k in req.headers} & {"cookie", "authorization", "referer"})
        self.assertTrue(out.name.startswith("2024-04-01_"))

    def test_aucun_montant_dans_l_api_top10(self):
        from rewind import server
        self.netflix([("2024-03-06", "Film Alpha")])
        self.load_top10()
        self.assertEqual(server.privacy_check(self.cfg), 0)
        self.assertIn("/api/top10", Path(server.__file__).read_text(encoding="utf-8"))

    def test_bouton_telecharger_le_classement(self):
        """Le bouton de la vue Top 10 fait le même travail que la commande, et ne renvoie que des nombres."""
        import threading
        import urllib.error
        import urllib.request
        from http.server import ThreadingHTTPServer
        from unittest import mock
        from rewind import server, top10
        self.netflix([("2024-03-06", "Film Alpha"), ("2024-03-12", "Série Delta: Saison 1: Épisode 1")])
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.cfg))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/top10/telecharger"

        def post(body, headers={"X-Rewind": "1"}):
            req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=headers)
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                with e:
                    return e.code, json.loads(e.read())
        try:
            with mock.patch.object(top10, "download", return_value=self.tsv) as dl:
                self.assertEqual(post({"pays": "FR"}, {})[0], 403)                 # écriture hors page locale
                self.assertEqual(post({"pays": "FR;rm"})[0], 400)
                self.assertFalse(dl.called)
                code, r = post({"pays": "fr, es"})
            self.assertEqual(code, 200)
            self.assertEqual(r["pays"], ["FR", "ES"])
            self.assertEqual(set(r), {"pays", "semaines", "pct", "verifiables"})
            self.assertTrue(self.model().top10.available)
            with mock.patch.object(top10, "download", side_effect=urllib.error.URLError("hors ligne")):
                code, r = post({"pays": "FR"})
            self.assertEqual(code, 502)
            self.assertIn("connexion", r["error"])
        finally:
            srv.shutdown()
            srv.server_close()


class TestProfilsEtAppareils(Base):
    """Tous les profils sont importés ; netflix_profiles agit à l'affichage, sans réimport ; une base existante est relue."""
    NF_HEAD = ["Profile Name", "Start Time", "Duration", "Attributes", "Title", "Supplemental Video Type",
               "Device Type", "Bookmark", "Latest Bookmark", "Country"]
    VIEWS = [("Moi", "2024-03-04 20:00:00", "Série A: Saison 1: Épisode 1", "Samsung TV"),
             ("Moi", "2024-03-05 20:00:00", "Série A: Saison 1: Épisode 2", "Apple iPhone"),
             ("Invité", "2024-03-05 21:00:00", "Dessin animé", "Samsung TV"),
             ("Invité", "2024-03-06 09:00:00", "Dessin animé", "Samsung TV")]

    def netflix(self):
        with open(self.dir / "in" / "ViewingActivity.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(self.NF_HEAD)
            for prof, start, title, dev in self.VIEWS:
                w.writerow([prof, start, "00:45:00", "", title, "", dev, "", "", "FR (France)"])

    def rows(self):
        from rewind.db import connect
        con = connect(self.dir / "data" / "t.db")
        r = [(x["title"], json.loads(x["meta"])) for x in con.execute("SELECT title, meta FROM events WHERE source='netflix'")]
        con.close()
        return r

    def nf(self, mod):
        return [e for lst in mod.events.values() for e in lst if e["source"] == "netflix"]

    def test_tous_les_profils_en_base_filtre_a_l_affichage(self):
        self.cfg["netflix_profiles"] = ["moi"]          # casse et accents ignorés
        self.netflix()
        self.imp()
        rows = self.rows()
        self.assertEqual(len(rows), 4)
        self.assertEqual({m["profile"] for _, m in rows}, {"Moi", "Invité"})
        self.assertEqual({m["device"] for _, m in rows}, {"Samsung TV", "Apple iPhone"})
        mod = self.model()
        self.assertEqual(len(self.nf(mod)), 2)
        meta = mod.meta()["profiles"]["netflix"]
        self.assertEqual((meta["n"], meta["hidden_events"], meta["filtered"]), (2, 2, True))
        self.assertNotIn("Invité", json.dumps(mod.meta(), ensure_ascii=False))   # jamais de nom de profil dans l'API
        self.cfg["netflix_profiles"] = []               # changer d'avis : pas de réimport
        self.assertEqual(len(self.nf(self.model())), 4)

    def test_base_existante_relue_une_fois_sans_doublon(self):
        """Simule une base faite par l'ancien lecteur : seuls les visionnages de « Moi », sans appareil, version 1."""
        from rewind.db import connect
        self.cfg["netflix_profiles"] = ["Moi"]
        self.netflix()
        self.imp()
        con = connect(self.dir / "data" / "t.db")
        con.execute("DELETE FROM events WHERE json_extract(meta,'$.profile') <> 'Moi'")
        con.execute("UPDATE events SET meta=json_remove(json_remove(meta,'$.profile'),'$.device')")
        con.execute("UPDATE imports SET reader=NULL")
        con.commit()
        con.close()
        self.assertEqual(len(self.rows()), 2)
        r = self.imp()
        self.assertEqual(r[0]["status"], "relu (lecteur mis à jour)")
        self.assertEqual((r[0]["nouveaux"], r[0]["doublons_ignorés"]), (2, 2))
        rows = self.rows()
        self.assertEqual(len(rows), 4)
        self.assertTrue(all("profile" in m and "device" in m for _, m in rows))
        self.assertIn("déjà importé", self.imp()[0]["status"])   # une seule relecture
        self.assertEqual(len(self.nf(self.model())), 2)

    def test_appareil_spotify_sans_ip_ni_version(self):
        from rewind.importers.sources import _sp_device
        self.assertEqual(_sp_device("Android OS 9 API 28 (samsung, SM-G960F)"), "Android · samsung SM-G960F")
        self.assertEqual(_sp_device("iOS 14.4 (iPhone12,1)"), "iOS · iPhone12 1")
        self.assertEqual(_sp_device("OS X 10.15.7 [x86 8]"), "Mac")
        self.assertEqual(_sp_device("web_player osx 10.15.7;chrome 87.0;desktop"), "Lecteur web")
        self.assertEqual(_sp_device("Partner sonos_ppc Sonos;Play:1"), "Partenaire · sonos")
        data = [{"ts": "2024-03-04T20:03:00Z", "ms_played": 180000, "master_metadata_track_name": "Titre",
                 "master_metadata_album_artist_name": "Artiste", "spotify_track_uri": "spotify:track:1",
                 "platform": "Android OS 9 API 28 (samsung, SM-G960F)", "ip_addr_decrypted": "192.0.2.1",
                 "user_agent_decrypted": "x", "username": "u", "conn_country": "FR", "incognito_mode": True}]
        (self.dir / "in" / "Streaming_History_Audio_2024_0.json").write_text(json.dumps(data), encoding="utf-8")
        self.imp()
        from rewind.db import connect
        con = connect(self.dir / "data" / "t.db")
        meta = con.execute("SELECT meta FROM events WHERE source='spotify'").fetchone()[0]
        con.close()
        self.assertEqual(json.loads(meta)["device"], "Android · samsung SM-G960F")
        self.assertTrue(json.loads(meta)["incognito"])
        for secret in ("192.0.2.1", "conn_country", "username", "user_agent"):
            self.assertNotIn(secret, meta)


class TestPersonnes(Base):
    """Personnes, règles, exceptions, vues ; rien n'est attribué sans décision enregistrée."""
    NF_HEAD = TestProfilsEtAppareils.NF_HEAD

    def setUp(self):
        super().setUp()
        rows = [("Moi", "2024-03-04 19:00:00", "Série A: Saison 1: Épisode 1", "Samsung TV"),
                ("Moi", "2024-03-05 07:30:00", "Dessin animé: Saison 2: Épisode 3", "Samsung TV"),
                ("Moi", "2024-03-05 20:00:00", "Série A: Saison 1: Épisode 2", "Apple iPhone"),
                ("Coloc", "2024-03-06 21:00:00", "Film B", "Samsung TV")]
        with open(self.dir / "in" / "ViewingActivity.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(self.NF_HEAD)
            for prof, start, title, dev in rows:
                w.writerow([prof, start, "00:45:00", "", title, "", dev, "", "", "FR (France)"])
        data = [{"ts": f"2024-03-0{d}T{h:02d}:10:00Z", "ms_played": 120000, "master_metadata_track_name": f"T{d}{h}",
                 "master_metadata_album_artist_name": "Artiste", "spotify_track_uri": f"spotify:track:{d}{h}", "platform": plat}
                for d, h, plat in ((4, 22, "Partner sonos_ppc"), (5, 1, "Partner sonos_ppc"), (5, 12, "OS X 10.15 [x86 8]"))]
        (self.dir / "in" / "Streaming_History_Audio_2024_0.json").write_text(json.dumps(data), encoding="utf-8")
        self.imp()

    def doc(self, **kw):
        d = {"personnes": [{"id": "moi", "nom": "Moi"}, {"id": "p-enf", "nom": "Enfants"}, {"id": "p-col", "nom": "Coloc"}],
             "profils": {}, "regles": [], "exceptions": {}}
        d.update(kw)
        (self.dir / "personnes.json").write_text(json.dumps(d), encoding="utf-8")

    def qui(self, mod, src="netflix"):
        return {e["title"]: e["qui"] for e in mod.partage if e["source"] == src}

    def uid(self, title):
        return next(e["uid"] for e in self.model().partage if e["title"] == title)

    def test_sans_fichier_tout_est_a_moi(self):
        mod = self.model()
        self.assertEqual(set(self.qui(mod).values()), {"moi"})
        self.assertEqual(len([e for l in mod.events.values() for e in l if e["source"] == "netflix"]), 4)
        self.assertEqual(mod.meta()["personnes"], [{"id": "moi", "nom": "Moi"}])

    def test_priorite_exception_regle_precise_regle_profil(self):
        film = self.uid("Film B")
        ep2 = self.uid("Série A: Saison 1: Épisode 2")
        self.doc(profils={"netflix": {"Coloc": "p-col"}},
                 regles=[{"id": "r1", "personne": "p-enf", "source": "netflix", "appareil": "Samsung TV"},
                         {"id": "r2", "personne": "moi", "source": "netflix", "appareil": "Samsung TV", "serie": "Série A"}],
                 exceptions={ep2: "p-col"})
        q = self.qui(self.model())
        self.assertEqual(q["Dessin animé: Saison 2: Épisode 3"], "p-enf")     # règle appareil
        self.assertEqual(q["Série A: Saison 1: Épisode 1"], "moi")            # règle plus précise (appareil + série)
        self.assertEqual(q["Série A: Saison 1: Épisode 2"], "p-col")          # exception
        self.assertEqual(q["Film B"], "p-enf")                                # une règle l'emporte sur le profil
        self.doc(profils={"netflix": {"Coloc": "p-col"}})
        self.assertEqual(self.qui(self.model())["Film B"], "p-col")           # sans règle : le profil
        self.assertIn(film, {e["uid"] for e in self.model().partage})

    def test_creneau_qui_passe_minuit_et_vues(self):
        self.doc(regles=[{"id": "r1", "personne": "p-col", "source": "spotify", "appareil": "Partenaire · sonos", "heures": [22, 3]}])
        q = self.qui(self.model(), "spotify")
        self.assertEqual((q["T422"], q["T51"], q["T512"]), ("p-col", "p-col", "moi"))   # 23 h et 2 h à Paris ; 13 h sur le Mac
        nsp = lambda m: sum(1 for l in m.events.values() for e in l if e["source"] == "spotify")
        self.assertEqual(nsp(Model(self.cfg)), 1)
        self.assertEqual(nsp(Model(self.cfg, "p-col")), 2)
        self.assertEqual(nsp(Model(self.cfg, "foyer")), 3)
        m = Model(self.cfg, "inconnu")                                        # personne supprimée : retour à « Moi »
        self.assertEqual((m.vue, nsp(m)), ("moi", 1))
        self.assertEqual(m.meta()["vue"]["masques"], {"spotify": 2})

    def test_netflix_profiles_sans_attribution_va_dans_autres_profils(self):
        self.cfg["netflix_profiles"] = ["Moi"]
        mod = self.model()
        self.assertEqual(self.qui(mod)["Film B"], "autres-profils")
        self.assertIn({"id": "autres-profils", "nom": "Autres profils"}, mod.meta()["personnes"])
        self.doc(profils={"netflix": {"Coloc": "p-col"}})
        self.assertEqual(self.qui(self.model())["Film B"], "p-col")           # l'attribution prime sur netflix_profiles

    def test_ecritures_apercu_et_annulation(self):
        from rewind import personnes
        pid = personnes.modifier(self.cfg, "personne", {"nom": "Invités"})["id"]
        mod = Model(self.cfg, "foyer")
        known = {e["uid"] for e in mod.partage}
        a = mod.apercu_regle({"source": "netflix", "personne": pid, "appareil": "samsung tv"})   # casse ignorée
        self.assertEqual((a["n"], a["changent"]), (3, 3))
        personnes.modifier(self.cfg, "regle", {"regle": {"source": "netflix", "personne": pid, "appareil": "Samsung TV"}}, known)
        self.assertEqual(sum(v == pid for v in self.qui(self.model()).values()), 3)
        with self.assertRaises(ValueError):
            personnes.modifier(self.cfg, "exception", {"uids": ["0" * 20], "personne": pid}, known)   # visionnage inconnu
        with self.assertRaises(ValueError):
            personnes.modifier(self.cfg, "regle", {"regle": {"source": "netflix", "personne": pid}}, known)  # aucun critère
        with self.assertRaises(ValueError):
            personnes.modifier(self.cfg, "supprimer_personne", {"id": "moi"})
        personnes.modifier(self.cfg, "annuler", {})
        self.assertEqual(set(self.qui(self.model()).values()), {"moi"})        # la règle est annulée, pas la personne
        personnes.modifier(self.cfg, "supprimer_personne", {"id": pid})
        self.assertEqual([p["id"] for p in personnes.charger(self.cfg)["personnes"]], ["moi"])

    def test_noms_de_profils_seulement_dans_qui_regarde(self):
        self.doc(profils={"netflix": {"Coloc": "p-col"}})
        mod = self.model()
        self.assertNotIn("Coloc\"", json.dumps([mod.meta(), mod.home(), mod.day("2024-03-06")], ensure_ascii=False).replace("\"Coloc\"}", ""))
        q = mod.qui_regarde()
        self.assertEqual({r["nom"] for r in q["profils"]["netflix"]}, {"Moi", "Coloc"})
        self.assertEqual([r["nom"] for r in q["appareils"]["spotify"]], ["Partenaire · sonos", "Mac"])

    def test_ecriture_refusee_hors_page_locale(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from rewind.server import make_handler
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.cfg))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/personnes/personne"
        try:
            def post(headers):
                req = urllib.request.Request(url, data=b'{"nom": "X"}', method="POST", headers=headers)
                try:
                    return urllib.request.urlopen(req).status
                except urllib.error.HTTPError as e:
                    return e.code
            self.assertEqual(post({}), 403)
            self.assertEqual(post({"X-Rewind": "1", "Origin": "https://exemple.invalid"}), 403)
            self.assertEqual(post({"X-Rewind": "1"}), 200)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_lecture_refusee_sous_un_autre_nom_d_hote(self):
        """« DNS rebinding » : une page tierce re-pointée vers 127.0.0.1 arrive avec son propre nom dans Host."""
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from rewind.server import make_handler
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.cfg))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        try:
            def get(path, host=None):
                req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Host": host} if host else {})
                try:
                    return urllib.request.urlopen(req).status
                except urllib.error.HTTPError as e:
                    return e.code
            for path in ("/api/meta", "/api/home", "/", "/app.js"):
                self.assertEqual(get(path), 200, path)
                self.assertEqual(get(path, f"exemple.invalid:{port}"), 403, path)
                self.assertEqual(get(path, "127.0.0.1.exemple.invalid"), 403, path)
            self.assertEqual(get("/api/meta", f"localhost:{port}"), 200)
            self.assertEqual(get("/api/meta", f"[::1]:{port}"), 200)
            self.assertEqual(get("/api/meta", "[::1]"), 200)
        finally:
            srv.shutdown()
            srv.server_close()


class TestRecherche(Base):
    """Recherche par titre ou artiste, fiche, liens depuis la vue Jour ; respecte la « Vue de »."""
    NF_HEAD = TestProfilsEtAppareils.NF_HEAD

    def setUp(self):
        super().setUp()
        rows = [("Moi", "2024-03-04 19:00:00", "Série A: Saison 1: Épisode 1"),
                ("Moi", "2024-03-05 20:00:00", "Série A: Saison 1: Épisode 2"),
                ("Moi", "2024-04-02 21:00:00", "Série A: Saison 2: Épisode 1"),
                ("Coloc", "2024-03-06 21:00:00", "Film Bêta")]
        with open(self.dir / "in" / "ViewingActivity.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(self.NF_HEAD)
            for prof, start, title in rows:
                w.writerow([prof, start, "00:45:00", "", title, "", "Samsung TV", "", "", "FR (France)"])
        data = [{"ts": f"2024-03-0{d}T{h:02d}:10:00Z", "ms_played": 120000, "master_metadata_track_name": t,
                 "master_metadata_album_artist_name": "Léa Écho", "spotify_track_uri": f"spotify:track:{d}{h}", "platform": "OS X"}
                for d, h, t in ((4, 10, "Aube"), (4, 11, "Aube"), (5, 12, "Crépuscule"))]
        (self.dir / "in" / "Streaming_History_Audio_2024_0.json").write_text(json.dumps(data), encoding="utf-8")
        self.imp()

    def first(self, r, typ):
        return next(g for g in r["groups"] if g["type"] == typ)["items"][0]

    def test_serie_regroupee_sans_accents_ni_casse(self):
        r = self.model().recherche().search("serie a")
        it = self.first(r, "serie")
        self.assertEqual((it["label"], it["count"], it["days"], it["minutes"]), ("Série A", 3, 3, 135))
        self.assertEqual((it["first"], it["last"]), ("2024-03-04", "2024-04-02"))

    def test_artiste_et_morceaux(self):
        rec = self.model().recherche()
        r = rec.search("LEA ech")
        art = self.first(r, "artiste")
        self.assertEqual((art["label"], art["count"], art["days"]), ("Léa Écho", 3, 2))
        self.assertEqual({i["label"] for i in next(g for g in r["groups"] if g["type"] == "morceau")["items"]}, {"Aube", "Crépuscule"})
        aube = self.first(rec.search("aube"), "morceau")
        self.assertEqual((aube["count"], aube["sub"]), (2, "Léa Écho"))
        self.assertEqual(rec.fiche(aube["id"])["related"][0]["id"], art["id"])     # du morceau à son artiste
        f = rec.fiche(art["id"])
        self.assertEqual(f["parts"]["items"][0], {"title": "Aube", "count": 2})

    def test_fiche_d_une_serie(self):
        rec = self.model().recherche()
        f = rec.fiche(self.first(rec.search("série"), "serie")["id"])
        self.assertEqual([m["ym"] for m in f["months"]], ["2024-03", "2024-04"])
        self.assertEqual([m["count"] for m in f["months"]], [2, 1])
        self.assertEqual(f["parts"]["items"], [
            {"title": "Saison 1", "count": 2, "episodes": 2, "list": [{"n": 1, "title": None, "count": 1}, {"n": 2, "title": None, "count": 1}]},
            {"title": "Saison 2", "count": 1, "episodes": 1, "list": [{"n": 1, "title": None, "count": 1}]}])
        self.assertEqual(f["by_day"][0]["date"], "2024-04-02")                       # du plus récent au plus ancien
        self.assertEqual(f["by_day"][0]["seasons"], [{"season": 2, "label": "Saison 2", "episodes": [{"n": 1, "title": None}]}])
        self.assertFalse(f["single_season"])
        self.assertEqual(f["first_item"]["title"], "Saison 1\u00a0· ép. 1")
        self.assertEqual(sum(f["weekdays"]), 3)
        self.assertIsNone(rec.fiche("inconnu"))

    def test_episodes_regroupes_par_saison(self):
        from rewind.recherche import episode_of
        self.assertEqual(episode_of("Lupin: Partie 2: Chapitre 6"), (2, "Partie 2", 6, None))
        self.assertEqual(episode_of("Dark: Saison 1: Secrets"), (1, "Saison 1", None, "Secrets"))
        self.assertEqual(episode_of("Stranger Things: Stranger Things 4: Le Club"), (4, "Saison 4", None, "Le Club"))
        self.assertIsNone(episode_of("Film Bêta"))
        rec = self.model().recherche()
        ev = [{"title": t} for t in ("X: Saison 1: Épisode 7", "X: Saison 1: Épisode 8", "X: Saison 2: Le retour",
                                     "X: Saison 1: Épisode 8", "X: Saison 2: Épisode 2")]
        self.assertEqual(rec._seasons(ev), [                                         # un épisode revu n'est listé qu'une fois
            {"season": 1, "label": "Saison 1", "episodes": [{"n": 7, "title": None}, {"n": 8, "title": None}]},
            {"season": 2, "label": "Saison 2", "episodes": [{"n": None, "title": "Le retour"}, {"n": 2, "title": None}]}])

    def test_requete_trop_courte_ou_vide(self):
        rec = self.model().recherche()
        for q in ("", "s", "  "):
            r = rec.search(q)
            self.assertTrue(r["highlights"], q)
            self.assertEqual(r["groups"][0]["type"], "serie")
        self.assertEqual(rec.search("introuvable")["total"], 0)

    def test_liens_depuis_la_vue_jour(self):
        mod = self.model()
        rec = mod.recherche()
        serie = self.first(rec.search("série a"), "serie")["id"]
        artiste = self.first(rec.search("léa"), "artiste")["id"]
        d = mod.day("2024-03-04")
        self.assertEqual([e["fiche"] for e in d["timed"] if e["source"] == "netflix"], [serie])
        items = [i for e in d["timed"] if e["source"] == "spotify" for i in e["items"]]
        self.assertTrue(items and all(i["fiche"] == artiste for i in items))

    def test_respecte_la_vue(self):
        (self.dir / "personnes.json").write_text(json.dumps({"personnes": [{"id": "moi", "nom": "Moi"}, {"id": "p-col", "nom": "Coloc"}],
                                                            "profils": {"netflix": {"Coloc": "p-col"}}, "regles": [], "exceptions": {}}), encoding="utf-8")
        from rewind import personnes
        self.assertEqual(self.model().recherche().search("film beta")["total"], 0)
        self.assertEqual(Model(self.cfg, personnes.FOYER).recherche().search("film beta")["total"], 1)

    def test_api(self):
        from rewind.server import route
        mod = self.model()
        r = route(mod, "/api/recherche", {"q": ["aube"]})
        self.assertEqual(r["total"], 1)
        f = route(mod, "/api/fiche", {"id": [r["groups"][0]["items"][0]["id"]]})
        self.assertEqual(f["label"], "Aube")
        self.assertIsNone(route(mod, "/api/fiche", {"id": ["x"]}))


class TestEnvironnement(unittest.TestCase):
    def test_fuseau_inconnu_ou_base_absente(self):
        from unittest import mock
        from rewind import util
        self.assertIsNone(util.tz_problem("Europe/Paris"))
        self.assertIn("Fuseau horaire inconnu", util.tz_problem("Europe/Nulle-Part"))
        with mock.patch.object(util, "ZoneInfo", side_effect=KeyError("pas de base")):   # Windows sans tzdata
            self.assertIn("pip install tzdata", util.tz_problem("Europe/Paris"))

    def test_commande_arretee_avec_un_message_si_le_fuseau_manque(self):
        from unittest import mock
        from rewind import util
        from rewind.__main__ import main
        with mock.patch.object(util, "ZoneInfo", side_effect=KeyError("pas de base")):
            with self.assertRaises(SystemExit) as e:
                main(["check"])
        self.assertIn("tzdata", str(e.exception))

    def test_sortie_cp1252_ne_plante_plus(self):
        import io
        import sys
        from unittest import mock
        from rewind import util
        raw = io.BytesIO()
        out = io.TextIOWrapper(raw, encoding="cp1252")
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out):
            util.utf8_output()
            print("couverture 2024 → 2025 · ok")
            out.flush()
        self.assertEqual(raw.getvalue().decode("utf-8").strip(), "couverture 2024 → 2025 · ok")


class TestLancement(unittest.TestCase):
    """`serve` : port choisi sans faire peur, Rewind déjà lancé réutilisé, navigateur ouvert seulement sur un bureau."""

    def test_port_par_defaut_libre(self):
        from rewind.server import choisir_port
        self.assertEqual(choisir_port(None, occupe=lambda p: False), (8765, False, None))

    def test_rewind_deja_lance_est_reutilise(self):
        from rewind.server import choisir_port
        port, deja, msg = choisir_port(None, occupe=lambda p: p == 8765, est_rewind=lambda p: True)
        self.assertEqual((port, deja), (8765, True))
        self.assertIn("déjà", msg)

    def test_port_pris_par_un_autre_programme(self):
        from rewind.server import choisir_port
        port, deja, msg = choisir_port(None, occupe=lambda p: p in (8765, 8766), est_rewind=lambda p: False)
        self.assertEqual((port, deja), (8767, False))
        self.assertIn("8767", msg)

    def test_port_demande_et_pris(self):
        from rewind.server import choisir_port
        with self.assertRaises(SystemExit) as e:
            choisir_port(8770, occupe=lambda p: True)
        self.assertIn("--port 8771", str(e.exception))
        self.assertEqual(choisir_port(8770, occupe=lambda p: False), (8770, False, None))

    def test_port_reellement_occupe(self):
        import socket
        from rewind.server import _occupe
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen()
        try:
            self.assertTrue(_occupe(s.getsockname()[1]))
        finally:
            s.close()

    def test_navigateur_seulement_sur_un_bureau(self):
        from unittest import mock
        from rewind import server
        with mock.patch.dict(os.environ, {"SSH_CONNECTION": "1 2 3 4"}, clear=True):
            self.assertFalse(server._peut_ouvrir_navigateur())
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(server.sys, "platform", "linux"):
            self.assertFalse(server._peut_ouvrir_navigateur())             # Linux sans écran : pas de navigateur texte
        with mock.patch.dict(os.environ, {"DISPLAY": ":0"}, clear=True), mock.patch.object(server.sys, "platform", "linux"):
            self.assertTrue(server._peut_ouvrir_navigateur())
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(server.sys, "platform", "win32"):
            self.assertTrue(server._peut_ouvrir_navigateur())

    def test_meta_reconnaissable(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = {"timezone": "Europe/Paris", "db": "data/t.db", "_root": d, "bank": {}, "netflix_profiles": []}
            self.assertEqual(Model(cfg).meta()["app"], "rewind")
