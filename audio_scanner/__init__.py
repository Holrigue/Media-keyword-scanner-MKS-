"""Scanner de mots-clés dans des fichiers audio.

Traite chaque enregistrement audio comme une « task » : transcription
(Whisper, horodatage au mot), détection de mots-clés, puis extraction du
contexte -10s / +45s autour de chaque mention, exporté en Excel.
"""

__version__ = "1.0.0"
