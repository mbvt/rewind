@echo off
rem Lanceur de Rewind pour Windows : double-clic sur ce fichier.
rem Il trouve Python 3.9 ou plus, installe au besoin le paquet des fuseaux horaires (tzdata),
rem puis lance "python -m rewind serve", qui ouvre la page dans le navigateur.
rem Fermer la fenetre arrete Rewind.
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Rewind

if exist "rewind\__main__.py" goto :chercher_python
echo Le dossier de Rewind est incomplet : ce lanceur doit rester à côté du dossier « rewind ».
echo Si tu as ouvert le zip sans l'extraire : clic droit sur le zip, « Extraire tout… »,
echo puis double-clique sur Rewind.bat dans le dossier extrait.
goto :fin

:chercher_python
rem « py » est le lanceur installé avec Python (python.org) ; « python » vient du Microsoft Store ou du PATH.
set "PY=py -3"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
if not errorlevel 1 goto :fuseaux
set "PY=python"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
if not errorlevel 1 goto :fuseaux

echo Rewind a besoin de Python 3.9 ou plus récent, et il est introuvable sur cet ordinateur.
echo.
echo Pour l'installer :
echo   1. Va sur https://www.python.org/downloads/ et clique sur « Download Python ».
echo   2. Ouvre le fichier téléchargé et suis l'installation (« Install Now »).
echo   3. Double-clique de nouveau sur Rewind.bat.
echo.
echo Autre solution : installe « Python 3.13 » depuis le Microsoft Store.
goto :fin

:fuseaux
rem Windows n'a pas de base de fuseaux horaires : sans le paquet officiel tzdata, Rewind s'arrêterait.
%PY% -c "from zoneinfo import ZoneInfo; ZoneInfo('Europe/Paris')" >nul 2>&1
if not errorlevel 1 goto :lancer
echo Windows n'a pas de base de fuseaux horaires, et Rewind en a besoin pour dater tes données.
echo Il faut ajouter une seule fois le paquet officiel « tzdata » (environ 1 Mo, téléchargé depuis pypi.org).
echo.
echo Appuie sur une touche pour l'installer, ou ferme cette fenêtre pour annuler.
pause >nul
%PY% -m pip install --user --disable-pip-version-check tzdata
%PY% -c "from zoneinfo import ZoneInfo; ZoneInfo('Europe/Paris')" >nul 2>&1
if not errorlevel 1 goto :lancer
echo.
echo L'installation de tzdata n'a pas abouti (message ci-dessus).
echo Vérifie la connexion à Internet, puis relance Rewind.bat.
goto :fin

:lancer
echo.
echo Rewind démarre. La page va s'ouvrir dans ton navigateur.
echo.
echo   Laisse cette fenêtre ouverte : la fermer arrête Rewind.
echo.
%PY% -m rewind serve
if not errorlevel 1 goto :fin
echo.
echo Rewind s'est arrêté sur une erreur (message ci-dessus).

:fin
echo.
pause
endlocal
