"""Lanceurs à double-cliquer (rewind.sh, Rewind.command, Rewind-Windows.py, Rewind.bat) et bouton « Essayer avec des données fictives ».
Le .bat ne peut pas tourner ici : il est vérifié par sa structure (étiquettes, commandes, fins de ligne)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rewind import server  # noqa: E402

SH = shutil.which("sh")
OUTILS = ["dirname", "uname", "mkdir", "cat"]          # ce dont rewind.sh a besoin en dehors de Python


@unittest.skipUnless(SH and os.name != "nt", "lanceur Linux et macOS")
class TestLanceurSh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        for o in OUTILS:
            os.symlink(shutil.which(o), self.bin / o)
        self.log = self.dir / "appel.txt"

    def tearDown(self):
        self.tmp.cleanup()

    def faux_python(self, nom="python3", version_ok=True, version="3.8"):
        """Un « python » qui répond au test de version et note la commande de lancement, sans rien lancer."""
        p = self.bin / nom
        p.write_text("#!/bin/sh\n"
                     'case "$*" in\n'
                     f'  *sys.exit*) exit {0 if version_ok else 1} ;;\n'
                     f'  *print*) echo {version} ;;\n'
                     '  *) echo "$(pwd)|$*" > "$LOG" ;;\n'
                     "esac\n")
        p.chmod(0o755)

    def lancer(self, *args, script=ROOT / "rewind.sh", systeme="Linux", **env):
        e = {"PATH": str(self.bin), "LOG": str(self.log), "HOME": str(self.dir), "REWIND_SYSTEME": systeme, **env}
        return subprocess.run([SH, str(script), *args], cwd=str(self.dir), env=e, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=30)

    def test_lance_rewind_serve_depuis_son_dossier(self):
        self.faux_python()
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log.read_text().strip(), f"{ROOT}|-m rewind serve")     # lancé d'ailleurs : cd dans son dossier
        self.assertIn("Laisse cette fenêtre ouverte : la fermer arrête Rewind.", r.stdout)

    def test_python_absent_linux(self):
        r = self.lancer()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Python 3.9 ou plus récent", r.stdout)
        self.assertIn("sudo apt install python3", r.stdout)
        self.assertFalse(self.log.exists())

    def test_python_absent_mac(self):
        r = self.lancer(systeme="Darwin")
        self.assertEqual(r.returncode, 1)
        self.assertIn("https://www.python.org/downloads/", r.stdout)
        self.assertIn("Rewind.command", r.stdout)
        self.assertNotIn("apt", r.stdout)

    def test_python_trop_ancien(self):
        self.faux_python(version_ok=False, version="3.8")
        r = self.lancer()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Python 3.8 est installé, mais il est trop ancien", r.stdout)

    def test_python_sans_3_dans_le_nom(self):
        self.faux_python(nom="python")
        self.assertEqual(self.lancer().returncode, 0)
        self.assertIn("-m rewind serve", self.log.read_text())

    def test_erreur_de_rewind_signalee(self):
        p = self.bin / "python3"
        p.write_text('#!/bin/sh\ncase "$*" in *sys.exit*) exit 0 ;; *) echo "boum" >&2; exit 3 ;; esac\n')
        p.chmod(0o755)
        r = self.lancer()
        self.assertEqual(r.returncode, 3)
        self.assertIn("s'est arrêté sur une erreur", r.stdout)

    def test_lanceur_seul_hors_du_dossier(self):
        """Lanceur sorti de son dossier (zip ouvert sans l'extraire) : message clair, pas d'erreur Python."""
        seul = self.dir / "seul"
        seul.mkdir()
        shutil.copy(ROOT / "rewind.sh", seul / "rewind.sh")
        self.faux_python()
        r = self.lancer(script=seul / "rewind.sh")
        self.assertEqual(r.returncode, 1)
        self.assertIn("extrais-le", r.stdout)
        self.assertFalse(self.log.exists())

    def test_raccourci_linux(self):
        apps = self.dir / "share"
        r = self.lancer("--raccourci", XDG_DATA_HOME=str(apps))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        d = (apps / "applications" / "rewind.desktop").read_text()
        self.assertIn(f'Exec=sh "{ROOT}/rewind.sh"', d)
        self.assertIn("Terminal=true", d)
        self.assertEqual(self.lancer("--raccourci", systeme="Darwin").returncode, 1)

    def test_rewind_command_appelle_rewind_sh(self):
        self.faux_python()
        r = self.lancer(script=ROOT / "Rewind.command", systeme="Darwin")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("-m rewind serve", self.log.read_text())


class TestLanceurWindows(unittest.TestCase):
    """Rewind.bat ne tourne pas ici : on vérifie ce qui le casserait sous Windows."""

    def setUp(self):
        self.raw = (ROOT / "Rewind.bat").read_bytes()
        self.txt = self.raw.decode("utf-8").replace("\r\n", "\n")

    def test_encodage_et_premiere_ligne(self):
        self.assertFalse(self.raw.startswith(b"\xef\xbb\xbf"))        # un BOM casserait « @echo off »
        avant = self.txt.split("chcp 65001")[0]
        self.assertTrue(avant.isascii())                              # rien d'accentué avant le passage en UTF-8
        self.assertTrue(self.txt.startswith("@echo off\n"))

    def test_fins_de_ligne_crlf_imposees(self):
        self.assertRegex((ROOT / ".gitattributes").read_text(), r"(?m)^\*\.bat\s+text eol=crlf$")

    def test_chaque_goto_a_son_etiquette(self):
        etiquettes = set(re.findall(r"(?m)^:(\w+)$", self.txt))
        for g in re.findall(r"goto :(\w+)", self.txt):
            self.assertIn(g, etiquettes)

    def test_python_puis_tzdata_puis_serve(self):
        t = self.txt
        self.assertIn('set "PY=py -3"', t)
        self.assertIn('set "PY=python"', t)
        self.assertIn("sys.version_info >= (3, 9)", t)
        self.assertLess(t.index("ZoneInfo('Europe/Paris')"), t.index("pip install"))   # tzdata seulement si absent
        self.assertLess(t.index("pause >nul"), t.index("pip install"))                 # après avoir prévenu
        self.assertIn("%PY% -m rewind serve", t)
        self.assertIn("Laisse cette fenêtre ouverte : la fermer arrête Rewind.", t)
        self.assertTrue(t.rstrip().endswith("endlocal") and "\npause\n" in t)       # la fenêtre attend avant de fermer
        self.assertIn("https://www.python.org/downloads/", t)

    def test_pas_de_caractere_special_hors_guillemets_dans_les_messages(self):
        for ligne in self.txt.splitlines():
            if ligne.startswith("echo "):
                self.assertFalse(re.search(r"[&|<>^%]", ligne), ligne)


class TestLanceurPython(unittest.TestCase):
    """Rewind-Windows.py, lancé par le vrai Python dans une copie du dossier où « rewind » est remplacé par un faux."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "Rewind"
        (self.dir / "rewind").mkdir(parents=True)
        shutil.copy(ROOT / "Rewind-Windows.py", self.dir)
        self.log = Path(self.tmp.name) / "appel.txt"

    def tearDown(self):
        self.tmp.cleanup()

    def faux_rewind(self, code=0):
        (self.dir / "rewind" / "__main__.py").write_text(
            "import os, sys\n"
            f"open({str(self.log)!r}, 'w').write(os.getcwd() + '|' + ' '.join(sys.argv[1:]))\n"
            f"sys.exit({code})\n")

    def lancer(self, **env):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "PIP"))}
        e.update(env)
        return subprocess.run([sys.executable, str(self.dir / "Rewind-Windows.py")], cwd=self.tmp.name, env=e,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60)

    def test_lance_rewind_serve_depuis_son_dossier(self):
        self.faux_rewind()
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log.read_text(), f"{self.dir}|serve")
        self.assertIn("Laisse cette fenêtre ouverte : la fermer arrête Rewind.", r.stdout)
        self.assertIn("Appuie sur Entrée pour fermer", r.stdout)           # la fenêtre attend avant de fermer

    def test_erreur_de_rewind_signalee(self):
        self.faux_rewind(code=2)
        r = self.lancer()
        self.assertEqual(r.returncode, 2)
        self.assertIn("arrêté sur une erreur", r.stdout)

    def test_lanceur_seul_hors_du_dossier(self):
        r = self.lancer()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Le dossier de Rewind est incomplet", r.stdout)
        self.assertFalse(self.log.exists())

    def test_tzdata_absent_et_installation_impossible(self):
        try:
            import tzdata  # noqa: F401
            self.skipTest("tzdata installé : les fuseaux ne peuvent pas manquer")
        except ImportError:
            pass
        self.faux_rewind()
        vide = Path(self.tmp.name) / "zoneinfo-vide"
        vide.mkdir()
        # Sans base de fuseaux et sans accès à un index : pip échoue tout de suite, sans rien installer.
        r = self.lancer(PYTHONTZPATH=str(vide), PIP_NO_INDEX="1", PIP_FIND_LINKS=str(vide),
                        PYTHONUSERBASE=str(Path(self.tmp.name) / "user"))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("tzdata", r.stdout)
        self.assertIn("n'a pas abouti", r.stdout)
        self.assertLess(r.stdout.index("Appuie sur Entrée pour l'installer"), r.stdout.index("n'a pas abouti"))
        self.assertFalse(self.log.exists())                                    # Rewind n'est pas lancé

    def test_syntaxe_lisible_par_un_vieux_python(self):
        src = (ROOT / "Rewind-Windows.py").read_text(encoding="utf-8")
        self.assertNotRegex(src, r"\bf[\"']")                                 # pas de f-string (3.6+)
        self.assertNotIn(":=", src)
        self.assertTrue(src.startswith("#!/usr/bin/python3\n"))               # le lanceur py choisit un Python 3


@unittest.skipUnless((ROOT / ".git").exists() and shutil.which("git"), "dépôt git")
class TestDroitsDansGit(unittest.TestCase):
    def test_lanceurs_executables(self):
        out = subprocess.run(["git", "ls-files", "-s", "rewind.sh", "Rewind.command"], cwd=ROOT,
                             capture_output=True, text=True).stdout
        modes = [ligne.split()[0] for ligne in out.splitlines()]
        self.assertEqual(modes, ["100755", "100755"], out)


# ------------------------------------------------------------------ bouton « Essayer avec des données fictives »
class FauxProc:
    def __init__(self):
        self.fini = None
        self.arrete = False

    def poll(self):
        return self.fini

    def terminate(self):
        self.arrete, self.fini = True, -15

    def wait(self, *a):
        return self.fini

    kill = terminate


class TestBoutonDemo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "demo").mkdir()
        (self.dir / "demo" / "generer.py").write_text("")
        (self.dir / "demo" / "config.json").write_text(json.dumps({"demo": True, "db": "demo/rewind-demo.db", "data_root": "demo/exports"}))
        self.cfg = {"timezone": "Europe/Paris", "db": "data/t.db", "_root": str(self.dir), "bank": {}, "netflix_profiles": []}
        self.appels, self.procs = [], []
        server.arreter_demo()

    def tearDown(self):
        server.arreter_demo()
        self.tmp.cleanup()

    def run_(self, args, **kw):
        self.appels.append(args[1:])
        if args[1:] == ["-m", "rewind", "import", "--config", "demo/config.json"]:
            (self.dir / "demo" / "rewind-demo.db").write_text("")
        return subprocess.CompletedProcess(args, 0)

    def popen(self, args, **kw):
        self.assertEqual(kw["cwd"], str(self.dir))
        self.serve_args = args[1:]
        p = FauxProc()
        self.procs.append(p)
        return p

    def lancer(self, port_actuel=8765, occupes=(8765,), **kw):
        return server.lancer_demo(self.cfg, port_actuel, run=kw.get("run", self.run_), popen=self.popen,
                                  occupe=lambda p: p in occupes, pret=kw.get("pret", lambda p: True))

    def test_disponible_hors_de_la_demo_seulement(self):
        self.assertTrue(server.demo_disponible(self.cfg))
        self.assertFalse(server.demo_disponible({**self.cfg, "demo": True}))
        self.assertFalse(server.demo_disponible({**self.cfg, "_root": str(self.dir / "ailleurs")}))
        real = json.loads((ROOT / "demo" / "config.json").read_text(encoding="utf-8"))
        self.assertTrue(real["demo"])                                    # la vraie démo se reconnaît
        self.assertNotEqual(real["db"], "data/rewind.db")                # et n'a pas la base de la personne

    def test_premier_clic_genere_importe_et_sert_a_part(self):
        r = self.lancer(port_actuel=8765, occupes=(8765, 8766))
        self.assertEqual(r, {"url": "http://127.0.0.1:8767"})
        self.assertEqual([a[0] if a[0] != "-m" else a[2] for a in self.appels], ["demo/generer.py", "import", "top10"])
        self.assertTrue(all("demo/config.json" in a for a in self.appels[1:]))
        self.assertEqual(self.serve_args, ["-m", "rewind", "serve", "--config", "demo/config.json", "--port", "8767", "--sans-navigateur"])

    def test_second_clic_reutilise_la_demo(self):
        self.lancer()
        self.appels.clear()
        self.assertEqual(self.lancer()["url"], "http://127.0.0.1:8766")
        self.assertEqual((self.appels, len(self.procs)), ([], 1))

    def test_demo_deja_preparee_pas_regeneree(self):
        (self.dir / "demo" / "rewind-demo.db").write_text("")
        self.lancer()
        self.assertEqual(self.appels, [])

    def test_ne_prend_jamais_le_port_du_rewind_courant(self):
        r = self.lancer(port_actuel=8766, occupes=())
        self.assertEqual(r["url"], "http://127.0.0.1:8767")

    def test_echec_de_preparation(self):
        def run(args, **kw):
            (self.dir / "demo" / "rewind-demo.db").write_text("")       # base à moitié faite
            return subprocess.CompletedProcess(args, 1 if "top10" in args else 0)
        with self.assertRaises(RuntimeError) as e:
            self.lancer(run=run)
        self.assertIn("Top 10", str(e.exception))
        self.assertFalse((self.dir / "demo" / "rewind-demo.db").exists())   # refaite au prochain essai
        self.assertEqual(self.procs, [])

    def test_demo_qui_ne_demarre_pas(self):
        def popen(args, **kw):
            p = FauxProc()
            p.fini = 1
            self.procs.append(p)
            return p
        (self.dir / "demo" / "rewind-demo.db").write_text("")
        with self.assertRaises(RuntimeError):
            server.lancer_demo(self.cfg, 8765, run=self.run_, popen=popen, occupe=lambda p: False, pret=lambda p: False)

    def test_arretee_avec_rewind(self):
        self.lancer()
        server.arreter_demo()
        self.assertTrue(self.procs[0].arrete)

    def http(self, cfg, path, headers=None, data=b"{}", method="POST"):
        from http.server import ThreadingHTTPServer
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(cfg))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", data=data if method == "POST" else None,
                                     method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read()), srv.server_address[1]
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read()), srv.server_address[1]
        finally:
            srv.shutdown()
            srv.server_close()

    def test_route_post_locale(self):
        with mock.patch.object(server, "lancer_demo", return_value={"url": "http://127.0.0.1:8799"}) as ld:
            self.assertEqual(self.http(self.cfg, "/api/demo")[0], 403)                      # sans l'en-tête de l'appli
            self.assertEqual(self.http(self.cfg, "/api/demo", {"X-Rewind": "1", "Origin": "http://evil.example"})[0], 403)
            self.assertFalse(ld.called)
            code, r, port = self.http(self.cfg, "/api/demo", {"X-Rewind": "1"})
        self.assertEqual((code, r), (200, {"url": "http://127.0.0.1:8799"}))
        self.assertEqual(ld.call_args[0][1], port)                                         # le port courant est exclu
        with mock.patch.object(server, "lancer_demo", side_effect=RuntimeError("La démo n'a pas pu démarrer.")):
            code, r, _ = self.http(self.cfg, "/api/demo", {"X-Rewind": "1"})
        self.assertEqual((code, r["error"]), (500, "La démo n'a pas pu démarrer."))

    def test_la_demo_refuse_les_vrais_exports(self):
        code, r, _ = self.http({**self.cfg, "demo": True}, "/api/upload?lot=ab&name=x.zip", {"X-Rewind": "1"})
        self.assertEqual(code, 403)
        self.assertIn("démo", r["error"])

    def test_meta_dit_si_c_est_la_demo(self):
        _, m, _ = self.http(self.cfg, "/api/meta", method="GET")
        self.assertEqual((m["demo"], m["demo_dispo"]), (False, True))
        _, m, _ = self.http({**self.cfg, "demo": True}, "/api/meta", method="GET")
        self.assertEqual((m["demo"], m["demo_dispo"]), (True, False))


if __name__ == "__main__":
    unittest.main()
