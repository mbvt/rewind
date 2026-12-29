#!/bin/sh
# Lanceur de Rewind pour Mac : double-clique sur ce fichier.
# La première fois, macOS bloque les fichiers téléchargés : voir « Démarrer » dans le README
# (clic droit › Ouvrir, ou Réglages Système › Confidentialité et sécurité › Ouvrir quand même).
cd "$(dirname "$0")" || exit 1
exec /bin/sh ./rewind.sh "$@"
