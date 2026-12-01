@echo off
setlocal
cd /d "%~dp0"
echo.
echo  Obsidian Duo - installation des curseurs
echo  ----------------------------------------
echo.
echo  Mode :
echo    [1] Complet  - les 17 curseurs sont animes (par defaut)
echo    [2] Sobre    - curseurs fixes, sauf le chargement (Wait, AppStarting) anime
echo    [3] Eco      - les 17 curseurs sont fixes
echo.
choice /c 123 /n /m "Votre choix (1-3) : "
set MODE=complet
if errorlevel 3 (set MODE=eco) else if errorlevel 2 (set MODE=sobre)
echo.
echo  Couleur :
echo    [1] Rouge (par defaut)   [2] Cyan   [3] Violet   [4] Blanc
echo.
choice /c 1234 /n /m "Votre choix (1-4) : "
set COULEUR=rouge
if errorlevel 4 (set COULEUR=blanc) else if errorlevel 3 (set COULEUR=violet) else if errorlevel 2 (set COULEUR=cyan)
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Couleur %COULEUR% -Mode %MODE%
echo.
pause
