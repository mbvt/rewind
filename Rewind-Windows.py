#!/usr/bin/python3
# Lanceur de Rewind pour Windows : double-clic sur ce fichier, une fois Python installé.
# Python l'ouvre lui-même : Windows ne le bloque pas comme un .bat venu d'Internet.
# Il installe au besoin le paquet des fuseaux horaires (tzdata), puis lance
# « python -m rewind serve », qui ouvre la page dans le navigateur.
# Fermer la fenêtre arrête Rewind. Syntaxe gardée simple pour qu'un vieux Python affiche son message.
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
TEST_FUSEAUX = "from zoneinfo import ZoneInfo; ZoneInfo('Europe/Paris')"


def attendre(message="Appuie sur Entrée pour fermer cette fenêtre."):
    print()
    try:
        input(message)
    except (EOFError, KeyboardInterrupt):
        pass


def fuseaux_ok():
    # Dans un processus neuf : un tzdata tout juste installé n'est pas vu par celui-ci.
    return subprocess.call([sys.executable, "-c", TEST_FUSEAUX],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


def main():
    os.chdir(ICI)
    if os.name == "nt":
        os.system("title Rewind")

    if not os.path.isfile(os.path.join("rewind", "__main__.py")):
        print("Le dossier de Rewind est incomplet : ce lanceur doit rester à côté du dossier « rewind ».")
        print("Si tu as ouvert le zip sans l'extraire : clic droit sur le zip, « Extraire tout… »,")
        print("puis double-clique sur Rewind-Windows.py dans le dossier extrait.")
        return 1

    if sys.version_info < (3, 9):
        print("Python %d.%d est installé, mais il est trop ancien : Rewind a besoin de Python 3.9 ou plus récent."
              % sys.version_info[:2])
        print()
        print("Pour le mettre à jour : va sur https://www.python.org/downloads/, télécharge Python,")
        print("installe-le, puis double-clique de nouveau sur Rewind-Windows.py.")
        return 1

    if not fuseaux_ok():
        print("Windows n'a pas de base de fuseaux horaires, et Rewind en a besoin pour dater tes données.")
        print("Il faut ajouter une seule fois le paquet officiel « tzdata » (environ 1 Mo, téléchargé depuis pypi.org).")
        attendre("Appuie sur Entrée pour l'installer, ou ferme cette fenêtre pour annuler.")
        subprocess.call([sys.executable, "-m", "pip", "install", "--user", "--disable-pip-version-check", "tzdata"])
        if not fuseaux_ok():
            print()
            print("L'installation de tzdata n'a pas abouti (message ci-dessus).")
            print("Vérifie la connexion à Internet, puis relance Rewind-Windows.py.")
            return 1

    print()
    print("Rewind démarre. La page va s'ouvrir dans ton navigateur.")
    print()
    print("  Laisse cette fenêtre ouverte : la fermer arrête Rewind.")
    print()
    proc = subprocess.Popen([sys.executable, "-m", "rewind", "serve"])
    while True:
        try:
            code = proc.wait()
            break
        except KeyboardInterrupt:      # Ctrl+C : Rewind le reçoit aussi et s'arrête proprement
            continue
    if code not in (0, 130, -2, 0xC000013A):       # 0xC000013A : arrêt par Ctrl+C sous Windows
        print()
        print("Rewind s'est arrêté sur une erreur (message ci-dessus).")
        return code
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception as e:             # la fenêtre ne doit jamais se fermer sans laisser lire l'erreur
        print()
        print("Le lanceur s'est arrêté sur une erreur : %r" % (e,))
        code = 1
    attendre()
    sys.exit(code)
