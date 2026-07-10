@echo off
REM ==========================================================================
REM  Lancement tout-en-un du scanner (Windows)
REM  Verifie l'environnement (Python, ffmpeg, GPU), installe les dependances,
REM  puis lance le scan.
REM
REM  Usage :
REM    run.bat                       scanne tous les episodes
REM    run.bat --episodes 1-2        teste sur les 2 premiers
REM ==========================================================================
setlocal
cd /d "%~dp0"

echo === Scanner de mots-cles audio ===

REM --- Python ---
where python >nul 2>&1
if errorlevel 1 (
  echo [X] Python introuvable. Installe Python 3.9+ ^(coche "Add to PATH"^) puis relance.
  exit /b 1
)
for /f "delims=" %%v in ('python --version') do echo [OK] %%v

REM --- ffmpeg ---
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo [X] ffmpeg introuvable ^(necessaire pour lire les MP3^).
  echo     Installe-le : winget install ffmpeg
  exit /b 1
)
echo [OK] ffmpeg present

REM --- Environnement virtuel + dependances ---
if not exist ".venv" (
  echo -^> creation de l'environnement virtuel ^(.venv^)...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
echo -^> installation des dependances...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt

REM --- GPU NVIDIA ---
where nvidia-smi >nul 2>&1
if errorlevel 1 (
  echo [!] Aucun GPU NVIDIA detecte.
  echo     Le scan tournera sur CPU ^(plus lent^). Mets device: cpu et
  echo     compute_type: int8 dans config.yaml.
) else (
  echo [OK] GPU NVIDIA detecte
  echo -^> installation des bibliotheques CUDA ^(cuBLAS/cuDNN^)...
  python -m pip install --quiet nvidia-cublas-cu12 nvidia-cudnn-cu12
)

REM --- Lancement ---
echo.
echo === Demarrage du scan ===
python -m audio_scanner scan %*
echo.
echo Termine. Ouvre le fichier Excel indique ci-dessus.
endlocal
