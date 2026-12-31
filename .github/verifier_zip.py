"""Vérifie le zip publié sur la page Releases : lanceurs exécutables, Rewind.bat en CRLF, aucune donnée personnelle.

    git archive --format=zip --prefix=Rewind/ -o Rewind.zip HEAD
    python3 .github/verifier_zip.py Rewind.zip
"""
import sys
import zipfile

PREFIXE = "Rewind/"
EXECUTABLES = ["Rewind.command", "rewind.sh"]
ATTENDUS = EXECUTABLES + ["Rewind.bat", "Rewind-Windows.py", "README.md", "AGENTS.md", "LICENSE", "rewind/__main__.py", "rewind/web/index.html", "rewind/web/i18n.js",
                          "demo/config.json", "demo/generer.py"]
# Données personnelles : rien de tout cela ne doit partir dans le zip
INTERDITS = ("data/", "exports/", "demo/exports/", "config.json", "abonnements.json", "personnes.json", "top10_alias.json",
             ".github/", ".gitattributes")
PERMIS = {"demo/config.json", "demo/top10_alias.json"}     # fichiers fictifs de la démo, versionnés


def verifier(chemin):
    erreurs = []
    with zipfile.ZipFile(chemin) as z:
        infos = {i.filename: i for i in z.infolist()}
        noms = {n[len(PREFIXE):] for n in infos if n.startswith(PREFIXE)}
        if len(noms) != len(infos):
            erreurs.append(f"tout doit être rangé dans le dossier {PREFIXE}")
        for n in ATTENDUS:
            if n not in noms:
                erreurs.append(f"absent : {n}")
        for n in EXECUTABLES:
            i = infos.get(PREFIXE + n)
            if i and not (i.external_attr >> 16) & 0o111:
                erreurs.append(f"pas exécutable : {n} (git update-index --chmod=+x {n})")
        if PREFIXE + "Rewind.bat" in infos:
            bat = z.read(PREFIXE + "Rewind.bat")
            if bat.count(b"\n") != bat.count(b"\r\n"):
                erreurs.append("Rewind.bat doit avoir des fins de ligne CRLF (voir .gitattributes)")
            if bat.startswith(b"\xef\xbb\xbf"):
                erreurs.append("Rewind.bat ne doit pas commencer par un BOM")
        for n in EXECUTABLES:
            if PREFIXE + n in infos and b"\r" in z.read(PREFIXE + n):
                erreurs.append(f"{n} doit avoir des fins de ligne LF")
        for n in noms:
            if n in PERMIS:
                continue
            if any(n == x or n.startswith(x) or n.endswith("/" + x) for x in INTERDITS) or n.endswith(".db"):
                erreurs.append(f"ne doit pas être dans le zip : {n}")
    return erreurs


if __name__ == "__main__":
    e = verifier(sys.argv[1])
    for x in e:
        print("·", x)
    print(f"{len(e)} problème(s)")
    sys.exit(1 if e else 0)
