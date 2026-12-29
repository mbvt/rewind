#!/bin/sh
# Lanceur de Rewind pour Linux et macOS (Rewind.command appelle ce fichier).
# Il se place dans son dossier, trouve Python 3.9 ou plus, puis lance `python3 -m rewind serve`,
# qui ouvre la page dans le navigateur. Fermer la fenêtre arrête Rewind.
#
#   sh rewind.sh               lancer Rewind
#   sh rewind.sh --raccourci   (Linux) ajouter Rewind au menu des applications

cd "$(dirname "$0")" || exit 1
ICI=$(pwd)
SYSTEME=${REWIND_SYSTEME:-$(uname -s)}

pause() {
	# une fenêtre ouverte par un double-clic se refermerait aussitôt : on laisse le temps de lire
	if [ -t 0 ]; then
		printf '\nAppuie sur Entrée pour fermer cette fenêtre. '
		read -r _ || true
	fi
}

# Linux : lancé par un double-clic sans terminal (gestionnaire de fichiers), on se rouvre dans un terminal pour que
# la fenêtre existe et que la fermer arrête Rewind.
if [ "$SYSTEME" = Linux ] && [ ! -t 0 ] && [ ! -t 1 ] && [ -z "$REWIND_TERMINAL" ] \
	&& { [ -n "$DISPLAY" ] || [ -n "$WAYLAND_DISPLAY" ]; }; then
	export REWIND_TERMINAL=1
	for t in x-terminal-emulator gnome-terminal konsole xfce4-terminal mate-terminal lxterminal kitty alacritty xterm; do
		command -v "$t" >/dev/null 2>&1 || continue
		case $t in
			gnome-terminal) exec "$t" -- sh "$ICI/rewind.sh" "$@" ;;
			*) exec "$t" -e sh "$ICI/rewind.sh" "$@" ;;
		esac
	done
fi

if [ "$1" = --raccourci ]; then
	if [ "$SYSTEME" != Linux ]; then
		echo "Le raccourci du menu ne concerne que Linux. Sur Mac, double-clique sur Rewind.command."
		exit 1
	fi
	dossier=${XDG_DATA_HOME:-$HOME/.local/share}/applications
	mkdir -p "$dossier" || exit 1
	# chemin entre guillemets : le dossier de Rewind peut contenir des espaces
	cat > "$dossier/rewind.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Rewind
Comment=Ta frise personnelle, à partir de tes exports de données
Exec=sh "$ICI/rewind.sh"
Path=$ICI
Terminal=true
Categories=Utility;
EOF
	echo "Rewind est maintenant dans le menu des applications ($dossier/rewind.desktop)."
	echo "Si tu déplaces le dossier de Rewind, relance : sh rewind.sh --raccourci"
	exit 0
fi

if [ ! -f rewind/__main__.py ]; then
	echo "Le dossier de Rewind est incomplet : ce lanceur doit rester à côté du dossier « rewind »."
	echo "Si tu as ouvert le zip sans l'extraire, extrais-le d'abord, puis relance depuis le dossier extrait."
	pause
	exit 1
fi

# ---------------------------------------------------------------- trouver Python 3.9 ou plus
version_ok() {
	"$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1
}

PY=
TROP_VIEUX=
candidats="python3 python"
if [ "$SYSTEME" = Darwin ]; then
	# Python de python.org et de Homebrew, au cas où le PATH de la fenêtre ne les connaît pas
	candidats="python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 python"
fi
for c in $candidats; do
	chemin=$(command -v "$c" 2>/dev/null) || continue
	# Sur Mac, /usr/bin/python3 n'est qu'un raccourci tant que les outils de développement ne sont pas installés :
	# l'appeler ouvrirait une fenêtre d'installation. On le saute et on explique plus bas.
	if [ "$SYSTEME" = Darwin ] && [ "$chemin" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1; then
		continue
	fi
	if version_ok "$chemin"; then
		PY=$chemin
		break
	fi
	TROP_VIEUX=$("$chemin" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)
done

if [ -z "$PY" ]; then
	echo "Rewind a besoin de Python 3.9 ou plus récent."
	[ -n "$TROP_VIEUX" ] && echo "Python $TROP_VIEUX est installé, mais il est trop ancien."
	echo
	if [ "$SYSTEME" = Darwin ]; then
		echo "Pour l'installer :"
		echo "  1. Va sur https://www.python.org/downloads/ et clique sur « Download Python »."
		echo "  2. Ouvre le fichier téléchargé et suis l'installation."
		echo "  3. Double-clique de nouveau sur Rewind.command."
		echo
		echo "Autre solution : dans le Terminal, tape  xcode-select --install  (outils d'Apple, Python compris)."
	else
		echo "Pour l'installer, ouvre un terminal et tape la commande de ton système :"
		echo "  Ubuntu, Debian, Mint :  sudo apt install python3"
		echo "  Fedora :                sudo dnf install python3"
		echo "  Arch :                  sudo pacman -S python"
		echo "Puis relance Rewind."
	fi
	pause
	exit 1
fi

# ---------------------------------------------------------------- lancer Rewind
echo "Rewind démarre. La page va s'ouvrir dans ton navigateur."
echo
echo "  Laisse cette fenêtre ouverte : la fermer arrête Rewind."
echo

# Ctrl+C arrête Rewind, pas ce script : on peut encore lire le message de fin.
trap 'true' INT
"$PY" -m rewind serve
code=$?
trap - INT
if [ "$code" -ne 0 ] && [ "$code" -ne 130 ]; then
	echo
	echo "Rewind s'est arrêté sur une erreur (message ci-dessus)."
fi
pause
exit "$code"
