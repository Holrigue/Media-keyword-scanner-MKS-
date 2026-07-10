#!/usr/bin/env bash
# ============================================================================
#  Lancement tout-en-un du scanner (Linux / macOS)
#  Vérifie l'environnement (Python, ffmpeg, GPU), installe les dépendances,
#  puis lance le scan.
#
#  Usage :
#    ./run.sh                 # scanne tous les épisodes
#    ./run.sh --episodes 1-2  # teste sur les 2 premiers
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")"

echo "=== Scanner de mots-clés audio ==="

# --- Python ---
if ! command -v python3 >/dev/null 2>&1; then
  echo "✗ Python 3 introuvable. Installe Python 3.9+ puis relance." >&2
  exit 1
fi
echo "✓ $(python3 --version)"

# --- ffmpeg ---
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "✗ ffmpeg introuvable (nécessaire pour lire les MP3)." >&2
  echo "  macOS : brew install ffmpeg" >&2
  echo "  Linux : sudo apt install ffmpeg" >&2
  exit 1
fi
echo "✓ ffmpeg présent"

# --- Environnement virtuel + dépendances ---
if [ ! -d ".venv" ]; then
  echo "→ création de l'environnement virtuel (.venv)…"
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
echo "→ installation des dépendances…"
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

# --- GPU NVIDIA ---
if command -v nvidia-smi >/dev/null 2>&1; then
  GPU=$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1 || true)
  echo "✓ GPU détecté : ${GPU:-inconnu}"
  echo "→ installation des bibliothèques CUDA (cuBLAS/cuDNN)…"
  pip install --quiet nvidia-cublas-cu12 nvidia-cudnn-cu12 || \
    echo "  (avertissement : installation CUDA échouée — vérifie ton pilote)"
else
  echo "⚠ Aucun GPU NVIDIA détecté (nvidia-smi absent)."
  echo "  Le scan tournera sur CPU (plus lent). Pense à mettre"
  echo "  device: cpu  et  compute_type: int8  dans config.yaml."
fi

# --- Lancement ---
echo
echo "=== Démarrage du scan ==="
python -m audio_scanner scan "$@"
echo
echo "Terminé. Ouvre le fichier Excel indiqué ci-dessus."
