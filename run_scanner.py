"""
Wrapper qui enregistre les DLLs CUDA avant d'importer ctranslate2/faster-whisper.
Utilisé par gui.py à la place de  python -m audio_scanner.
"""
import os
import sys

_root = os.path.dirname(os.path.abspath(__file__))
_nvidia = os.path.join(_root, ".venv", "Lib", "site-packages", "nvidia")

for _pkg in ("cublas", "cudnn", "cuda_nvrtc"):
    _dll_dir = os.path.join(_nvidia, _pkg, "bin")
    if os.path.isdir(_dll_dir):
        os.add_dll_directory(_dll_dir)

from audio_scanner.cli import main  # noqa: E402  (import after dll setup)
sys.exit(main())
