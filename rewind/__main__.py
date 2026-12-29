from __future__ import annotations

import argparse
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rewind", description="Rewind : frise personnelle locale")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pa = sub.add_parser("ajouter", help="ranger les nouveaux exports déposés (A-importer/ ou racine des exports), puis importer")
    pa.add_argument("paths", nargs="*")
    pa.add_argument("--config")
    pi = sub.add_parser("import", help="importer les exports (dossiers de config + A-importer/)")
    pi.add_argument("paths", nargs="*", help="fichiers ou dossiers supplémentaires")
    pi.add_argument("--config")
    ps = sub.add_parser("serve", help="interface web locale (127.0.0.1 uniquement)")
    ps.add_argument("--port", type=int, help="port d'écoute (défaut : 8765, ou le suivant s'il est pris)")
    ps.add_argument("--sans-navigateur", dest="navigateur", action="store_false", help="ne pas ouvrir la page dans le navigateur")
    ps.add_argument("--config")
    pt = sub.add_parser("top10", help="Top 10 Netflix par pays : importer le classement public, puis rapprocher les visionnages en local")
    pt.add_argument("fichier", nargs="?", help="fichier all-weeks-countries.tsv déjà téléchargé")
    pt.add_argument("--telecharger", action="store_true",
                    help="télécharger le fichier public (simple requête GET : aucune donnée de visionnage n'est envoyée)")
    pt.add_argument("--pays", help="pays à importer, ex. FR,ES (défaut : config top10, sinon FR)")
    pt.add_argument("--config")
    pc = sub.add_parser("check", help="contrôle de confidentialité sur les réponses de l'API")
    pc.add_argument("--config")
    from .util import tz_problem, utf8_output
    utf8_output()
    a = ap.parse_args(argv)

    from .store import load_cfg, import_all
    cfg = load_cfg(a.config)
    pb = tz_problem(cfg["timezone"])
    if pb:
        sys.exit(pb)
    if a.cmd == "ajouter":
        from .ajouter import ajouter
        print("Rangement des nouveaux exports :")
        if not ajouter(cfg, a.paths or None):
            print("  (rien de nouveau à ranger)")
        print()
    if a.cmd in ("import", "ajouter"):
        for r in import_all(cfg, (a.paths or None) if a.cmd == "import" else None):
            print(" · ".join(f"{k}={v}" for k, v in r.items()))
        from pathlib import Path
        from .model import Model
        m = Model(cfg)
        print("\nCroisement des exports Bankin' (le plus récent fait foi sur sa période) :")
        for i in m.imports:
            if i["source"] == "bankin":
                r = m.bank_report.get(i["id"], {})
                print(f"  · {Path(i['path']).name} (exporté le {i.get('export_date')}) : "
                      + (", ".join(f"{k}={v}" for k, v in r.items()) or "aucun recouvrement"))
        if m.superseded:
            print("Événements remplacés par un export plus récent :", dict(m.superseded))
    elif a.cmd == "serve":
        from .server import serve
        serve(cfg, a.port, a.navigateur)
    elif a.cmd == "top10":
        sys.exit(top10_cmd(cfg, a))
    elif a.cmd == "check":
        from .server import privacy_check
        sys.exit(privacy_check(cfg))


def top10_cmd(cfg, a):
    """Import du classement public + rapprochement local. N'affiche que des nombres, jamais un titre vu."""
    from . import top10
    from .model import Model
    pays = top10.pays_choisis(cfg, a.pays)
    if a.telecharger:
        print(f"Téléchargement du classement public : {top10.URL}")
        print("  (requête GET simple : aucune donnée de visionnage n'est envoyée)")
    try:
        r = top10.mettre_a_jour(cfg, pays, fichier=a.fichier, telecharger=a.telecharger)
    except ValueError as e:
        print(f"Fichier refusé : {e}")
        return 1
    if r["fichier"] and a.telecharger:
        print(f"  → {r['fichier']}")
    if r["import"]:
        print(f"Import du classement ({', '.join(pays)}) :")
        for k, v in r["import"].items():
            print(f"  · {k} : {v}")
    if r["pays_maj"]:
        print(f"Pays des visionnages mis à jour depuis les exports Netflix complets : {r['pays_maj']} visionnage(s)")
    m = Model(cfg)
    if not m.top10.available:
        print("Aucun classement importé : python3 -m rewind top10 --telecharger --pays FR,ES")
        return 0
    tot = m.top10.overview()["totals"]
    print("\nRapprochement (chaque visionnage compte, pas chaque titre) :")
    print(f"  · dans le Top 10 : {tot['top']}   · hors Top 10 : {tot['hors']}   · à vérifier : {tot['a_verifier']}"
          f"   · semaine non couverte : {tot['non_couverte']}")
    if tot["pct"] is not None:
        print(f"  → {tot['pct']} % des {tot['verifiables']} visionnages vérifiables étaient dans le Top 10"
              f" ({tot['ecartes']} écartés faute de données ou de correspondance)")
    print("Détail, titres à vérifier et « vu avant son entrée » : onglet Top 10 de l'interface (python3 -m rewind serve).")
    return 0




if __name__ == "__main__":
    main()
