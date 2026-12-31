"""Abonnements : périodes de facturation, grille par pays, rapprochement bancaire proposé, coût par contenu.
Données entièrement fictives, grille de test (pays « XT » et devise « XTS » réservés aux tests). Lancer :
python3 -m unittest discover -s tests -v"""
import csv
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rewind import abonnements as ab
from rewind.abonnements import Grille, calculer, candidats, consommation, contenu, tendance, valider
from rewind.server import privacy_check
from test_rewind import A, LOY, SAL, Base

T = lambda service, pays, formule, prix, du, **kw: {"service": service, "pays": pays, "devise": "XTS" if pays == "XT" else "EUR",
                                                   "type": "formule", "formule": formule, "options": [], "prix_mensuel": prix,
                                                   "du": du, "source": "https://exemple.test/tarif", "releve": "2026-01-01",
                                                   "statut": kw.pop("statut", "confirme"), **kw}
GRILLE = {
    "releve": "2026-01-01",
    "pays": {"FR": {"nom": "France", "devise": "EUR"}, "XT": {"nom": "Pays de test", "devise": "XTS"}},
    "services": {"netflix": {"nom": "Netflix", "source": "netflix", "niveau": "contenu", "libelles": ["NETFLIX"]},
                 "spotify": {"nom": "Spotify", "source": "spotify", "niveau": "heure", "libelles": ["SPOTIFY"]}},
    "options_noms": {"membre": "Membre supplémentaire"},
    "formules": [{"service": "netflix", "pays": "FR", "formule": "Essentiel", "fin": "2021-06-01"}],
    "tarifs": [
        T("netflix", "FR", "Standard", 10.0, "2020-01-01"),
        T("netflix", "FR", "Standard", 12.0, "2021-01-01", existants="2021-02-01"),
        T("netflix", "FR", "Standard", 15.0, "2022-01-01"),
        T("netflix", "FR", "Essentiel", 8.0, "2020-01-01"),
        {**T("netflix", "FR", "Standard", 4.0, "2021-01-01"), "type": "option", "formule": "Standard", "options": ["membre"]},
        T("netflix", "XT", "Standard", 20.0, "2020-01-01"),
        T("netflix", "XT", "Standard", 25.0, "2020-06-01"),
        T("spotify", "FR", "Premium Personnel", 11.0, "2020-01-01"),
    ],
}
G = Grille(GRILLE)


def decl(**kw):
    return valider({"service": "netflix", "formule": "Standard", "pays": "FR", "jour": 5, **kw}, G)


def montants(r):
    return [(p["du"], p["montant"], p["source"]) for p in r["periodes"]]


class TestPeriodes(unittest.TestCase):
    def test_hausse_de_prix_entre_deux_periodes(self):
        r = calculer(decl(debut="2020-11-05"), G, today="2021-04-30")
        self.assertEqual([p["montant"] for p in r["periodes"]], [10.0, 12.0])
        self.assertEqual(r["hausses"], [{"date": "2021-02-05", "avant": 10.0, "apres": 12.0, "devise": "EUR", "source": "grille", "pct": 20}])

    def test_abonne_existant_premier_prelevement_apres_la_date_existants(self):
        # nouvel abonné le 10/01/2021 : nouveau prix tout de suite ; abonné depuis 2020 : à partir du 01/02/2021
        nouveau = calculer(decl(debut="2021-01-10", jour=10), G, today="2021-03-31")
        ancien = calculer(decl(debut="2020-12-05"), G, today="2021-03-31")
        self.assertEqual(nouveau["cycles"][0]["montant"], 12.0)
        self.assertEqual([(c["echeance"], c["montant"]) for c in ancien["cycles"]],
                         [("2020-12-05", 10.0), ("2021-01-05", 10.0), ("2021-02-05", 12.0), ("2021-03-05", 12.0)])

    def test_periodes_sans_banque_depuis_la_seule_date_de_debut_deux_hausses(self):
        a = valider({"service": "netflix", "formule": "Standard", "debut": "2020-03-17"}, G)   # ni jour, ni banque
        r = calculer(a, G, today="2022-03-31")
        self.assertEqual(montants(r), [("2020-03-17", 10.0, "grille"), ("2021-02-17", 12.0, "grille"), ("2022-01-17", 15.0, "grille")])
        self.assertTrue(all(c["statut"] == "estime" for c in r["cycles"]))
        self.assertEqual(len(r["hausses"]), 2)
        self.assertEqual(r["cycles"][1]["echeance"], "2020-04-17")              # jour de prélèvement = jour du début

    def test_periode_estimee_depuis_la_grille_avec_formule_option_et_jour(self):
        r = calculer(decl(debut="2021-03-31", jour=31, options=["membre"]), G, today="2021-05-31")
        self.assertEqual([(c["echeance"], c["montant"]) for c in r["cycles"]],
                         [("2021-03-31", 16.0), ("2021-04-30", 16.0), ("2021-05-31", 16.0)])   # 30 avril : mois court

    def test_montant_corrige_prime_sur_la_grille(self):
        a = decl(debut="2020-11-05", periodes=[{"du": "2021-02-01", "au": "2021-02-28", "montant": "10,50"}])
        r = calculer(a, G, today="2021-04-30")
        self.assertEqual(montants(r), [("2020-11-05", 10.0, "grille"), ("2021-02-05", 10.5, "saisie"), ("2021-03-05", 12.0, "grille")])
        self.assertEqual(r["cycles"][3]["statut"], "confirme")

    def test_resiliation_arrete_la_generation(self):
        r = calculer(decl(debut="2020-01-05", fin="2020-04-01"), G, today="2022-01-01")
        self.assertEqual([c["echeance"] for c in r["cycles"]], ["2020-01-05", "2020-02-05", "2020-03-05"])
        self.assertEqual(r["cycles"][-1]["au"], "2020-03-31")

    def test_pause_et_changement_de_formule(self):
        a = decl(debut="2020-01-05", periodes=[{"du": "2020-03-01", "au": "2020-04-30", "pause": True},
                                               {"du": "2020-05-01", "formule": "Essentiel"}])
        r = calculer(a, G, today="2020-06-30")
        self.assertEqual([(c["echeance"], c["montant"], c["formule"]) for c in r["cycles"]],
                         [("2020-01-05", 10.0, "Standard"), ("2020-02-05", 10.0, "Standard"), ("2020-05-05", 8.0, "Essentiel"),
                          ("2020-06-05", 8.0, "Essentiel")])

    def test_formule_retiree_dernier_tarif_signale(self):
        r = calculer(decl(formule="Essentiel", debut="2021-04-05"), G, today="2021-07-31")
        self.assertEqual({c["montant"] for c in r["cycles"]}, {8.0})
        self.assertTrue(r["cycles"][-1]["a_verifier"])
        self.assertIn("formule retirée", r["cycles"][-1]["notes"][0])

    def test_saisie_invalide_refusee_avec_un_message_clair(self):
        for bad, msg in (({"debut": "2020-13-01"}, "date"), ({"debut": "2020-01-01", "fin": "2019-01-01"}, "fin"),
                         ({"debut": "2020-01-01", "moyen": "cheque"}, "moyen"), ({"debut": "2020-01-01", "service": "inconnu"}, "service")):
            with self.assertRaises(ValueError) as e:
                valider({"service": "netflix", **bad}, G)
            self.assertIn(msg, str(e.exception))


class TestRythmeEtReductions(unittest.TestCase):
    def grille(self):
        g = json.loads(json.dumps(GRILLE))
        g["tarifs"] += [{**T("spotify", "FR", "Annuel", 0, "2020-01-01"), "prix_annuel": 100.0},
                        {**T("spotify", "FR", "Annuel", 0, "2022-01-01"), "prix_annuel": 120.0},
                        T("spotify", "FR", "Offert avec un autre service", 0.0, "2020-01-01")]
        for x in g["tarifs"]:
            if "prix_annuel" in x:
                del x["prix_mensuel"]
        return Grille(g)

    def test_formule_annuelle_une_echeance_par_an_avec_hausse(self):
        r = calculer(valider({"service": "spotify", "formule": "Annuel", "debut": "2020-03-10"}, self.grille()), self.grille(), today="2023-06-30")
        self.assertEqual(r["rythme"], "annuel")
        self.assertEqual([(c["echeance"], c["au"], c["montant"]) for c in r["cycles"]],
                         [("2020-03-10", "2021-03-09", 100.0), ("2021-03-10", "2022-03-09", 100.0),
                          ("2022-03-10", "2023-03-09", 120.0), ("2023-03-10", "2024-03-09", 120.0)])
        self.assertEqual([(h["date"], h["avant"], h["apres"]) for h in r["hausses"]], [("2022-03-10", 100.0, 120.0)])

    def test_rythme_annuel_declare_avec_montant_saisi_et_resiliation(self):
        a = valider({"service": "autre", "nom": "Club fictif", "debut": "2021-02-28", "fin": "2023-02-28", "rythme": "annuel", "montant": "59,99"}, self.grille())
        r = calculer(a, self.grille(), today="2024-01-01")
        self.assertEqual([(c["echeance"], c["montant"], c["source"]) for c in r["cycles"]],
                         [("2021-02-28", 59.99, "saisie"), ("2022-02-28", 59.99, "saisie")])     # la résiliation arrête la 3e
        with self.assertRaises(ValueError):
            valider({"service": "autre", "debut": "2021-01-01", "rythme": "hebdo"}, self.grille())

    def test_periode_offerte_et_prix_reduit_gardent_les_echeances(self):
        a = valider({"service": "spotify", "formule": "Premium Personnel", "debut": "2021-01-05", "periodes": [
            {"du": "2021-02-01", "au": "2021-03-31", "montant": 0, "motif": "inclus avec un autre abonnement"},
            {"du": "2021-04-01", "au": "2021-04-30", "montant": "5,50", "motif": "promotion"}]}, self.grille())
        r = calculer(a, self.grille(), today="2021-05-31")
        self.assertEqual([(c["echeance"], c["montant"], c["statut"]) for c in r["cycles"]],
                         [("2021-01-05", 11.0, "estime"), ("2021-02-05", 0.0, "confirme"), ("2021-03-05", 0.0, "confirme"),
                          ("2021-04-05", 5.5, "confirme"), ("2021-05-05", 11.0, "estime")])       # offert ≠ pause : l'échéance existe
        self.assertEqual(r["cycles"][1]["notes"], ["inclus avec un autre abonnement"])
        self.assertEqual(ab.totaux(r["cycles"])["EUR"], {"estime": 22.0, "confirme": 5.5, "inconnu": 0})
        self.assertEqual([p["montant"] for p in r["periodes"]], [11.0, 0.0, 5.5, 11.0])

    def test_formule_offerte_de_la_grille_compte_zero_sans_etre_inconnue(self):
        r = calculer(valider({"service": "spotify", "formule": "Offert avec un autre service", "debut": "2021-01-05"}, self.grille()), self.grille(), today="2021-03-31")
        self.assertEqual({(c["montant"], c["statut"]) for c in r["cycles"]}, {(0.0, "estime")})


class TestPays(unittest.TestCase):
    def test_meme_abonnement_france_et_pays_de_test_donnent_des_montants_differents(self):
        fr = calculer(decl(debut="2020-01-05"), G, today="2022-02-28")
        xt = calculer(decl(debut="2020-01-05", pays="XT"), G, today="2022-02-28")
        self.assertEqual([(p["montant"], p["devise"]) for p in fr["periodes"]], [(10.0, "EUR"), (12.0, "EUR"), (15.0, "EUR")])
        self.assertEqual([(p["du"], p["montant"], p["devise"]) for p in xt["periodes"]],
                         [("2020-01-05", 20.0, "XTS"), ("2020-06-05", 25.0, "XTS")])

    def test_pays_sans_tarif_message_explicite_sans_emprunt(self):
        r = calculer(decl(debut="2020-01-05", pays="XQ"), G, today="2020-04-30")
        self.assertTrue(all(c["montant"] is None and c["statut"] == "inconnu" for c in r["cycles"]))
        self.assertEqual(len(r["messages"]), 1)
        self.assertIn("pas de tarif indicatif pour le pays", r["messages"][0])
        # formule inconnue dans ce pays : même règle, sans prendre le prix français
        r = calculer(decl(debut="2020-01-05", pays="XT", formule="Essentiel"), G, today="2020-02-28")
        self.assertIsNone(r["cycles"][0]["montant"])
        self.assertIn("pas de tarif indicatif pour la formule", r["messages"][0])

    def test_devises_differentes_jamais_additionnees(self):
        r1 = calculer(decl(debut="2020-01-05"), G, today="2020-02-28")
        r2 = calculer(decl(debut="2020-01-05", pays="XT"), G, today="2020-02-28")
        self.assertEqual(ab.totaux(r1["cycles"] + r2["cycles"]),
                         {"EUR": {"estime": 20.0, "confirme": 0.0, "inconnu": 0}, "XTS": {"estime": 40.0, "confirme": 0.0, "inconnu": 0}})


# ------------------------------------------------------------------ coût par contenu
def cyc(du, au, montant, statut="estime", devise="EUR"):
    return {"echeance": du, "du": du, "au": au, "montant": montant, "devise": devise, "statut": statut}


def mois_cycles(n, prix, start=(2023, 1)):
    """n échéances mensuelles le 1er du mois ; prix : fonction (indice) → montant."""
    out, (y, m) = [], start
    for i in range(n):
        nm = (y + (m == 12), m % 12 + 1)
        out.append(cyc(f"{y}-{m:02d}-01", f"{nm[0]}-{nm[1]:02d}-01" if False else f"{y}-{m:02d}-28", prix(i)))
        y, m = nm
    return out


class TestCoutParContenu(unittest.TestCase):
    COUV = [("2020-01-01", "2030-12-31")]

    def test_cout_par_visionnage_reparti_sur_une_periode(self):
        views = [{"date": "2023-01-03", "title": "Film Alpha", "duration_s": 7200}] + \
                [{"date": f"2023-01-1{i}", "title": f"Série Beta: Saison 1: Épisode {i}", "duration_s": 3600} for i in range(1, 4)]
        r = consommation([cyc("2023-01-01", "2023-01-31", 10.0)], views, self.COUV)
        self.assertEqual((r["n_views"], r["n_contenus"], r["par_visionnage"], r["par_contenu"], r["par_heure"]), (4, 2, 2.5, 5.0, 2.0))
        t = {x["label"]: x for x in r["chers"]}
        self.assertEqual((t["Film Alpha"]["cout"], t["Film Alpha"]["par_visionnage"]), (5.0, 5.0))
        self.assertEqual((t["Série Beta · Saison 1"]["cout"], t["Série Beta · Saison 1"]["views"]), (5.0, 3))
        self.assertAlmostEqual(t["Série Beta · Saison 1"]["par_visionnage"], 5 / 3, places=3)

    def test_une_serie_sur_plusieurs_mois_compte_une_fois_par_mois(self):
        self.assertEqual(contenu("Série Beta: Saison 2: Épisode 4")[0], contenu("Série Beta: Saison 2: Épisode 9")[0])
        self.assertNotEqual(contenu("Série Beta: Saison 1: Épisode 1")[0], contenu("Série Beta: Saison 2: Épisode 1")[0])
        cycles = [cyc("2023-01-01", "2023-01-31", 10.0), cyc("2023-02-01", "2023-02-28", 10.0)]
        views = [{"date": f"2023-01-{d:02d}", "title": f"Série Beta: Saison 1: Épisode {d}"} for d in (2, 9, 16)] + \
                [{"date": "2023-02-02", "title": "Série Beta: Saison 1: Épisode 4"}, {"date": "2023-02-20", "title": "Film Alpha"}]
        r = consommation(cycles, views, self.COUV)
        self.assertEqual([(m["ym"], m["contenus"], m["par_contenu"]) for m in r["mois"]], [("2023-01", 1, 10.0), ("2023-02", 2, 5.0)])
        s = next(x for x in r["chers"] if x["label"].startswith("Série Beta"))
        self.assertEqual((s["cout"], s["n_mois"], s["views"]), (15.0, 2, 4))      # une part entière en janvier, une demi en février
        self.assertEqual(r["n_contenus"], 2)

    def test_mois_paye_sans_visionnage_a_part_hors_courbe_dans_le_total(self):
        cycles = [cyc("2023-01-01", "2023-01-31", 10.0), cyc("2023-02-01", "2023-02-28", 10.0), cyc("2023-03-01", "2023-03-31", 10.0)]
        views = [{"date": "2023-01-05", "title": "Film Alpha"}, {"date": "2023-03-05", "title": "Film Gamma"}]
        r = consommation(cycles, views, self.COUV)
        self.assertEqual((r["n_vides"], r["paye_vides"], r["total"]), (1, 10.0, 30.0))
        self.assertEqual([m["ym"] for m in r["mois"]], ["2023-01", "2023-03"])
        self.assertEqual(r["par_contenu"], 15.0)                                   # 30 € payés ÷ 2 contenus

    def test_visionnage_hors_periode_connue_cout_inconnu_jamais_zero(self):
        cycles = [cyc("2023-02-01", "2023-02-28", 10.0), cyc("2023-03-01", "2023-03-31", None)]
        views = [{"date": "2023-01-15", "title": "A"}, {"date": "2023-02-10", "title": "B"}, {"date": "2023-03-10", "title": "C"}]
        r = consommation(cycles, views, self.COUV)
        self.assertEqual(r["inconnu"], [{"ym": "2023-01", "views": 1}, {"ym": "2023-03", "views": 1}])
        self.assertEqual((r["n_views"], r["total"]), (1, 10.0))

    def test_hors_couverture_de_l_export_ni_vide_ni_compte(self):
        cycles = [cyc("2022-12-01", "2022-12-31", 10.0), cyc("2023-01-01", "2023-01-31", 10.0)]
        r = consommation(cycles, [{"date": "2023-01-05", "title": "A"}], [("2023-01-01", "2023-06-30")])
        self.assertEqual((r["hors_couverture"], r["n_vides"], r["total"]), (1, 0, 10.0))


class TestTendance(unittest.TestCase):
    def test_hausse_de_prix_a_consommation_constante_attribuee_au_prix(self):
        mois = [{"ym": f"{2022 + i // 12}-{i % 12 + 1:02d}", "paye": 10.0 if i < 12 else 12.0, "contenus": 4} for i in range(24)]
        t = tendance(mois)
        self.assertEqual((t["kind"], t["variation"], t["effet_tarif"], t["effet_conso"]), ("hausse", 20.0, 20.0, 0.0))
        self.assertIn("sur un an", t["text"])

    def test_consommation_qui_double_a_prix_constant_coute_moitie_attribue_a_la_conso(self):
        mois = [{"ym": f"{2022 + i // 12}-{i % 12 + 1:02d}", "paye": 10.0, "contenus": 4 if i < 12 else 8} for i in range(24)]
        t = tendance(mois)
        self.assertEqual((t["kind"], t["variation"], t["effet_tarif"], t["effet_conso"]), ("baisse", -50.0, 0.0, -50.0))

    def test_les_deux_effets_s_additionnent(self):
        mois = [{"ym": f"{2022 + i // 12}-{i % 12 + 1:02d}", "paye": 10.0 if i < 12 else 12.0, "contenus": 5 if i < 12 else 4} for i in range(24)]
        t = tendance(mois)
        self.assertAlmostEqual(t["effet_tarif"] + t["effet_conso"], t["variation"], places=0)
        self.assertEqual(t["variation"], 50.0)                                     # 2 € → 3 € par contenu
        self.assertGreater(t["effet_tarif"], 0)
        self.assertGreater(t["effet_conso"], 0)

    def test_historique_court_fenetres_egales_ou_rien(self):
        self.assertEqual(tendance([{"ym": "2023-01", "paye": 10, "contenus": 1}])["kind"], "court")
        t = tendance([{"ym": f"2023-{m:02d}", "paye": 10.0, "contenus": 2} for m in range(1, 9)])
        self.assertEqual(t["kind"], "stable")
        self.assertIn("4 derniers mois", t["text"])


# ------------------------------------------------------------------ banque (bonus) et confidentialité, via le modèle
NF = ("NETFLIX", "Abonnements", "Abonnements - Autres")
PP = ("PAYPAL EUROPE S.A.R.L.", "Abonnements", "Abonnements - Autres")


class TestBanqueEtConfidentialite(Base):
    def setUp(self):
        super().setUp()
        (self.dir / "grille.json").write_text(json.dumps(GRILLE), encoding="utf-8")
        self.cfg["abonnements"] = {"grille": "grille.json", "afficher_montants": False}

    def write_abos(self, abos, rapp=()):
        (self.dir / "abonnements.json").write_text(json.dumps({"abonnements": abos, "rapprochements": list(rapp)}), encoding="utf-8")

    def ops(self, extra):
        rows = []
        for ym in ("2021-01", "2021-02", "2021-03"):
            rows += [(f"{ym}-01", "Employeur", A, 2000.0, SAL), (f"{ym}-02", "Propriétaire", A, -800.0, LOY),
                     (f"{ym}-28", "Dépôt Test", A, 1.0, ("Entrées d'argent", "Dépôt d'argent"))]
        self.bank("export_banks_2021-01-01_2021-03-31.csv", rows + list(extra))
        self.imp()

    def abos(self, model=None):
        return ab.Abonnements(self.cfg, model or self.model(), today="2021-03-31")

    def test_prelevement_paypal_retrouve_par_le_montant_sans_le_nom_du_service(self):
        self.ops([("2021-02-06", PP[0], A, -11.0, PP[1:]), ("2021-02-06", "BOULANGERIE", A, -11.0, ("Alimentation & Restau.", "Boulangerie"))])
        self.write_abos([{"id": "sp", "service": "spotify", "formule": "Premium Personnel", "debut": "2021-01-05", "jour": 5, "moyen": "paypal"}])
        o = (a := self.abos()).overview()
        c = candidats(a.decl[0], a.calcul()["sp"]["cycles"], a.m.ops, a.grille, a.regl, [])
        self.assertEqual([(x["echeance"], x["libelle"], x["ambigu"]) for x in c], [("2021-02-05", PP[0], False)])
        self.assertIn("passe par un intermédiaire (PAYPAL)", c[0]["raisons"])
        self.assertEqual(o["n_candidats"], 1)
        self.assertNotIn("banque", {cc["source"] for cc in a.calcul()["sp"]["cycles"]})     # jamais validé seul

    def test_candidat_ambigu_deux_operations_jamais_valide(self):
        self.ops([("2021-02-05", PP[0], A, -11.0, PP[1:]), ("2021-02-07", PP[0], A, -11.0, ("Achats & Shopping", "Vêtements/Chaussures"))])
        self.write_abos([{"id": "sp", "service": "spotify", "formule": "Premium Personnel", "debut": "2021-01-05", "jour": 5, "moyen": "paypal"}])
        a = self.abos()
        c = candidats(a.decl[0], a.calcul()["sp"]["cycles"], a.m.ops, a.grille, a.regl, [])
        self.assertEqual(len(c), 2)
        self.assertTrue(all(x["ambigu"] for x in c))
        self.assertEqual(a.calcul()["sp"]["cycles"][1]["statut"], "estime")

    def test_chercher_autour_d_une_date_puis_reperer_les_autres(self):
        self.cfg["abonnements"]["afficher_montants"] = True
        self.ops([("2021-01-07", "CB MUSIQUE SARL 0107", A, -11.0, PP[1:]), ("2021-02-08", "CB MUSIQUE SARL 0208", A, -11.0, PP[1:]),
                  ("2021-03-07", "CB MUSIQUE SARL 0307", A, -11.0, PP[1:]),
                  ("2021-02-09", "BOULANGERIE", A, -4.0, ("Alimentation & Restau.", "Boulangerie"))])
        self.write_abos([{"id": "sp", "service": "spotify", "formule": "Premium Personnel", "debut": "2021-01-05", "jour": 5, "moyen": "carte"}])
        a = self.abos()
        self.assertEqual(a.overview()["n_candidats"], 0)                      # libellé inconnu de la grille : rien de proposé
        f = a.chercher({"abonnement": "sp", "date": "2021-02-05", "jours": 5})
        libs = [x["libelle"] for x in f["operations"]]
        self.assertIn("CB MUSIQUE SARL 0208", libs)
        self.assertIn("BOULANGERIE", libs)                                    # tout ce qui sort, pas seulement le service
        self.assertNotIn("Dépôt Test", libs)                                  # jamais une entrée d'argent
        self.assertNotIn("CB MUSIQUE SARL 0307", libs)                        # hors de la fenêtre
        ref = next(x for x in f["operations"] if x["libelle"] == "CB MUSIQUE SARL 0208")
        self.assertEqual(ref["echeance"], "2021-02-05")
        s = a.chercher({"abonnement": "sp", "operation": ref["operation"]})
        self.assertEqual(sorted((x["echeance"], x["libelle"]) for x in s["operations"]),
                         [("2021-01-05", "CB MUSIQUE SARL 0107"), ("2021-03-05", "CB MUSIQUE SARL 0307")])
        self.assertNotIn("banque", {c["source"] for c in a.calcul()["sp"]["cycles"]})     # repérer n'est pas confirmer
        self.cfg["abonnements"]["afficher_montants"] = False
        with self.assertRaises(ValueError):                                   # montants masqués : aucune opération ne sort
            self.abos().chercher({"abonnement": "sp", "date": "2021-02-05"})

    def test_confirmation_puis_rejet_gardes(self):
        self.ops([("2021-02-06", "PRLV NETFLIX.COM", A, -12.5, NF[1:]), ("2021-03-06", "PRLV NETFLIX.COM", A, -12.0, NF[1:]),
                  ("2021-03-05", "VIR INTERNE NETFLIX", A, -12.0, ("Retraits, Chq. et Vir.", "Virements internes"))])
        self.write_abos([{"id": "nf", "service": "netflix", "formule": "Standard", "debut": "2020-12-05", "jour": 5}])
        m = self.model()
        c = ab.Abonnements(self.cfg, m, today="2021-03-31").overview()["n_candidats"]
        a = ab.Abonnements(self.cfg, m, today="2021-03-31")
        cs = candidats(a.decl[0], a.calcul()["nf"]["cycles"], m.ops, a.grille, a.regl, [])
        self.assertEqual(c, 2)                                                        # le virement interne n'est jamais proposé
        feb = next(x for x in cs if x["echeance"] == "2021-02-05")
        self.assertIn("montant différent", " ".join(feb["raisons"]))                  # libellé du service, autre montant
        ab.decider(self.cfg, m, {"abonnement": "nf", "echeance": "2021-02-05", "operation": feb["operation"], "decision": "confirme"})
        mar = next(x for x in cs if x["echeance"] == "2021-03-05")
        ab.decider(self.cfg, m, {"abonnement": "nf", "echeance": "2021-03-05", "operation": mar["operation"], "decision": "rejete"})
        a = ab.Abonnements(self.cfg, m, today="2021-03-31")
        cy = {x["echeance"]: x for x in a.calcul()["nf"]["cycles"]}
        self.assertEqual((cy["2021-02-05"]["montant"], cy["2021-02-05"]["source"]), (12.5, "banque"))
        self.assertEqual(cy["2021-03-05"]["source"], "grille")
        self.assertEqual(a.overview()["n_candidats"], 0)

    def test_aucun_montant_quand_le_reglage_est_desactive(self):
        self.ops([("2021-02-06", PP[0], A, -11.0, PP[1:])])
        self.write_abos([{"id": "sp", "service": "spotify", "formule": "Premium Personnel", "debut": "2021-01-05", "jour": 5, "moyen": "paypal"}])
        m = self.model()
        blob = json.dumps(m.abonnements().overview(), ensure_ascii=False)
        for forbidden in ('"montant"', "11.0", "€", '"candidats"', '"total"'):
            self.assertNotIn(forbidden, blob)
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(privacy_check(self.cfg), 0)
        self.assertIn("inactif", out.getvalue())

    def test_montants_seulement_dans_la_vue_abonnements_quand_le_reglage_est_actif(self):
        self.cfg["abonnements"]["afficher_montants"] = True
        self.ops([("2021-02-06", PP[0], A, -11.0, PP[1:])])
        self.write_abos([{"id": "sp", "service": "spotify", "formule": "Premium Personnel", "debut": "2021-01-05", "jour": 5, "moyen": "paypal"}])
        m = self.model()
        self.assertIn('"montant": 11.0', json.dumps(m.abonnements().overview(), ensure_ascii=False))
        meta = {k: v for k, v in m.meta().items() if k != "version"}       # « 0.11.0 » n'est pas un montant
        others = json.dumps([meta, m.home(), m.usage.overview()] + [m.day(d) for d in m.ops_by_date], ensure_ascii=False)
        self.assertNotIn("11.0", others)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(privacy_check(self.cfg), 0)
        # une fuite hors de la vue serait détectée : montant d'abonnement sous une clé ordinaire de la méta
        orig = m.meta
        from rewind import server
        bad = []
        server._walk({"note": 11.0}, "meta", m.abonnements().montants_connus(), bad, "meta")
        self.assertTrue(bad)
        server._walk({"candidats": [{"x": 11.0}], "n_candidats": 11.0}, "abonnements", {11.0}, bad2 := [], "abo", allow=server.ABO_MONEY_OK)
        self.assertEqual(len(bad2), 1)                                                # seule la clé hors liste est signalée

    def test_vue_utilisable_sans_aucun_export(self):
        self.cfg["abonnements"]["afficher_montants"] = True
        self.write_abos([{"id": "nf", "service": "netflix", "formule": "Standard", "debut": "2020-03-17"}])
        o = ab.Abonnements(self.cfg, self.model(), today="2022-03-31").overview()
        self.assertFalse(o["banque"])
        self.assertEqual([p["montant"] for p in o["abonnements"][0]["periodes"]], [10.0, 12.0, 15.0])
        self.assertEqual(o["total"]["EUR"]["confirme"], 0.0)

    def test_enregistrer_puis_modifier_sans_perdre_les_montants_masques(self):
        self.write_abos([])
        r = ab.enregistrer(self.cfg, {"service": "netflix", "formule": "Standard", "debut": "2020-01-05",
                                      "periodes": [{"du": "2020-02-01", "montant": 9}]}, G)
        ab.enregistrer(self.cfg, {"id": r["id"], "service": "netflix", "formule": "Standard", "debut": "2020-01-06"}, G)
        saved = json.loads((self.dir / "abonnements.json").read_text(encoding="utf-8"))["abonnements"]
        self.assertEqual((len(saved), saved[0]["debut"], saved[0]["periodes"][0]["montant"]), (1, "2020-01-06", 9.0))


if __name__ == "__main__":
    unittest.main()


class TestQuiPaie(Base):
    """Un abonnement payé par une personne, ou partagé par le foyer : le coût par contenu de chaque vue suit sa part."""

    write_abos = TestBanqueEtConfidentialite.write_abos
    ops = TestBanqueEtConfidentialite.ops

    def setUp(self):
        super().setUp()
        (self.dir / "grille.json").write_text(json.dumps(GRILLE), encoding="utf-8")
        self.cfg["abonnements"] = {"grille": "grille.json", "afficher_montants": False}
        with open(self.dir / "in" / "ViewingActivity.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Profile Name", "Start Time", "Duration", "Attributes", "Title", "Supplemental Video Type", "Device Type", "Bookmark", "Latest Bookmark", "Country"])
            for i in range(1, 25):
                prof = "Moi" if i % 2 else "Coloc"
                w.writerow([prof, f"2021-0{1 + i % 3}-{i:02d} 20:00:00", "00:45:00", "", f"Film {prof} {i}", "", "TV", "", "", "FR (France)"])
        (self.dir / "personnes.json").write_text(json.dumps({"personnes": [{"id": "moi", "nom": "Moi"}, {"id": "p-col", "nom": "Coloc"}],
                                                             "profils": {"netflix": {"Coloc": "p-col"}}}), encoding="utf-8")
        self.ops([])
        self.cfg["abonnements"]["afficher_montants"] = True

    def total(self, vue, **qui):
        from rewind.model import Model
        self.write_abos([{"id": "nf", "service": "netflix", "formule": "Standard", "debut": "2021-01-01", "jour": 1, **qui}])
        return ab.Abonnements(self.cfg, Model(self.cfg, vue), today="2021-03-31").overview()["contenus"]["netflix"]

    def test_payeur_unique_ou_foyer(self):
        foyer = self.total("foyer")
        moi = self.total("moi")                                                  # par défaut : « Moi » paie tout
        self.assertEqual(moi["total"], foyer["total"])
        col = self.total("p-col", qui_paie="foyer")
        self.assertEqual(moi["n_views"] + col["n_views"], foyer["n_views"])    # chacun ses visionnages
        self.assertTrue(0 < moi["n_views"] < foyer["n_views"])
        autre = self.total("moi", qui_paie="p-col")
        self.assertEqual(autre["part"], 0)
        self.assertIn("Coloc", autre["paye_par"])
        self.assertNotIn("total", autre)
        part = self.total("moi", qui_paie="foyer")
        self.assertEqual(part["part"], 0.5)
        self.assertAlmostEqual(part["total"], foyer["total"] / 2, places=2)
        self.assertAlmostEqual(self.total("p-col", qui_paie="foyer")["total"], foyer["total"] / 2, places=2)
        o = ab.Abonnements(self.cfg, __import__("rewind.model", fromlist=["Model"]).Model(self.cfg), today="2021-03-31").overview()
        self.assertEqual((o["abonnements"][0]["qui_paie"], o["abonnements"][0]["part_vue"]), ("foyer", 0.5))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(privacy_check(self.cfg), 0)


class TestLangueAbonnements(Base):
    def test_api_en_preserve_plan_identifiants_notes_et_confidentialite(self):
        from rewind.i18n import localize
        self.cfg["abonnements"] = {"afficher_montants": True}
        raw = {"service": "spotify", "formule": "Premium Personnel", "debut": "2021-01-01",
               "pays": "FR", "nom": "Mon abonnement (nom choisi)",
               "periodes": [{"du": "2021-02-01", "au": "2021-02-28", "montant": 9.5, "motif": "Note personnelle"}]}
        a = valider(raw, G)
        ab.save_user(self.cfg, {"abonnements": [a], "rapprochements": []})
        with localize("fr"):
            fr = ab.Abonnements(self.cfg, today="2021-03-31", grille=G).overview()
        with localize("en"):
            en = ab.Abonnements(self.cfg, today="2021-03-31", grille=G).overview()
            with self.assertRaisesRegex(ValueError, "unknown service"):
                valider({"service": "inconnu"}, G)
        self.assertEqual(fr["abonnements"][0]["id"], en["abonnements"][0]["id"])
        self.assertEqual(fr["abonnements"][0]["nom"], en["abonnements"][0]["nom"])
        self.assertEqual(en["abonnements"][0]["formule"], "Premium Personnel")
        self.assertEqual(en["abonnements"][0]["formule_label"], "Premium Individual")
        self.assertEqual(fr["abonnements"][0]["totaux"], en["abonnements"][0]["totaux"])
        self.assertIn("Note personnelle", en["abonnements"][0]["periodes"][1]["notes"])
        self.assertEqual(en["catalogue"]["moyens"]["carte"], "Card or direct debit")
        self.cfg["abonnements"]["afficher_montants"] = False
        with localize("en"):
            hidden = ab.Abonnements(self.cfg, today="2021-03-31", grille=G).overview()
        self.assertNotIn("totaux", hidden["abonnements"][0])
        self.assertNotIn("montant", hidden["abonnements"][0]["periodes"][0])

    def test_tendance_et_messages_en(self):
        from rewind.i18n import localize
        data = [{"ym": f"2025-{m:02d}", "paye": 10 if m <= 3 else 20, "contenus": 5} for m in range(1,7)]
        with localize("en"):
            result = tendance(data)
            self.assertTrue(result["text"].startswith("Up "))
            no_price = calculer(decl(debut="2019-01-05"), G, today="2019-01-31")
            self.assertIn("no reference price", no_price["messages"][0])
