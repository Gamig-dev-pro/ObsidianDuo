@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title Obsidian Duo

pushd "%~dp0" || goto introuvable
if not exist "install.ps1" goto introuvable

echo.
echo   Obsidian Duo
echo   Installation des curseurs
echo.
echo   Deux petites questions et c'est parti.
echo   Appuyez simplement sur Entrée pour garder le choix proposé.
echo.
echo.
echo   Voulez-vous des curseurs animés ?
echo.
echo      1  Complet   les 17 curseurs sont animés
echo      2  Sobre     seul le chargement est animé
echo      3  Éco       tous les curseurs sont fixes
echo.

:question_mode
set "CHOIX=1"
set /p "CHOIX=> Votre choix [1] : "
setlocal EnableDelayedExpansion
set "R="
if "!CHOIX!"=="1" set "R=complet"
if "!CHOIX!"=="2" set "R=sobre"
if "!CHOIX!"=="3" set "R=eco"
endlocal & set "MODE=%R%"
if defined MODE goto couleur
echo   Tapez 1, 2 ou 3, puis Entrée.
goto question_mode

:couleur
echo.
echo.
echo   Quelle couleur préférez-vous ?
echo.
echo      1  Rouge
echo      2  Cyan
echo      3  Violet
echo      4  Blanc
echo.

:question_couleur
set "CHOIX=1"
set /p "CHOIX=> Votre choix [1] : "
setlocal EnableDelayedExpansion
set "R="
if "!CHOIX!"=="1" set "R=rouge"
if "!CHOIX!"=="2" set "R=cyan"
if "!CHOIX!"=="3" set "R=violet"
if "!CHOIX!"=="4" set "R=blanc"
endlocal & set "COULEUR=%R%"
if defined COULEUR goto installer
echo   Tapez un chiffre de 1 à 4, puis Entrée.
goto question_couleur

:installer
echo.
echo.
echo   Installation en cours : mode %MODE%, couleur %COULEUR%...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Couleur %COULEUR% -Mode %MODE% || goto echec
echo.
echo   C'est terminé. Profitez bien de vos nouveaux curseurs !
set "CODE=0"
goto fin

:introuvable
echo.
echo   Impossible de trouver le fichier install.ps1.
echo   Si vous avez téléchargé une archive ZIP, extrayez d'abord
echo   tout son contenu, puis relancez l'installation.
set "CODE=1"
goto fin

:echec
echo.
echo   L'installation n'a pas abouti.
echo   Le message affiché ci-dessus devrait indiquer pourquoi.
set "CODE=1"
goto fin

:fin
popd
echo.
echo   Appuyez sur une touche pour fermer cette fenêtre.
pause >nul
exit /b %CODE%